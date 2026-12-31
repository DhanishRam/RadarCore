/* Exercise the production tracker with cells only. Truth stays in Python. */
#include "tracking/kalman.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static int replay(unsigned mode) {
    rc_tracker_t t;
    rc_configure(mode);
    rc_tracker_reset(&t);
    unsigned us,count;
    while(scanf("%u %u",&us,&count)==2) {
        if(count>RC_MAX_PEAKS) return 2;
        rc_detections_t d={.count=(uint16_t)count};
        for(unsigned j=0;j<count;j++) {
            unsigned cell;
            if(scanf("%u",&cell)!=1 || cell>=2048) return 2;
            d.peaks[j]=(rc_peak_t){(uint16_t)cell,10000};
            d.confidence[j]=255;
        }
        if(!rc_tracker_step(&t,&d,us)) return 3;
        for(int i=0;i<RC_MAX_TRACKS;i++) {
            const rc_track_t *x=&t.tracks[i];
            if(x->confirmed)
                printf("%u %.9g %.9g %u ",(unsigned)x->id,x->range_m,x->velocity_mps,x->coast);
        }
        puts("");
    }
    return 0;
}

int main(int argc,char **argv) {
    if(argc==2) return replay(strcmp(argv[1],"legacy")==0 ? RC_BASELINE : RC_AUTO);
    rc_tracker_t t;
    rc_tracker_reset(&t);
    rc_configure(RC_AUTO);
    rc_detections_t d={.count=1,.peaks={{400,10000}},.confidence={255}};
    /* Stability over a long stationary run, including clock rollover. */
    uint32_t us=UINT32_MAX-90000u;
    for(unsigned k=0;k<10000;k++,us+=50000u) {
        assert(rc_tracker_step(&t,&d,us));
        const rc_track_t *x=&t.tracks[0];
        assert(x->id==1 && x->confirmed==(k!=0));
        /* Fused arithmetic can leave a tiny residual even at rest. */
        assert(fabsf(x->velocity_mps)<1e-6f && x->p00>0 && x->p11>0 && x->p22>0);
    }
    puts("{\"stationary_updates\":10000}");
    return 0;
}
