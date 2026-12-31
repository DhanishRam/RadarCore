#include "FreeRTOS.h"
#include "task.h"
#include "dsp/transform_functions.h"
#include "tone.h"
#include "rt/pipeline.h"

static StaticTask_t idle_tcb, prod_tcb, recv_tcb;
enum { IDLE_WORDS=configMINIMAL_STACK_SIZE, PROD_WORDS=256, WORKER_WORDS=896 };
static StackType_t idle_stack[IDLE_WORDS], prod_stack[PROD_WORDS], recv_stack[WORKER_WORDS];
const Bank *BANK;
static TaskHandle_t receiver;
static volatile uint32_t sent;
void vApplicationGetIdleTaskMemory(StaticTask_t **t, StackType_t **s, configSTACK_DEPTH_TYPE *n) {
    *t=&idle_tcb; *s=idle_stack; *n=IDLE_WORDS;
}
void vApplicationStackOverflowHook(TaskHandle_t t, char *name) {
    (void)t; uart("STACK "); uart(name); panic(__LINE__);
}
void vApplicationIdleHook(void) { board_idle(); }
void FrameIRQ(void) {
    Slot *target=state.irq_target;
    if(target) target->irq_pending=false;
    BaseType_t wake=pdFALSE;
    vTaskNotifyGiveFromISR(receiver,&wake);
    portYIELD_FROM_ISR(wake);
}
static void producer(void *arg) {
    (void)arg;
    if(BANK->magic==MAGIC) {acquire(); return;}
    uart("STATIC 2 TICK "); number(board_tick_reload()); uart(" PRIORITY "); number(board_frame_priority()); uart("\n");
    for(unsigned n=1;n<=100;n++) {
        sent=n;
        if(!RC_BROKEN) board_pend_frame_irq();
        vTaskDelay(1);
    }
    vTaskSuspend(NULL);
}
__attribute__((noinline)) void first_receive(uint32_t n) {
    if(n!=sent) panic(__LINE__);
    uart("IRQ "); number(n); uart("\n");
}
static void worker(void *arg) {
    (void)arg;
    if(BANK->magic==MAGIC) {process(); return;}
    for(unsigned n=1;n<=100;n++) {
        if(ulTaskNotifyTake(pdFALSE,portMAX_DELAY)!=1) panic(__LINE__);
        first_receive(n);
    }
    arm_cfft_instance_q15 fft;
    if(arm_cfft_init_128_q15(&fft)!=ARM_MATH_SUCCESS) panic(__LINE__);
    int16_t samples[256] __attribute__((aligned(4)));
    for(int i=0;i<256;i++) samples[i]=tone[i];
    arm_cfft_q15(&fft,samples,0,1);
    uint32_t peak=0,best=0;
    for(int i=0;i<128;i++){
        int32_t a=samples[i*2], b=samples[i*2+1];
        uint32_t p=(uint32_t)(a*a)+(uint32_t)(b*b);
        if(p>best){best=p;peak=i;}
    }
    uart("PEAK "); number(peak); field(best); uart("\n");
    if(peak!=13) panic(__LINE__);
    uart("DONE RC1\n"); finish(0);
}
int main(void) {
    uart_init(); uart("BOOT RC1 M4\n");
    BANK=board_sample_bank();
    board_enable_frame_irq();
    receiver=xTaskCreateStatic(worker,"dsp",WORKER_WORDS,NULL,3,recv_stack,&recv_tcb);
    if(!receiver) panic(__LINE__);
    TaskHandle_t prod=xTaskCreateStatic(producer,"acquire",PROD_WORDS,NULL,BANK->magic==MAGIC?4:2,prod_stack,&prod_tcb);
    if(!prod) panic(__LINE__);
    if(BANK->magic==MAGIC) pipeline_start(receiver,prod);
    vTaskStartScheduler(); return 3;
}
