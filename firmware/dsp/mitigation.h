#ifndef RC_MITIGATION_H
#define RC_MITIGATION_H
#include "cfar.h"

/* Rows are fast-time sample indices. Each bit selects one of 32 chirps. */
typedef struct {
    uint32_t bad[128];
    uint32_t dirty,phase;
} rc_mask_t;

static inline uint32_t pair_power(const int16_t *p) {
    int32_t a=p[0],b=p[1];
    return (uint32_t)(a*a)+(uint32_t)(b*b);
}

/* Estimate a coherent slow-time phase increment only for multi-chirp loss.
 * The largest possible absolute dot product is below 2^59 in Q15. */
static const int16_t sine[32]={0,6393,12539,18204,23170,27245,30273,32137,32767,32137,30273,27245,23170,18204,12539,6393,0,-6393,-12539,-18204,-23170,-27245,-30273,-32137,-32767,-32137,-30273,-27245,-23170,-18204,-12539,-6393};
static inline unsigned rotation(const int16_t *iq,uint32_t dirty) {
    int64_t re=0,im=0,energy=0;
    for(int m=1;m<32;m++) {
        if(dirty & (3u<<(m-1))) continue;
        for(int n=0;n<128;n+=4) {
            const int16_t *p=iq+256*m+2*n;
            int64_t a=p[-256],b=p[-255],c=p[0],d=p[1];
            re+=a*c+b*d;
            im+=a*d-b*c;
            energy+=a*a+b*b+c*c+d*d;
        }
    }
    /* Require correlation > 0.7. Otherwise keep component interpolation. */
    int64_t best=energy*11469;
    unsigned phase=0;
    for(unsigned i=0;i<32;i++){
        int64_t dot=re*sine[(i+8)&31]+im*sine[i];
        if(dot>best) { best=dot; phase=i; }
    }
    if(best==energy*11469) return 0;
    /* Parabolic interpolation of the correlation peak. One turn is
     * 32*256 units. Cost differences (adjacent bins) fit in 56 bits. */
    int64_t left=re*sine[(phase+7)&31]+im*sine[(phase+31)&31];
    int64_t right=re*sine[(phase+9)&31]+im*sine[(phase+1)&31];
    int64_t curve=(best-left)+(best-right);
    int64_t numerator=(right-left)*128;
    int fraction=curve?(int)((numerator+(numerator>=0?curve/2:-curve/2))/curve):0;
    if(phase==0 && fraction>=-2 && fraction<=2) return 0;
    return (phase*256u+(unsigned)fraction)&8191;
}
static inline int32_t trig(unsigned angle) {
    unsigned i=(angle>>8)&31;
    int32_t frac=(int32_t)(angle&255);
    return ((256-frac)*sine[i]+frac*sine[(i+1)&31])/256;
}
static inline int16_t q15_clip(int32_t x) {
    int32_t v=x/32768;
    return (int16_t)(v>32767?32767:(v< -32768?-32768:v));
}

/* Block exponent leaves headroom even for phase rotations. */
static inline unsigned rc_exponent(uint32_t peak) {
    unsigned bits=0;
    if(peak) while(bits<12 && peak<=(1u<<26)) {
        peak*=4;
        bits++;
    }
    /* Keep nominal inputs in native units, boost only small blocks. */
    return bits>=2?bits:0;
}

/* Use a lower cluster only if the chirp energies have a distinct gap.
 * Distributed beating between two moving reflectors is not a burst. */
