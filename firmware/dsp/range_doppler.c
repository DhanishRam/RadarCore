#include "range_doppler.h"
#include "mitigation.h"
#include "dsp/transform_functions.h"

/* Periodic Hann, nearest Q15 with +1 represented by 32767. */
static const int16_t fast[128]={0, 20, 79, 177, 315, 491, 705, 958, 1247, 1573, 1935, 2331, 2761, 3224, 3719, 4244, 4799, 5381, 5990, 6624, 7282, 7961, 8661, 9379, 10114, 10864, 11628, 12403, 13188, 13980, 14778, 15580, 16384, 17188, 17990, 18788, 19580, 20365, 21140, 21904, 22654, 23389, 24107, 24807, 25486, 26144, 26778, 27387, 27969, 28524, 29049, 29544, 30007, 30437, 30833, 31195, 31521, 31810, 32063, 32277, 32453, 32591, 32689, 32748, 32767, 32748, 32689, 32591, 32453, 32277, 32063, 31810, 31521, 31195, 30833, 30437, 30007, 29544, 29049, 28524, 27969, 27387, 26778, 26144, 25486, 24807, 24107, 23389, 22654, 21904, 21140, 20365, 19580, 18788, 17990, 17188, 16384, 15580, 14778, 13980, 13188, 12403, 11628, 10864, 10114, 9379, 8661, 7961, 7282, 6624, 5990, 5381, 4799, 4244, 3719, 3224, 2761, 2331, 1935, 1573, 1247, 958, 705, 491, 315, 177, 79, 20};
static const int16_t slow[32]={0, 315, 1247, 2761, 4799, 7282, 10114, 13188, 16384, 19580, 22654, 25486, 27969, 30007, 31521, 32453, 32767, 32453, 31521, 30007, 27969, 25486, 22654, 19580, 16384, 13188, 10114, 7282, 4799, 2761, 1247, 315};
static int16_t range[32][128] __attribute__((aligned(4)));
#if RC_TRACE
static int16_t shifted[64][64] __attribute__((aligned(4)));
#endif
static uint32_t rails;
static int16_t mul(int32_t x,int32_t w) {
    int32_t a=x*w;
    return (int16_t)((a+(a>=0?16384:-16384))/32768);
}
bool rc_map(const int16_t *iq,size_t pairs,uint32_t out[64][32]) {
    if(pairs!=4096 || !iq || !out) return false;
    arm_cfft_instance_q15 fr,fd;
    if(arm_cfft_init_128_q15(&fr)!=ARM_MATH_SUCCESS || arm_cfft_init_32_q15(&fd)!=ARM_MATH_SUCCESS) return false;
    int16_t x[256] __attribute__((aligned(4)));
    rc_mask_t mask;
    rc_detect(iq,&mask);
    const int32_t gain=1<<rc_gain_shift();
    rails=0;
    for(int m=0;m<32;m++) {
        int dirty=(mask.dirty>>m)&1u;
        if(dirty) rc_repair(iq,m,&mask,x);
        for(int n=0;n<256;n++) {
            int16_t a=iq[m*256+n];
            rails+=(a==INT16_MIN || a==INT16_MAX);
            x[n]=mul((dirty?x[n]:a)*gain,fast[n/2]);
        }
        arm_cfft_q15(&fr,x,0,1);
        for(int k=0;k<128;k++) range[m][k]=x[k];
    }
    for(int r=0;r<64;r++) {
        for(int m=0;m<32;m++) {
            x[2*m]=mul(range[m][2*r],slow[m]);
            x[2*m+1]=mul(range[m][2*r+1],slow[m]);
        }
        arm_cfft_q15(&fd,x,0,1);
        for(int d=0;d<32;d++) {
            int j=(16+(RC_FLIP_DOPPLER?-d:d))&31;
            int32_t a=x[2*d],b=x[2*d+1];
#if RC_TRACE
            shifted[r][2*j]=(int16_t)a; shifted[r][2*j+1]=(int16_t)b;
#endif
            out[r][j]=(uint32_t)(a*a)+(uint32_t)(b*b);
        }
    }
    rc_note_rails(rails);
    return true;
}
const int16_t *rc_range_trace(void){return &range[0][0];}
const int16_t *rc_doppler_trace(void){
#if RC_TRACE
    return &shifted[0][0];
#else
    return NULL;
#endif
}
uint32_t rc_saturations(void){return rails;}
