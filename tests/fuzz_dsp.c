/* Deterministic differential/property tests. No generated data leaves the host. */
#include "dsp/cfar.h"
#include "dsp/mitigation.h"
#include "tracking/kalman.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { MAPS=512, IQ_FRAMES=256, TRACK_UPDATES=8192, BAD_UPDATES=16384 };
static uint32_t seed=0x52434431u;
static uint32_t draw(void) {
    seed^=seed<<13;
    seed^=seed>>17;
    seed^=seed<<5;
    return seed;
}

static int compare(const void *a,const void *b) {
    uint32_t x=*(const uint32_t *)a, y=*(const uint32_t *)b;
    return (x>y)-(x<y);
}

/* Independent OS oracle sorts the whole ring. The firmware uses an early
 * failure count and partial selection. Exercise both on the same inputs. */
static unsigned ordered_count(const uint32_t map[64][32]) {
    unsigned raw=0;
    for(int r=4;r<60;r++) for(int d=0;d<32;d++) {
        if(!map[r][d]) continue;
        uint32_t values[56];
        unsigned k=0;
        for(int row=r-4;row<=r+4;row++) for(int col=d-4;col<=d+4;col++)
            if(abs(row-r)>2 || abs(col-d)>2)
                values[k++]=map[row][(col+32)%32];
        assert(k==56);
        qsort(values,k,sizeof(*values),compare);
        raw+=1000000ull*map[r][d]>5588717ull*values[41];
    }
    return raw;
}

static void valid_peaks(const uint32_t map[64][32],const rc_detections_t *d) {
    assert(d->raw<=1792 && d->grouped<=d->raw && d->count<=RC_MAX_PEAKS);
    assert(d->grouped==d->count+d->excess);
    for(unsigned i=0;i<d->count;i++) {
        rc_peak_t p=d->peaks[i];
        assert(p.cell>=128 && p.cell<1920 && p.power==map[p.cell/32][p.cell%32]);
        if(i) {
            rc_peak_t prev=d->peaks[i-1];
            assert(prev.power>p.power || (prev.power==p.power && prev.cell<p.cell));
        }
    }
}

static void maps(void) {
    uint32_t map[64][32];
    for(unsigned k=0;k<MAPS;k++) {
        for(unsigned r=0;r<64;r++) for(unsigned c=0;c<32;c++) {
            uint32_t x=draw();
            switch(k%4) {
            case 0: map[r][c]=x; break;
            case 1: map[r][c]=(x&3)==0?UINT32_MAX:0; break;
            case 2: map[r][c]=(x%41)==0?x:x>>12; break;
            default: map[r][c]=(x%100)==0?999u:0; break;
            }
        }
        rc_detections_t full,fast;
        rc_configure(RC_BASELINE);
        assert(rc_cfar(map,&full));
        rc_configure(RC_NO_MITIGATION);
        assert(rc_cfar(map,&fast));
        valid_peaks(map,&fast);
        assert(full.raw==fast.raw && full.grouped==fast.grouped && full.count==fast.count);
        for(unsigned i=0;i<fast.count;i++) {
            assert(full.peaks[i].cell==fast.peaks[i].cell);
            assert(full.peaks[i].power==fast.peaks[i].power);
            assert(full.confidence[i]==fast.confidence[i]);
        }
        if(k%16<4) {
            rc_configure(RC_FORCE_OS);
            assert(rc_cfar(map,&fast));
            valid_peaks(map,&fast);
            assert(fast.raw==ordered_count(map));
        }
    }
}

static void samples(void) {
    int16_t iq[8192],original[8192],out[256];
    rc_mask_t mask;
    for(unsigned k=0;k<IQ_FRAMES;k++) {
        unsigned mode=k%5;
        rc_configure(mode);
        for(unsigned j=0;j<8192;j++) {
            uint32_t r=draw();
            iq[j]=(int16_t)((int)(r>>16)-32768);
            if(k%2) iq[j]/=32;
            if(k%3==0 && j%256<2) iq[j]=INT16_MIN;
            if(k%2 && r%31==0) iq[j]=INT16_MAX;
        }
        memcpy(original,iq,sizeof(iq));
        rc_detect(iq,&mask);
        unsigned count=0;
        uint32_t dirty=0;
        for(unsigned m=0;m<32;m++) {
            rc_repair(iq,(int)m,&mask,out);
            for(unsigned n=0;n<128;n++) {
                if(mask.bad[n] & (1u<<m)) {
                    dirty|=1u<<m;
                    count++;
                    if(mode==RC_BLANK || mask.bad[n]==UINT32_MAX)
                        assert(!out[2*n] && !out[2*n+1]);
                } else {
                    assert(out[2*n]==iq[m*256+2*n] && out[2*n+1]==iq[m*256+2*n+1]);
                }
            }
        }
        assert(!memcmp(iq,original,sizeof(iq)));
        assert(count==rc_mitigation() && mask.dirty==dirty);
        if(mode==RC_NO_MITIGATION || mode==RC_BASELINE) assert(count==0);
    }
}

