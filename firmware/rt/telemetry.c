#include "pipeline.h"
#include <string.h>

/* Keep only wire data. In particular, no covariance, whole Stats snapshots
 * or pointers into a live slot cross the handoff to the UART task. */
typedef struct {
    uint32_t id,range_bits,velocity_bits;
    uint16_t cell;
    uint8_t coast,confidence;
} PublishedTrack;
typedef struct {
    uint32_t id,gen,tick,end,latency_us,mitigation,detector_mode;
    uint32_t planned_tick,scheduled_us,gain_shift,degraded;
    uint32_t rejected,dropped,cancelled,watchdogs;
    Timing timing;
    uint16_t rails,raw,grouped;
    uint8_t type,slot,depth,busy,reason,valid,count,track_count;
    rc_peak_t peaks[RC_MAX_PEAKS];
    PublishedTrack tracks[RC_MAX_TRACKS];
} Record;

enum { FIFO_CAPACITY=4 };
_Static_assert((FIFO_CAPACITY & (FIFO_CAPACITY-1))==0,"FIFO size must divide 2^32");
static Record fifo[FIFO_CAPACITY];
static volatile uint32_t written,read_pos;
static uint32_t attempts;
void log_init(void) {
    if(BANK->flags & WRAP_FIFO) written=read_pos=UINT32_MAX-2u;
}

static uint32_t bits(float x) { uint32_t u; memcpy(&u,&x,4); return u; }
static uint32_t maximum(uint32_t a,uint32_t b) { return a>b?a:b; }
static void measure(uint32_t us,uint32_t scheduled_us,const Timing *t) {
    Stats *s=&state.s;
    s->latency_sum_us+=us;
    s->max_us=maximum(s->max_us,us);
    if(us>50000) s->late++;
    s->scheduled_sum_us+=scheduled_us;
    s->max_scheduled_us=maximum(s->max_scheduled_us,scheduled_us);
    if(scheduled_us>50000) s->scheduled_late++;
    Timing *m=&s->maximum;
    m->copy_us=maximum(m->copy_us,t->copy_us);
    m->ready_us=maximum(m->ready_us,t->ready_us);
    m->map_us=maximum(m->map_us,t->map_us);
    m->cfar_us=maximum(m->cfar_us,t->cfar_us);
    m->filter_us=maximum(m->filter_us,t->filter_us);
    m->jitter_us=maximum(m->jitter_us,t->jitter_us);
}

/* All producers call with the task lock held. Measurements and tracking
 * commit even when telemetry is disabled or the logger has fallen behind. */
void record(unsigned type,uint32_t id,uint32_t gen,uint32_t tick,unsigned slot,
            unsigned reason,const rc_detections_t *det) {
    /* One commit instant for both deadlines. Use uint32_t differences
     * even when either clock wrapped since the planned release. */
    uint32_t now=board_now_us(),us=now-tick*1000u;
    uint32_t planned=0,scheduled_us=0;
    if(type==RESULT) {
        planned=state.slots[slot].planned_tick;
        scheduled_us=now-planned*1000u;
        measure(us,scheduled_us,&state.slots[slot].timing);
    }
    if(BANK->flags & QUIET) return;
    attempts++;
    uint32_t used=written-read_pos;
    if(used>=FIFO_CAPACITY) {
        state.s.telemetry_lost++;
        return;
    }
    Record *r=&fifo[written & (FIFO_CAPACITY-1)];
    *r=(Record){.type=type,.id=id,.gen=gen,.tick=tick,.end=xTaskGetTickCount(),
        .slot=slot,.depth=state.depth,.busy=state.busy,.reason=reason,.latency_us=us,
        .rejected=state.s.rejected,.dropped=state.s.dropped,
        .cancelled=state.s.cancelled,.watchdogs=state.s.watchdogs};
    if(det) {
        r->planned_tick=planned; r->scheduled_us=scheduled_us;
        r->gain_shift=rc_gain_shift(); r->degraded=rc_degraded();
        r->timing=state.slots[slot].timing;
        r->rails=rc_saturations();
        r->mitigation=rc_mitigation(); r->detector_mode=rc_detector_mode();
        r->raw=det->raw; r->grouped=det->grouped; r->count=det->count;
        memcpy(r->peaks,det->peaks,det->count*sizeof(*r->peaks));
        r->valid=state.fresh>=2;
        if(r->valid) for(unsigned i=0;i<RC_MAX_TRACKS;i++) {
            const rc_track_t *t=&state.tracker.tracks[i];
            if(!t->id || !t->confirmed) continue;
            r->tracks[r->track_count++]=(PublishedTrack){
                .id=t->id,.range_bits=bits(t->range_m),.velocity_bits=bits(t->velocity_mps),
                .coast=t->coast,.cell=t->cell,.confidence=t->confidence};
        }
    }
    state.s.telemetry_peak=maximum(state.s.telemetry_peak,used+1);
    written++;
    xTaskNotifyGive(state.logger);
}

