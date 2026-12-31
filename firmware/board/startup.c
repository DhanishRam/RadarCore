#include "board.h"
#include "FreeRTOS.h"
#include "task.h"

#define REG(a) (*(volatile uint32_t *)(a))
#define FRAME_PRIORITY (*(volatile uint8_t *)0xe000e400)
extern uint32_t _stack,_data,_edata,_load,_bss,_ebss;
extern void vPortSVCHandler(void),xPortPendSVHandler(void),xPortSysTickHandler(void),FrameIRQ(void);
int main(void);
void Reset_Handler(void) {
    uint32_t *src=&_load;
    for(uint32_t *dst=&_data;dst<&_edata;) *dst++=*src++;
    for(uint32_t *dst=&_bss;dst<&_ebss;) *dst++=0;
    finish(main());
}
static void fault(void) {
    uart("FAULT CFSR "); number(REG(0xE000ED28)); field(REG(0xE000ED2C)); uart("\n");
    finish(2);
}
__attribute__((section(".vectors"),used))
void (* const vectors[])(void)={
    (void (*)(void))&_stack,Reset_Handler,fault,fault,fault,fault,fault,0,0,0,0,
    vPortSVCHandler,fault,0,xPortPendSVHandler,xPortSysTickHandler,FrameIRQ
};

const void *board_sample_bank(void) { return (const void *)0x00200000u; }
void board_enable_frame_irq(void) {
    FRAME_PRIORITY=0xa0;
    REG(0xe000e100)=1;
}
uint32_t board_frame_priority(void) { return FRAME_PRIORITY; }
void board_pend_frame_irq(void) {
    __asm volatile("dmb" ::: "memory");
    REG(0xe000e200)=1;
}
void board_idle(void) { __asm volatile("wfi"); }
uint32_t board_tick_reload(void) { return REG(0xe000e014); }

/* Task context only. A masked tick can already be pending when this function
 * is called from a commit section. Re-read VAL on that side of a reload. */
uint32_t board_now_us(void) {
    _Static_assert(configTICK_RATE_HZ==1000 && configCPU_CLOCK_HZ%1000000u==0,
                   "profiling assumes a 1 ms tick and integral cycles per us");
    taskENTER_CRITICAL();
    uint32_t tick=xTaskGetTickCount();
    uint32_t val=REG(0xe000e018);
    if(REG(0xe000ed04) & (1u<<26)) {
        tick++;
        val=REG(0xe000e018);
    }
    taskEXIT_CRITICAL();
    const uint32_t reload=configCPU_CLOCK_HZ/configTICK_RATE_HZ-1;
    return tick*1000u+(reload-val)/(configCPU_CLOCK_HZ/1000000u);
}
