#include "rt/guard.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    const Bank b={.magic=MAGIC,.count=2,.size=72+FRAME+16,.version=1};
    assert(valid_bank(&b));
#define BAD(f,v) do { Bank z=b; z.f=(v); assert(!valid_bank(&z)); } while(0)
    BAD(magic,0); BAD(version,2); BAD(count,0); BAD(count,10001);
    BAD(size,BOARD_BANK_BYTES+1); BAD(size,72+FRAME-1); BAD(delay_ms,501);
    BAD(flags,4096); BAD(flags,5<<4); BAD(flags,TRACE);
    Descriptor d={.id=4,.us=30,.length=FRAME,.offset=72};
#define CHECK(x) validate(&b,&d,x,3,2,20,10)
    assert(CHECK(false)==0 && CHECK(true)==0);
    d.us=20; assert(CHECK(true)==7); d.us=30;
    d.id=3; assert(CHECK(true)==2); d.id=4;
    d.length--; assert(CHECK(true)==1); d.length++;
    assert(forward(1,UINT32_MAX,UINT32_MAX-1));
    assert(!forward(1,2,0));
    assert(!forward(0x80000002u,0x7fffffffu,2));
    uint32_t s=58163;
    for(unsigned i=0;i<65536;i++) {
        s=1664525u*s+1013904223u;
        d.offset=i%2?s:s%128;
        int valid=(uint64_t)d.offset+FRAME<=b.size && d.offset>=72 && d.offset%4==0;
        assert(CHECK(true)==(valid?0:3));
    }
    puts("{\"descriptor_offsets\":65536}");
}
