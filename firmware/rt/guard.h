#pragma once
#include "board/board.h"
#include "dsp/cfar.h"

enum {
    MAP=1, TRACE=2, QUIET=4, DELAY_COPY=8, SLOW_LOGGER=128, OMIT_IRQ=256,
    HOLD_WORKER=512, WRAP_FIFO=1024, TX_TIMEOUT=2048,
    MAGIC=0x52434431, FRAME=16384, MAX_RELEASES=10000
};
typedef struct { uint32_t id,us,offset,length,checksum; } Descriptor;
typedef struct {
    uint32_t magic,run,count,size,flags,delay_ms,version,delay_at;
    Descriptor records[];
} Bank;
_Static_assert(sizeof(Bank)==32 && sizeof(Descriptor)==20, "RC1 wire layout");
static inline bool valid_bank(const Bank *b) {
    if(b->magic!=MAGIC || b->version!=1 || b->count==0 || b->count>MAX_RELEASES ||
       b->size>BOARD_BANK_BYTES ||
       b->size<sizeof(Bank)+b->count*sizeof(Descriptor)+FRAME ||
       b->delay_ms>500 || (b->flags & ~4095u) ||
       ((b->flags>>4)&7u)>RC_BLANK) return false;
#if !RC_TRACE
    if(b->flags & TRACE) return false;
#endif
    return true;
}

/* Compare both to the previous value and to the start of the same bank.
 * This permits a single wrap while rejecting a walk around the counter. */
static inline bool forward(uint32_t x,uint32_t previous,uint32_t first) {
    return x!=previous && x-previous<0x80000000u && x-first<0x80000000u;
}
static inline unsigned validate(const Bank *b,const Descriptor *d,bool started,
        uint32_t last_id,uint32_t first_id,uint32_t last_us,uint32_t first_us) {
    if(d->length!=FRAME) return 1;
    if(started && !forward(d->id,last_id,first_id)) return 2;
    if(d->offset<sizeof(Bank)+b->count*sizeof(*d) || d->offset>b->size-FRAME || d->offset%4) return 3;
    if(started && !forward(d->us,last_us,first_us)) return 7;
    return 0;
}
