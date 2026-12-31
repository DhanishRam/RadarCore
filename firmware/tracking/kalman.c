#include "kalman.h"
#include <stddef.h>

#define DR 0.99930819333f
#define DV 0.97588690755f
#define VR (DR*DR)
#define VV (DV*DV)
#define INITIAL_ACC_VAR 16.0f   /* (m/s^2)^2 */
#define ACC_DIFFUSION 8.0f      /* acceleration variance per second */
#define QUANT_VAR (1.0f/12.0f)  /* variance of uniform [-1/2, 1/2] bin error */

enum { MIN_RATIO=12, STRONG_RATIO=32, INIT_FRAMES=5, INIT_HITS=3 };

/* Zero is reserved for callers that supply peaks without training data. */
static bool strong(uint8_t ratio) { return !ratio || ratio>=STRONG_RATIO; }

void rc_tracker_reset(rc_tracker_t *t) {
    if(t) *t=(rc_tracker_t){.next_id=1};
}
static bool healthy(const rc_track_t *x) {
    /* A symmetric 3x3 matrix is positive semidefinite iff every principal
     * minor is nonnegative. Mode 0 has an all-zero final row and column. */
    float rv=x->p00*x->p11-x->p01*x->p01;
    float ra=x->p00*x->p22-x->p02*x->p02;
    float va=x->p11*x->p22-x->p12*x->p12;
    float det=rv*x->p22-x->p00*x->p12*x->p12-x->p11*x->p02*x->p02+
              2*x->p01*x->p02*x->p12;
    return __builtin_isfinite(x->range_m) && __builtin_isfinite(x->velocity_mps) &&
        __builtin_isfinite(x->acceleration_mps2) && __builtin_isfinite(det) &&
        x->p00>=0 && x->p11>=0 && x->p22>=0 && rv>=0 && ra>=0 && va>=0 && det>=0;
}

static void predict(rc_track_t *x,float dt,bool baseline) {
    float q=dt*dt;
    x->range_m+=dt*x->velocity_mps;
    if(baseline) {
        x->acceleration_mps2=x->p02=x->p12=x->p22=0;
        x->p00+=2*dt*x->p01+q*x->p11+q*q;
        x->p01+=dt*x->p11+2*dt*q;
        x->p11+=4*q;
        return;
    }
    /* Apply the random acceleration increment first, then propagate FPF'.
     * F = [[1,dt,h],[0,1,dt],[0,0,1]]. Keep only the upper triangle. */
    float h=0.5f*q;
    x->range_m+=h*x->acceleration_mps2;
    x->velocity_mps+=dt*x->acceleration_mps2;
    x->p22+=ACC_DIFFUSION*dt;
    x->p00+=2*dt*x->p01+q*x->p11+2*h*(x->p02+dt*x->p12)+h*h*x->p22;
    x->p01+=dt*(x->p11+x->p02)+(q+h)*x->p12+dt*h*x->p22;
    x->p11+=2*dt*x->p12+q*x->p22;
    x->p02+=dt*x->p12+h*x->p22;
    x->p12+=dt*x->p22;
}

/* H observes the first two states. Use the one-bin association allowance
 * even when correction uses the smaller peak quantization variance. */