static void tracks(void) {
    rc_tracker_t t;
    rc_tracker_reset(NULL);
    rc_tracker_reset(&t);
    rc_detections_t d={0};
    assert(!rc_tracker_step(NULL,&d,0));
    assert(!rc_tracker_step(&t,NULL,0));
    uint32_t stamp=UINT32_MAX-100000u;
    for(unsigned k=0;k<TRACK_UPDATES;k++) {
        rc_configure((k/128)%5);
        d.count=draw()%(RC_MAX_PEAKS+1);
        for(unsigned i=0;i<d.count;i++) {
            d.peaks[i].cell=(uint16_t)(128+draw()%1792);
            d.peaks[i].power=1000000u/(i+1);
            d.confidence[i]=draw()%64;
        }
        stamp+=1000u+draw()%100000u;
        assert(rc_tracker_step(&t,&d,stamp));
        for(unsigned i=0;i<RC_MAX_TRACKS;i++) {
            const rc_track_t *x=&t.tracks[i];
            if(!x->id) continue;
            assert(isfinite(x->range_m) && isfinite(x->velocity_mps));
            assert(isfinite(x->p00) && isfinite(x->p01) && isfinite(x->p11));
            assert(x->p00>=0 && x->p11>=0 && x->p00*x->p11>=x->p01*x->p01);
            assert(x->coast<=3 && (x->coast ? x->cell==UINT16_MAX : x->cell<2048));
            for(unsigned j=0;j<i;j++) assert(t.tracks[j].id!=x->id);
        }
    }
}

/* Invalid state, counts, cells or time must reject atomically, including
 * when corrupt metadata occurs at the far end of the peak array. */
static void malformed(void) {
    rc_configure(RC_AUTO);
    for(unsigned k=0;k<BAD_UPDATES;k++) {
        rc_tracker_t t;
        rc_tracker_reset(&t);
        rc_detections_t d={.count=1,.peaks={{400,1000}}};
        uint32_t stamp=draw();
        assert(rc_tracker_step(&t,&d,stamp));
        uint32_t next=stamp+50000u;
        rc_track_t *x=&t.tracks[0];
        switch(k%13) {
        case 0: d.count=(uint16_t)(17+draw()%65519); break;
        case 1: d.count=16; d.peaks[draw()%16].cell=(uint16_t)(2048+draw()%63488); break;
        case 2: next=stamp; break;
        case 3: next=stamp+0x80000000u; break;
        case 4: next=stamp-1u-(draw()&0x7fffffffu); break;
        case 5: x->range_m=NAN; break;
        case 6: x->velocity_mps=INFINITY; break;
        case 7: x->p00=NAN; break;
        case 8: x->p01=-INFINITY; break;
        case 9: x->p11=NAN; break;
        case 10: x->p00=-1; break;
        case 11: x->p11=-1; break;
        default: x->p01=1234; break;
        }
        unsigned char saved[sizeof(t)];
        memcpy(saved,&t,sizeof(t));
        assert(!rc_tracker_step(&t,&d,next));
        assert(!memcmp(saved,&t,sizeof(t)));
    }
}

int main(void) {
    maps();
    samples();
    tracks();
    malformed();
    printf("{\"seed\":%u,\"maps\":%d,\"os_oracle_maps\":%d,\"iq_frames\":%d,"
           "\"tracker_updates\":%d,\"malformed_updates\":%d}\n",
           0x52434431u,MAPS,MAPS/4,IQ_FRAMES,TRACK_UPDATES,BAD_UPDATES);
    return 0;
}
