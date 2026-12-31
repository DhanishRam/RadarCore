#pragma once
#include "FreeRTOS.h"
#include "task.h"
#include "board/board.h"
#include "dsp/range_doppler.h"
#include "tracking/kalman.h"

#include "guard.h"
extern const Bank *BANK;

typedef struct {
    uint32_t copy_us,ready_us,map_us,cfar_us,filter_us,jitter_us;
} Timing;
typedef enum { FREE, FILLING, READY, PROCESSING } Owner;
typedef struct {
    Owner owner;
    uint32_t gen,id,tick,planned_tick,us,ready_at;
    volatile bool irq_pending;
    bool missed;
    Timing timing;
    int16_t iq[8192];
} Slot;
typedef struct {
    uint32_t releases,completed,rejected,dropped,cancelled,watchdogs,late,stale;
    uint32_t max_depth,peak_busy,max_ms,max_us;
    uint32_t scheduled_late,max_scheduled_us;
    uint64_t latency_sum_us,scheduled_sum_us;
    Timing maximum;
    uint32_t irq_missed,irq_recovered,telemetry_lost,telemetry_peak,events_sent,uart_timeouts;
} Stats;
typedef struct {
    Slot slots[2];
    Slot *volatile irq_target;
    unsigned queue[2],head,depth,gen,progress,fresh,release_id,last_id,first_id,last_us,first_us;
    volatile unsigned busy;
    bool restart,started;
    volatile bool done;
    Stats s;
    rc_tracker_t tracker;
    TaskHandle_t rx,producer,monitor,logger;
} Pipeline;
extern Pipeline state;
enum { RELEASE=1,RESULT,REJECT,DROP,WATCHDOG,STALE,RECOVER };
void pipeline_start(TaskHandle_t worker,TaskHandle_t producer);
void acquire(void);
void process(void);
void supervise(void *p);
void reclaim_cancelled(void);
void log_init(void);
void record(unsigned type,uint32_t id,uint32_t gen,uint32_t tick,unsigned slot,
            unsigned reason,const rc_detections_t *det);
void log_task(void *p);
void diagnostic(uint32_t power[64][32]);
