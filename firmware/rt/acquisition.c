#include "pipeline.h"

Pipeline state;
enum { SUP_WORDS=256, LOG_WORDS=320 };
static StaticTask_t sup_tcb,log_tcb;
static StackType_t sup_stack[SUP_WORDS],log_stack[LOG_WORDS];
static uint32_t power[64][32];
static bool diagnostic_mode(void) {return (BANK->flags & (MAP|TRACE))!=0;}

void pipeline_start(TaskHandle_t worker,TaskHandle_t producer) {
    if(!valid_bank(BANK)) { uart("INVALID BANK\n"); finish(5); }
    rc_configure((BANK->flags>>4)&7u);
    if(rc_map(state.slots[0].iq,4095,power)) panic(__LINE__);
    if(rc_map(state.slots[0].iq,4097,power)) panic(__LINE__);
    state.gen=1; state.rx=worker; state.producer=producer;
    state.monitor=xTaskCreateStatic(supervise,"supervise",SUP_WORDS,NULL,5,sup_stack,&sup_tcb);
    state.logger=xTaskCreateStatic(log_task,"uart",LOG_WORDS,NULL,2,log_stack,&log_tcb);
    if(!state.monitor || !state.logger) panic(__LINE__);
    log_init();
    uart("BANK 1 "); number(BANK->run); field(BANK->count); field(BANK->flags); uart("\n");
}

/* Call under the task lock after cancellation. A ring of only READY slots
 * can be reclaimed even if the worker never received its notification. */
void reclaim_cancelled(void) {
    for(unsigned k=0;k<2;k++) {
        Owner o=state.slots[k].owner;
        if(o==PROCESSING || o==FILLING)return;
    }
    /* A cancelled map may have changed the inter-frame power estimate.
     * Clear that history only once no old worker can write it again. */
    rc_configure(rc_mode());
    state.irq_target=NULL;
    state.slots[0].owner=state.slots[1].owner=FREE;
    state.depth=state.busy=state.head=0;
    state.restart=false;
}
static void acknowledge(Slot *s,unsigned i) {
    state.s.stale++;
    record(STALE,s->id,s->gen,s->tick,i,0,NULL);
    s->owner=FREE;
    reclaim_cancelled();
}
static void release(const Descriptor *d,TickType_t planned) {
    uint32_t tick=xTaskGetTickCount();
    uint32_t jitter=board_now_us()-planned*1000u;
    taskENTER_CRITICAL();
    state.s.releases++;
    state.release_id=d->id;
    unsigned err=validate(BANK,d,state.started,state.last_id,state.first_id,state.last_us,state.first_us);
    if(err) {
        state.s.rejected++;
        record(REJECT,d->id,state.gen,tick,2,err,NULL);
        taskEXIT_CRITICAL(); return;
    }
    if(state.restart || state.busy==2) {
        state.s.dropped++;
        record(DROP,d->id,state.gen,tick,2,state.restart?6:5,NULL);
        taskEXIT_CRITICAL(); return;
    }
    unsigned i=state.slots[0].owner==FREE?0:1;
    Slot *s=&state.slots[i];
    configASSERT(s->owner==FREE);
    s->owner=FILLING; s->gen=state.gen; s->id=d->id; s->tick=tick; s->us=d->us;
    s->planned_tick=planned;
    s->timing=(Timing){.jitter_us=jitter};
    if(state.busy++==0) state.progress=tick;
    if(state.busy>state.s.peak_busy) state.s.peak_busy=state.busy;
    taskEXIT_CRITICAL();

    /* CPU copy models the DMA transfer. Neither the checksum nor the copy
     * executes inside the software interrupt. */
    uint32_t start=board_now_us();
    if((BANK->flags & DELAY_COPY) && state.s.releases-1u==BANK->delay_at && BANK->delay_ms)
        vTaskDelay(BANK->delay_ms);
    const uint8_t *src=(const uint8_t *)BANK+d->offset;
    uint32_t check=2166136261u;
    for(unsigned k=0;k<FRAME;k++) {
        uint8_t byte=src[k];
        ((uint8_t *)s->iq)[k]=byte;
        check=(check^byte)*16777619u;
    }
    s->timing.copy_us=board_now_us()-start;
    taskENTER_CRITICAL();
    if(s->gen!=state.gen) {
        acknowledge(s,i);
        taskEXIT_CRITICAL();return;
    }
    if(check!=d->checksum) {
        s->owner=FREE; state.busy--; state.s.rejected++;
        record(REJECT,d->id,state.gen,tick,i,4,NULL);
        taskEXIT_CRITICAL();return;
    }

    /* Only integrity-checked frames admitted to the ring advance either
     * watermark. A corrupt future ID cannot lock out later valid frames. */
    if(!state.started) {
        state.first_id=d->id; state.first_us=d->us; state.started=true;
    }
    state.last_id=d->id; state.last_us=d->us;
    configASSERT(state.depth<2);
    s->owner=READY;
    s->ready_at=board_now_us(); s->missed=false; s->irq_pending=true;
    state.queue[(state.head+state.depth)&1]=i;
    state.depth++;
    if(state.depth>state.s.max_depth) state.s.max_depth=state.depth;
    record(RELEASE,d->id,state.gen,tick,i,0,NULL);
    state.irq_target=s;
    if(!(BANK->flags & OMIT_IRQ) || state.s.releases-1u!=BANK->delay_at)
        board_pend_frame_irq();
    taskEXIT_CRITICAL();
}
void acquire(void) {
    TickType_t next=xTaskGetTickCount();
    for(unsigned k=0;k<BANK->count;k++) {
        if(k) {
            vTaskDelayUntil(&next,50);
            if(diagnostic_mode()) while(state.busy) vTaskDelay(1);
        }
        release(&BANK->records[k],next);
    }
    while(state.busy) vTaskDelay(1);
    state.done=true;
    xTaskNotifyGive(state.logger);
    vTaskSuspend(NULL);
}