static void send(const Record *r) {
    uart("E");field(state.s.events_sent+1);field(r->type);field(r->id);field(r->gen);field(r->tick);field(r->end);
    field(r->slot);field(r->depth);field(r->busy);field(r->reason);field(r->valid);field(r->rails);
    field(r->latency_us);field(r->timing.filter_us);field(r->rejected);field(r->dropped);
    field(r->cancelled);field(r->watchdogs);field(r->raw);field(r->grouped);field(r->count);
    field(r->timing.copy_us);field(r->timing.ready_us);field(r->timing.map_us);
    field(r->timing.cfar_us);field(r->timing.jitter_us);field(r->mitigation);field(r->detector_mode);
    field(r->planned_tick);field(r->scheduled_us);field(r->gain_shift);field(r->degraded);
    for(unsigned j=0;j<r->count;j++) {
        field(r->peaks[j].cell);field(r->peaks[j].power);
    }
    for(unsigned j=0;j<r->track_count;j++) {
        const PublishedTrack *t=&r->tracks[j];
        field(t->id);field(t->range_bits);field(t->velocity_bits);
        field(t->coast);field(t->cell);field(t->confidence);
    }
    uart("\n");
}

void log_task(void *arg) {
    (void)arg;
    bool force_busy=(BANK->flags & TX_TIMEOUT)!=0;
    if(BANK->flags & SLOW_LOGGER) vTaskDelay(250);
    for(;;) {
        ulTaskNotifyTake(pdTRUE,portMAX_DELAY);
        while(read_pos!=written) {
            /* Hold the read slot until the last byte is sent. An exhausted
             * preflight budget loses one complete record before any byte. */
            bool ready=uart_ready(force_busy);
            force_busy=false;
            if(ready) send(&fifo[read_pos & (FIFO_CAPACITY-1)]);
            taskENTER_CRITICAL();
            if(ready) state.s.events_sent++;
            else {
                state.s.uart_timeouts++;
                state.s.telemetry_lost++;
            }
            read_pos++;
            taskEXIT_CRITICAL();
        }
        if(state.done && read_pos==written) break;
    }
    Stats s=state.s;
    uint32_t noncompletions=s.rejected+s.dropped+s.cancelled;
    if(s.releases!=s.completed+noncompletions) panic(__LINE__);
    if(attempts!=s.events_sent+s.telemetry_lost) panic(__LINE__);
    uart("S");field(s.releases);field(s.completed);field(s.rejected);field(s.dropped);field(s.cancelled);
    field(s.watchdogs);field(s.late);field(s.stale);field(s.max_depth);field(s.peak_busy);field(s.max_ms);
    field64(s.latency_sum_us);field(s.max_us);field(s.maximum.filter_us);
    field(sizeof(StackType_t)*uxTaskGetStackHighWaterMark(state.producer));
    field(sizeof(StackType_t)*uxTaskGetStackHighWaterMark(state.rx));
    field(sizeof(StackType_t)*uxTaskGetStackHighWaterMark(state.monitor));
    field(sizeof(StackType_t)*uxTaskGetStackHighWaterMark(NULL));
    field(sizeof(StackType_t)*uxTaskGetStackHighWaterMark(xTaskGetIdleTaskHandle()));
    field(s.maximum.copy_us);field(s.maximum.ready_us);field(s.maximum.map_us);
    field(s.maximum.cfar_us);field(s.maximum.jitter_us);field(s.irq_missed);field(s.irq_recovered);
    field(s.telemetry_lost);field(s.telemetry_peak);field(s.events_sent);field(s.uart_timeouts);
    field(s.scheduled_late);field(s.max_scheduled_us);field64(s.scheduled_sum_us);
    field(noncompletions);field(attempts);
    uart("\nDONE RC1\n");finish(0);
}
static void hex(const char *name,const void *ptr) {
    const uint8_t *bytes=ptr;
    static const char digits[]="0123456789abcdef";
    uart(name);
    for(unsigned i=0;i<8192;i++) {
        char pair[3]={digits[bytes[i]>>4],digits[bytes[i]&15],0};
        uart(pair);
    }
    uart("\n");
}
void diagnostic(uint32_t power[64][32]) {
    if(BANK->flags & MAP) hex("M ",power);
#if RC_TRACE
    if(BANK->flags & TRACE) {
        hex("R ",rc_range_trace());
        hex("D ",rc_doppler_trace());
    }
#endif
}
