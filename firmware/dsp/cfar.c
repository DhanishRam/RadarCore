#include "cfar.h"

static unsigned mode=RC_AUTO;
static uint32_t flagged,background,shift_bits,uncertain;
uint32_t rc_gain_shift(void) {return shift_bits;}
uint32_t rc_degraded(void) {return uncertain;}
void rc_note_quality(uint32_t shift,bool degraded) {
    shift_bits=shift;
    uncertain=degraded;
}
/* Fast decay, limit upward slew to 25% per frame. Reacquire from silence. */
uint32_t rc_floor_estimate(uint32_t level) {
    uint64_t cap=(uint64_t)background+background/4u+1u;
    background=background && level>cap?(uint32_t)cap:level;
    return background;
}
static bool crowded,clipped;
void rc_note_rails(uint32_t count) {clipped=count>256;}
bool rc_overdriven(void) {return clipped;}

void rc_configure(unsigned selection) {
    mode=selection;
    flagged=background=shift_bits=uncertain=0;
    crowded=clipped=false;
}
unsigned rc_mode(void) { return mode; }
void rc_note_mitigation(uint32_t samples) { flagged=samples; }
uint32_t rc_mitigation(void) { return flagged; }
unsigned rc_detector_mode(void) {
    return mode==RC_FORCE_OS || ((mode==RC_AUTO || mode==RC_BLANK) && (flagged || crowded));
}

static bool earlier(rc_peak_t a,rc_peak_t b) {
    return a.power>b.power || (a.power==b.power && a.cell<b.cell);
}

static void retain(rc_detections_t *out,rc_peak_t p,uint64_t ratio) {
    out->grouped++;
    unsigned j=0;
    while(j<out->count && earlier(out->peaks[j],p)) j++;
    if(j>=RC_MAX_PEAKS) return;
    if(out->count<RC_MAX_PEAKS) out->count++;
    for(unsigned k=out->count-1;k>j;k--) {
        out->peaks[k]=out->peaks[k-1];
        out->confidence[k]=out->confidence[k-1];
    }
    out->peaks[j]=p;
    out->confidence[j]=ratio>UINT8_MAX?UINT8_MAX:(uint8_t)ratio;
}

/* The strict CA comparison is identical for both evaluation orders.
 * The maximum training sum times the numerator fits in 58 bits. */
static bool above(uint32_t power,uint64_t train) {
    return (uint64_t)power*8508819u>train*1117067u;
}

static uint64_t ca_ratio(uint32_t power,uint64_t train) {
    return train>56?(uint64_t)power*56/train:power; /* one power count floor */
}

/* Mode 0 keeps the original full scan as an on-target comparison. */
static void baseline(const uint32_t map[64][32],rc_detections_t *out) {
    for(int r=4;r<=59;r++) for(int d=0;d<32;d++) {
        rc_peak_t p={r*32+d,map[r][d]};
        if(!p.power) continue;
        uint64_t train=0;
        bool local=true;
        for(int i=-4;i<=4;i++) for(int j=-4;j<=4;j++) {
            int k=(d+j+32)&31;
            uint32_t other=map[r+i][k];
            if(i<-2 || i>2 || j<-2 || j>2) train+=other;
            else if(i>=-1 && i<=1 && j>=-1 && j<=1)
                local &= !earlier((rc_peak_t){(r+i)*32+k,other},p);
        }
        if(!above(p.power,train)) continue;
        out->raw++;
        if(local) retain(out,p,ca_ratio(p.power,train));
    }
}

static bool local_peak(const uint32_t map[64][32],int r,int d) {
    rc_peak_t p={r*32+d,map[r][d]};
    for(int i=r-1;i<=r+1;i++) for(int j=d-1;j<=d+1;j++) {
        int k=(j+32)&31;
        if(earlier((rc_peak_t){i*32+k,map[i][k]},p)) return false;
    }
    return true;
}