void process(void) {
    unsigned processed=0;
    if(BANK->flags & HOLD_WORKER) vTaskDelay(110);
    for(;;) {
        ulTaskNotifyTake(pdTRUE,portMAX_DELAY);
        /* A notification wakes the consumer. The ring owns the count. */
        for(;;) {
            taskENTER_CRITICAL();
            if(!state.depth || state.restart) {taskEXIT_CRITICAL();break;}
            unsigned i=state.queue[state.head];
            state.head^=1; state.depth--;
            Slot *s=&state.slots[i];
            configASSERT(s->owner==READY && s->gen==state.gen);
            s->owner=PROCESSING;
            s->timing.ready_us=board_now_us()-s->ready_at;
            /* A worker already draining a previous descriptor may beat the
             * supervisor to an unacknowledged slot. Count the miss once. */
            if(s->irq_pending) {
                s->irq_pending=false; s->missed=true;
                state.s.irq_missed++;
            }
            rc_tracker_t candidate=state.tracker;
            taskEXIT_CRITICAL();

            rc_detections_t det;
            uint32_t begin=board_now_us();
            /* A failed stage has no publishable output. Abort the run
             * before touching the live tracker or the completion ledger. */
            if(!rc_map(s->iq,4096,power)) { uart("ERROR MAP\n"); finish(6); }
            uint32_t mapped=board_now_us();
            if(!rc_cfar((const uint32_t (*)[32])power,&det)) { uart("ERROR CFAR\n"); finish(6); }
            uint32_t detected=board_now_us();
            if(!rc_tracker_step(&candidate,&det,s->us)) { uart("ERROR TRACKER\n"); finish(6); }
            s->timing.filter_us=board_now_us()-detected;
            s->timing.map_us=mapped-begin;
            s->timing.cfar_us=detected-mapped;
            if(!(BANK->flags & DELAY_COPY) && processed==BANK->delay_at && BANK->delay_ms) {
                TickType_t origin=s->tick;
                vTaskDelayUntil(&origin,BANK->delay_ms);
            }
            processed++;
            taskENTER_CRITICAL();
            if(s->gen!=state.gen) {
                /* Worker has quiesced. No old writes are possible after here. */
                acknowledge(s,i);
                taskEXIT_CRITICAL(); continue;
            }
            state.tracker=candidate;
            state.s.completed++;
            if(s->missed) state.s.irq_recovered++;
            state.fresh++;
            s->owner=FREE; state.busy--;
            uint32_t end=xTaskGetTickCount();
            if(state.busy) state.progress=end;
            uint32_t latency=end-s->tick;
            if(latency>state.s.max_ms) state.s.max_ms=latency;
            record(RESULT,s->id,s->gen,s->tick,i,0,&det);
            if(state.gen>1 && state.fresh==2) record(RECOVER,s->id,s->gen,end,i,0,NULL);
            taskEXIT_CRITICAL();
            if(diagnostic_mode()) diagnostic(power);
        }
    }
}