static inline void rc_detect(const int16_t *iq,rc_mask_t *mask) {
    *mask=(rc_mask_t){0};
    if(rc_mode()==RC_BASELINE || rc_mode()==RC_NO_MITIGATION) {
        rc_note_quality(0,false);
        rc_note_mitigation(0);
        return;
    }
    uint32_t means[32],peaks[32],sorted[32];
    for(int m=0;m<32;m++) {
        uint64_t sum=0;
        uint32_t peak=0;
        for(int n=0;n<128;n++) {
            uint32_t p=pair_power(iq+256*m+2*n);
            sum+=p;
            if(p>peak) peak=p;
        }
        peaks[m]=peak;
        means[m]=(uint32_t)((sum+127)>>7);
        int j=m;
        while(j && sorted[j-1]>means[m]) {
            sorted[j]=sorted[j-1];
            j--;
        }
        sorted[j]=means[m];
    }

    uint32_t max_peak=0;
    unsigned split=32;
    uint64_t gap=0;
    for(unsigned m=0;m<32;m++) {
        if(m && (uint64_t)sorted[m]*4>(uint64_t)sorted[m-1]*5 &&
           sorted[m]-sorted[m-1]>gap) {
            gap=sorted[m]-sorted[m-1];
            split=m;
        }
    }
    uint32_t current=sorted[(split-1)/2];
    /* Broad, periodically varying populations indicate beating, not
     * evidence of a narrow low-power background. */
    if((uint64_t)sorted[28]>2ull*sorted[3] && gap<(uint64_t)sorted[28]/3) {
        current=sorted[15];
        split=32;
    }
    uint64_t floor=rc_floor_estimate(current);
    bool degraded=split<8 || (uint64_t)current>floor*2;
    /* Uniform power steps can be valid scene changes. Never erase every
     * chirp on the strength of the prior alone. */
    if(floor*9<(uint64_t)sorted[3]*5 || split<4) floor=current;
    if(split<4) floor=sorted[15];
    unsigned transitions=0;
    for(int m=1;m<32;m++)
        transitions+=((uint64_t)means[m]*5>floor*9)!=((uint64_t)means[m-1]*5>floor*9);
    bool beating=transitions>4 || (transitions>2 && gap<(uint64_t)sorted[28]/3);
    if(beating) floor=sorted[15];
    uint64_t limit=16*floor;
    /* At high background powers, also catch excursions near full scale
     * while keeping at least a factor of six above the background. */
    if(limit>(1u<<29)) limit=1u<<29;
    if(limit<6*floor) limit=6*floor;
    unsigned flagged=0;
    for(int m=0;m<32;m++) {
        uint32_t bit=1u<<m;
        unsigned impulses=0;
        uint32_t retained=peaks[m];
        if(peaks[m]>limit) {
            retained=0;
            uint64_t sum=0;
            for(int n=0;n<128;n++) {
                uint32_t p=pair_power(iq+256*m+2*n);
                if(p>limit) {
                    mask->bad[n]|=bit;
                    impulses++;
                } else {
                    sum+=p;
                    if(p>retained) retained=p;
                }
            }
            means[m]=(uint32_t)((sum+127)>>7);
        }
        if(!beating && (uint64_t)means[m]*5>floor*9) {
            for(int n=0;n<128;n++) mask->bad[n]|=bit;
            impulses=128;
        } else if(retained>max_peak) max_peak=retained;
        if(impulses) mask->dirty|=bit;
        flagged+=impulses;
    }
    if(flagged>=3*128 && rc_mode()!=RC_BLANK) mask->phase=rotation(iq,mask->dirty);
    /* Interpolation and rotation cannot exceed the retained peak magnitude. */
    rc_note_quality(rc_exponent(max_peak),degraded || flagged>24*128);
    rc_note_mitigation(flagged);
}

/* Interpolate I and Q at the same fast-time index across chirps.
 * Hold the nearest clean value at a boundary. Fall back to zero if an
 * entire column is contaminated or the caller requested blanking. */
static inline void rc_repair(const int16_t *iq,int m,const rc_mask_t *mask,int16_t *out) {
    bool blank=rc_mode()==RC_BLANK;
    for(int n=0;n<128;n++) {
        uint32_t bad=mask->bad[n];
        const int16_t *p=iq+2*n;
        if(!(bad & (1u<<m))) {
            out[2*n]=p[256*m];
            out[2*n+1]=p[256*m+1];
        } else if(blank || bad==UINT32_MAX) {
            out[2*n]=out[2*n+1]=0;
        } else {
            int l=m-1,r=m+1;
            while(l>=0 && (bad & (1u<<l))) l--;
            while(r<32 && (bad & (1u<<r))) r++;
            if(mask->phase && r-l>3) {
                int edge=(l<0 || (r<32 && r-m<m-l))?r:l;
                int32_t i_sum=0,q_sum=0;
                int count=0;
                /* Average up to four adjacent phase-aligned observations.
                 * Repeating one noisy edge can itself form a false peak. */
                int step=edge==l?-1:1;
                for(int k=edge;k>=0 && k<32 && count<4;k+=step) {
                    if(bad & (1u<<k)) break;
                    unsigned angle=(unsigned)(m-k)*mask->phase;
                    int32_t a=p[256*k],b=p[256*k+1],c=trig(angle+2048),s=trig(angle);
                    i_sum+=q15_clip(a*c-b*s);
                    q_sum+=q15_clip(a*s+b*c);
                    count++;
                }
                out[2*n]=(int16_t)(i_sum/count);
                out[2*n+1]=(int16_t)(q_sum/count);
            } else if(l<0 || r==32) {
                int edge=l<0?r:l;
                out[2*n]=p[256*edge];
                out[2*n+1]=p[256*edge+1];
            } else {
                for(int k=0;k<2;k++)
                    out[2*n+k]=(int16_t)(((r-m)*p[256*l+k]+(m-l)*p[256*r+k])/(r-l));
            }
        }
    }
}

#endif