/* Doppler occupies the five least significant cell bits. */
static unsigned range_bin(uint16_t cell) {return cell>>5;}
static float innovation(rc_track_t *x,uint16_t cell,bool update,bool baseline) {
    float r=range_bin(cell)*DR-x->range_m;
    float v=((int)(cell%32)-16)*DV-x->velocity_mps;
    float scale=(update && !baseline)?QUANT_VAR:1.0f;
    float vr=VR*scale,vv=VV*scale;
    float a=x->p00+vr,b=x->p01,c=x->p11+vv;
    float inv=1.0f/(a*c-b*b);
    float u=(c*r-b*v)*inv,w=(a*v-b*r)*inv;
    if(update) {
        /* The measured block uses K=I-R S^-1. The last row is P_a,z S^-1. */
        x->range_m+=r-vr*u; x->velocity_mps+=v-vv*w;
        x->p00=vr-vr*vr*c*inv; x->p01=vr*vv*b*inv; x->p11=vv-vv*vv*a*inv;
        if(!baseline) {
            float kr=(c*x->p02-b*x->p12)*inv;
            float kv=(a*x->p12-b*x->p02)*inv;
            x->acceleration_mps2+=kr*r+kv*v;
            x->p22-=kr*x->p02+kv*x->p12;
            x->p02=vr*kr;
            x->p12=vv*kv;
        }
        x->cell=cell;
    }
    return r*u+v*w;
}
bool rc_tracker_step(rc_tracker_t *t,const rc_detections_t *det,uint32_t timestamp_us) {
    if(!t || !det || det->count>RC_MAX_PEAKS) return false;
    for(int j=0;j<det->count;j++) if(det->peaks[j].cell>=2048) return false;
    uint32_t delta=timestamp_us-t->timestamp_us;
    if(t->started && (!delta || delta>=0x80000000u))return false;
    rc_tracker_t next=*t;
    /* Three missed releases plus one sample period is the maximum
     * useful prediction interval. Preserve ID allocation on reacquisition. */
    if(t->started && delta>4u*50000u)
        for(int i=0;i<RC_MAX_TRACKS;i++) next.tracks[i]=(rc_track_t){0};
    next.timestamp_us=timestamp_us; next.started=true;
    bool used[RC_MAX_PEAKS]={0},hit[RC_MAX_TRACKS]={0};
    bool baseline=rc_mode()==RC_BASELINE;
    for(int j=0;j<det->count;j++)
        used[j]=!baseline && det->confidence[j] && det->confidence[j]<MIN_RATIO;
    for(int i=0;i<4;i++) {
        rc_track_t *x=&next.tracks[i];
        if(!x->id)continue;
        if(!healthy(x))return false;
        predict(x,delta*1.e-6f,baseline);
        if(!x->confirmed) x->age++;
    }
    for(;;) {
        float best=9.21f;
        int a=-1,b=-1;
        for(int i=0;i<4;i++) {
            rc_track_t *x=&next.tracks[i];
            if(hit[i] || !x->id)continue;
            for(int j=0;j<det->count;j++) if(!used[j]) {
                float cost=innovation(x,det->peaks[j].cell,false,baseline);
                if(!baseline && !x->confirmed && cost>2.0f)continue;
                if(cost<best || (cost==best && (a<0 || x->id<next.tracks[a].id ||
                    (x->id==next.tracks[a].id && det->peaks[j].cell<det->peaks[b].cell)))) {
                    a=i;b=j;best=cost;
                }
            }
        }
        if(a<0)break;
        rc_track_t *x=&next.tracks[a];
        innovation(x,det->peaks[b].cell,true,baseline);
        if(!x->confirmed) {
            x->hits++;
            x->confirmed=baseline || x->hits>=INIT_HITS ||
                (!x->coast && strong(x->confidence) && strong(det->confidence[b]));
        }
        x->confidence=det->confidence[b];
        x->coast=0;
        hit[a]=true;used[b]=true;
    }
    for(int i=0;i<4;i++) {
        rc_track_t *x=&next.tracks[i];
        if(!x->id)continue;
        if(!healthy(x))return false;
        if(!hit[i]){
            x->cell=UINT16_MAX;
            x->coast++;
        }
        if(x->coast>3 || (!x->confirmed &&
           (baseline || x->age>=INIT_FRAMES || x->coast>INIT_FRAMES-INIT_HITS)))
            *x=(rc_track_t){0};
    }
    /* Severe clipping creates strong harmonics. Narrow the initiation window only. */
    unsigned dynamic_range=(!baseline && rc_overdriven())?20u:100u;
    for(int j=0;j<det->count;j++) {
        rc_peak_t p=det->peaks[j];
        if(used[j] || (uint64_t)p.power*dynamic_range<det->peaks[0].power)continue;
        for(int i=0;i<4;i++) if(!next.tracks[i].id) {
            bool taken;
            do {
                if(!next.next_id)next.next_id=1;
                taken=false;
                for(int k=0;k<4;k++) if(next.tracks[k].id==next.next_id) taken=true;
                if(taken)next.next_id++;
            } while(taken);
            float scale=baseline?1.0f:QUANT_VAR;
            next.tracks[i]=(rc_track_t){.id=next.next_id++,.cell=p.cell,.range_m=range_bin(p.cell)*DR,
                   .velocity_mps=((int)(p.cell%32)-16)*DV,.p00=VR*scale,.p11=VV*scale,
                   .p22=baseline?0.0f:INITIAL_ACC_VAR,
                   .age=1,.hits=1,.confidence=det->confidence[j]};
            break;
        }
    }
    *t=next;
    return true;
}
