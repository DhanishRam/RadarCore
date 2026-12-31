#include "board.h"
#define REG(a) (*(volatile uint32_t *)(a))
#define UART 0x40004000u
void uart_init(void) { REG(UART+16)=217; REG(UART+8)=1; }

/* Limit MMIO reads, including when a peripheral never reports TX space. */
bool uart_ready(bool force_busy) {
    for(unsigned i=0;i<8192;i++)
        if(!(REG(UART+4)&1u) && !force_busy) return true;
    return false;
}
void uart(const char *s) {
    while (*s) {
        /* A timeout mid-record tears the wire format. Never emit DONE. */
        if(!uart_ready(false)) finish(4);
        REG(UART)=(uint8_t)*s++;
    }
}
void number(uint32_t n) {
    char b[11]; char *p=b+10; *p=0;
    do { *--p='0'+n%10; n/=10; } while(n);
    uart(p);
}
void field(uint32_t n) { uart(" "); number(n); }
void field64(uint64_t n) {
    char b[21]; char *p=b+20; *p=0;
    do { *--p='0'+n%10; n/=10; } while(n);
    uart(" "); uart(p);
}
void finish(int code) {
    uint32_t reason[2]={0x20026,(uint32_t)code};
    register uint32_t op __asm("r0")=0x20;
    register uint32_t *buf __asm("r1")=reason;
    __asm volatile("bkpt 0xab" : "+r"(op) : "r"(buf) : "memory");
    /* A semihost that returns from SYS_EXIT must never resume the app. */
    for(;;) { __asm volatile("wfi"); }
}
void panic(unsigned line) { uart("ASSERT "); number(line); uart("\n"); finish(1); }