static void sliding_ca(const uint32_t map[64][32],rc_detections_t *out) {
    /* Two sets of vertical sums, then two sliding horizontal sums.
     * Each accumulator includes its centre. Subtract the complete guard. */
    uint64_t outer[32]={0},inner[32]={0};
    for(int r=0;r<=8;r++) for(int d=0;d<32;d++) {
        outer[d]+=map[r][d];
        if(r>=2 && r<=6) inner[d]+=map[r][d];
    }
    for(int r=4;r<=59;r++) {
        uint64_t full=0,guard=0;
        for(int j=28;j<=36;j++) full+=outer[j&31];
        for(int j=30;j<=34;j++) guard+=inner[j&31];
        for(int d=0;d<32;d++) {
            uint32_t power=map[r][d];
            uint64_t train=full-guard;
            if(above(power,train)) {
                out->raw++;
                if(local_peak(map,r,d))
                    retain(out,(rc_peak_t){r*32+d,power},ca_ratio(power,train));
            }
            full=full-outer[(d+28)&31]+outer[(d+5)&31];
            guard=guard-inner[(d+30)&31]+inner[(d+3)&31];
        }
        if(r<59) for(int d=0;d<32;d++) {
            outer[d]=outer[d]-map[r-4][d]+map[r+5][d];
            inner[d]=inner[d]-map[r-2][d]+map[r+3][d];
        }
    }
}

/* For 56 samples, the 42nd smallest is the 15th largest.
 * Reject on the 15th failure of the strict comparison. Only surviving
 * peaks need an actual order statistic for the tracker. */
static void ordered(const uint32_t map[64][32],rc_detections_t *out,int r,int d) {
    uint32_t power=map[r][d];
    if(!power) return;
    uint32_t refs[56];
    unsigned n=0,failures=0;
    for(int i=-4;i<=4;i++) for(int j=-4;j<=4;j++) {
        if(i>=-2 && i<=2 && j>=-2 && j<=2) continue;
        uint32_t value=map[r+i][(d+j+32)&31];
        if((uint64_t)power*1000000u<=(uint64_t)value*5588717u && ++failures==15)
            return;
        refs[n++]=value;
    }
    out->raw++;
    if(!local_peak(map,r,d)) return;
    for(unsigned i=0;i<15;i++) {
        unsigned best=i;
        for(unsigned j=i+1;j<n;j++) if(refs[j]>refs[best]) best=j;
        uint32_t tmp=refs[best];
        refs[best]=refs[i]; refs[i]=tmp;
    }
    /* Exponential order statistic E[X_(42)] = 1.359907... times the mean. */
    uint64_t rank=refs[14];
    uint64_t ratio=rank?(uint64_t)power*136/(100*rank):power;
    retain(out,(rc_peak_t){r*32+d,power},ratio);
}

bool rc_cfar(const uint32_t map[64][32],rc_detections_t *out) {
    if(!map || !out) return false;
    *out=(rc_detections_t){0};
    crowded=false;
    if(mode==RC_BASELINE) baseline(map,out);
    else if(!rc_detector_mode()) {
        sliding_ca(map,out);
        /* Re-test a contaminated training ring when a weaker local maximum
         * sits in the training cells of a very confident detection. */
        if(mode==RC_AUTO && out->count && out->confidence[0]>=200) {
            int u=out->peaks[0].cell/32,v=out->peaks[0].cell%32;
            for(int r=u-4;r<=u+4;r++) for(int j=-4;j<=4;j++) {
                if(r<4 || r>59 || (r>=u-2 && r<=u+2 && j>=-2 && j<=2))continue;
                int d=(v+j+32)&31;
                if((uint64_t)map[r][d]*128>=out->peaks[0].power && local_peak(map,r,d))
                    crowded=true;
            }
        }
    }
    if(rc_detector_mode()) {
        *out=(rc_detections_t){0};
        for(int r=4;r<=59;r++) for(int d=0;d<32;d++)
            ordered(map,out,r,d);
    }
    out->excess=out->grouped-out->count;
    return true;
}
