#pragma once
#include <stdbool.h>
#include <stdint.h>

/* MPS2-AN386 platform services. Application tasks never address peripherals. */
enum { BOARD_BANK_BYTES = 2 * 1024 * 1024 };
const void *board_sample_bank(void);
void board_enable_frame_irq(void);
void board_pend_frame_irq(void);
uint32_t board_frame_priority(void);
uint32_t board_tick_reload(void);
uint32_t board_now_us(void);
void board_idle(void);

void uart_init(void);
bool uart_ready(bool force_busy);
void uart(const char *s);
void number(uint32_t n);
void field(uint32_t n);
void field64(uint64_t n);
void finish(int code) __attribute__((noreturn));
void panic(unsigned line) __attribute__((noreturn));
