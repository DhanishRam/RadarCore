#pragma once
#include "board/board.h"
#define configCPU_CLOCK_HZ 25000000UL
#define configTICK_RATE_HZ 1000
#define configMAX_PRIORITIES 6
#define configMINIMAL_STACK_SIZE 256
#define configUSE_PREEMPTION 1
#define configUSE_TIME_SLICING 0
#define configUSE_IDLE_HOOK 1
#define configUSE_TICK_HOOK 0
#define configUSE_16_BIT_TICKS 0
#define configUSE_TIMERS 0
#define configMAX_TASK_NAME_LEN 16
#define configSUPPORT_STATIC_ALLOCATION 1
#define configSUPPORT_DYNAMIC_ALLOCATION 0
#define configCHECK_FOR_STACK_OVERFLOW 2
#define configUSE_TASK_NOTIFICATIONS 1
#define configMAX_SYSCALL_INTERRUPT_PRIORITY 0x80
#define configKERNEL_INTERRUPT_PRIORITY 0xff
#if RC_NO_ASSERT
/* Let the kernel define its empty configASSERT and configASSERT_DEFINED=0. */
#define configCHECK_HANDLER_INSTALLATION 0
#else
#define configASSERT(x) do { if(!(x)) panic(__LINE__); } while(0)
#endif
#if RC_WRAP_TICK
/* Cross tick zero while the first injected 120 ms transfer is in flight. */
#define configINITIAL_TICK_COUNT (UINT32_MAX - 79u)
#endif
#define INCLUDE_vTaskDelay 1
#define INCLUDE_vTaskDelayUntil 1
#define INCLUDE_vTaskSuspend 1
#define INCLUDE_uxTaskGetStackHighWaterMark 1
#define INCLUDE_xTaskGetIdleTaskHandle 1
