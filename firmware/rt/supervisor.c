#include "pipeline.h"

/* All task writers use the same interrupt mask. IRQ0 acknowledges a published
 * slot, but only a successful commit refreshes the progress watchdog. */
void supervise(void *arg) {
    (void)arg;
    TickType_t next=xTaskGetTickCount();
    for(;;) {
        vTaskDelayUntil(&next,5);
        taskENTER_CRITICAL();
        uint32_t t=xTaskGetTickCount();
        if(state.busy && !state.restart && (uint32_t)(t-state.progress)>=150) {
            state.restart=true;
            ++state.s.watchdogs;
            ++state.gen;
            state.fresh=0;
            state.s.cancelled+=state.busy;
            rc_tracker_reset(&state.tracker);
            record(WATCHDOG,state.release_id,state.gen,t,2,0,NULL);
            reclaim_cancelled();
        } else if(!state.restart && state.depth) {
            /* The slot is READY, but IRQ0 never acknowledged the handoff.
             * An independent task notification can wake even a last frame. */
            for(unsigned i=0;i<2;i++) {
                Slot *s=&state.slots[i];
                if(s->owner==READY && s->irq_pending && t!=s->tick) {
                    s->irq_pending=false;
                    s->missed=true;
                    state.s.irq_missed++;
                    xTaskNotifyGive(state.rx);
                }
            }
        }
        taskEXIT_CRITICAL();
    }
}
