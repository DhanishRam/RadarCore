#include "dsp/cfar.h"
#include "dsp/mitigation.h"
#include "tracking/kalman.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "FAIL %s:%d %s\n", __func__, __LINE__, #expr); exit(1); \
} } while (0)

static uint32_t map[64][32];

static void cfar_boundaries(void) {
    rc_detections_t d;
    CHECK(!rc_cfar(NULL, &d));
    CHECK(!rc_cfar(map, NULL));
    CHECK(rc_cfar(map, &d));
    CHECK(d.raw == 0 && d.grouped == 0 && d.count == 0 && d.excess == 0);
    map[3][5] = map[60][8] = 100;
    map[4][16] = map[59][16] = 1;
    CHECK(rc_cfar(map, &d));
    CHECK(d.raw == 2 && d.grouped == 2 && d.count == 2);
    CHECK(d.peaks[0].cell == 144 && d.peaks[1].cell == 1904);

    memset(map, 0, sizeof map);
    map[12][31] = map[12][0] = UINT32_MAX;
    CHECK(rc_cfar(map, &d));
    CHECK(d.raw == 2 && d.count == 1);
    CHECK(d.peaks[0].cell == 384 && d.peaks[0].power == UINT32_MAX);
    map[12][0] = UINT32_MAX - 1;
    CHECK(rc_cfar(map, &d));
    CHECK(d.raw == 2 && d.count == 1 && d.peaks[0].cell == 415);

    /* Column 29 is three Doppler bins from column 0. A training
       value of 100 puts the wrapped test threshold between 13 and 14. */
    memset(map, 0, sizeof map);
    map[20][29] = 100;
    map[20][0] = 13;
    CHECK(rc_cfar(map, &d) && d.raw == 1);
    map[20][0] = 14;
    CHECK(rc_cfar(map, &d) && d.raw == 2);
}

static void cfar_widening(void) {
    rc_detections_t d;
    memset(map, 0xff, sizeof map);
    CHECK(rc_cfar(map, &d) && d.raw == 0);
    for (int i = 0; i < 64; i++)
        for (int j = 0; j < 32; j++) map[i][j] = 500000000u;
    /* Independent calculation gives alpha * floor = 3675936225.69656... */
    map[10][16] = 3675936225u;
    CHECK(rc_cfar(map, &d) && d.raw == 0);
    map[10][16]++;
    CHECK(rc_cfar(map, &d) && d.raw == 1 && d.peaks[0].cell == 336);
}

static void cfar_ranking(void) {
    memset(map, 0, sizeof map);
    for (int r = 10; r <= 40; r += 10)
        for (int k = 0; k < 5; k++)
            map[r][6*k] = (uint32_t)(r + k);
    rc_detections_t d;
    CHECK(rc_cfar(map, &d));
    CHECK(d.raw == 20 && d.grouped == 20 && d.count == 16 && d.excess == 4);
    CHECK(d.peaks[0].cell == 1304 && d.peaks[15].cell == 344);
    for (int i = 1; i < 16; i++) CHECK(d.peaks[i-1].power > d.peaks[i].power);
}

static rc_detections_t isolated_peak(uint32_t power) {
    rc_detections_t d;
    for (int r=0;r<64;r++) for (int c=0;c<32;c++) map[r][c]=100;
    map[24][15]=power;
    CHECK(rc_cfar(map,&d));
    CHECK(d.count==1 && d.peaks[0].power==power);
    return d;
}

/* A threshold excursion can be a valid CFAR peak without being enough
 * evidence to open or confirm a track. */
static void initiation(void) {
    rc_tracker_t t;
    rc_tracker_reset(&t);
    rc_detections_t low=isolated_peak(800), medium=isolated_peak(1600);
    rc_detections_t empty={0}, strong=isolated_peak(4200);
    for (unsigned k=0;k<8;k++) {
        CHECK(rc_tracker_step(&t,&low,50000*k));
        CHECK(!t.tracks[0].id);
    }

    CHECK(rc_tracker_step(&t,&medium,400000));
    uint32_t id=t.tracks[0].id;
    CHECK(id && !t.tracks[0].confirmed);
    CHECK(rc_tracker_step(&t,&empty,450000));
    CHECK(rc_tracker_step(&t,&medium,500000));
    CHECK(t.tracks[0].id==id && !t.tracks[0].confirmed);
    CHECK(rc_tracker_step(&t,&empty,550000));
    CHECK(rc_tracker_step(&t,&medium,600000));
    CHECK(t.tracks[0].id==id && t.tracks[0].confirmed);

    rc_tracker_reset(&t);
    CHECK(rc_tracker_step(&t,&strong,0));
    CHECK(rc_tracker_step(&t,&strong,50000));
    CHECK(t.tracks[0].confirmed);
    CHECK(rc_tracker_step(&t,&low,100000));
    CHECK(t.tracks[0].coast==1);

    /* Legacy comparison bypasses confidence checks. */
    rc_configure(RC_BASELINE);
    rc_tracker_reset(&t);
    CHECK(rc_tracker_step(&t,&low,0) && !t.tracks[0].confirmed);
    CHECK(rc_tracker_step(&t,&low,50000) && t.tracks[0].confirmed);
    rc_configure(RC_AUTO);
}

/* OS rank 42 on a flat floor of 100 puts the cutoff at 558.87.
 * A single bright training cell must not mask this smaller target. */
static void ordered_statistic(void) {
    rc_detections_t d;
    for (int r=0;r<64;r++) for (int c=0;c<32;c++) map[r][c]=100;
    map[20][29]=UINT32_MAX;
    map[20][0]=559;
    rc_configure(RC_NO_MITIGATION);
    CHECK(rc_cfar(map,&d) && d.count==1);
    rc_configure(RC_FORCE_OS);
    CHECK(rc_cfar(map,&d) && d.count==2);
    CHECK(d.peaks[1].cell==640);
    map[20][0]=558;
    CHECK(rc_cfar(map,&d) && d.count==1);
    rc_configure(RC_AUTO);
}

/* Compare exact counters, ranking and confidence against the full scan,
 * including full-scale spikes and random maps with dense detections. */
static void sliding_matches_full_scan(void) {
    rc_detections_t a,b;
    uint32_t seed=0x52e1;
    for(int k=0;k<20;k++) {
        for(int r=0;r<64;r++) for (int c=0;c<32;c++) {
            seed=1664525u*seed+1013904223u;
            map[r][c]=seed%17 ? seed>>9 : seed;
        }
        rc_configure(RC_BASELINE);
        CHECK(rc_cfar(map,&a));
        rc_configure(RC_NO_MITIGATION);
        CHECK(rc_cfar(map,&b));
        CHECK(a.raw==b.raw && a.count==b.count && a.grouped==b.grouped && a.excess==b.excess);
        for (int i=0;i<a.count;i++) {
            CHECK(a.peaks[i].cell==b.peaks[i].cell && a.peaks[i].power==b.peaks[i].power);
            CHECK(a.confidence[i]==b.confidence[i]);
        }
    }
    rc_configure(RC_AUTO);
}

static void interference(void) {
    static int16_t iq[8192];
    int16_t clean[256];
    rc_mask_t mask;
    for(int m=0;m<32;m++) for(int n=0;n<128;n++) {
        iq[m*256+2*n]=(int16_t)(7000+10*m);
        iq[m*256+2*n+1]=(int16_t)(-1000-10*m);
    }
    rc_configure(RC_AUTO);
    rc_detect(iq,&mask);
    CHECK(!rc_mitigation() && !rc_detector_mode());

    /* Whole chirp runs at both boundaries, an interior run, and an
     * isolated rail on an otherwise clean chirp. */
    for(int m=0;m<32;m++) if(m<8 || m==14 || m==15 || m==31)
        for(int n=0;n<128;n++) iq[m*256+2*n+1]=14000;
    iq[23*256+36]=INT16_MIN;
    rc_detect(iq,&mask);
    CHECK(rc_mitigation()==11*128+1 && rc_detector_mode()==1);
    rc_repair(iq,0,&mask,clean);
    CHECK(clean[0]==7080 && clean[1]==-1080);
    rc_repair(iq,31,&mask,clean);
    CHECK(clean[254]==7300 && clean[255]==-1300);
    rc_repair(iq,15,&mask,clean);
    CHECK(clean[0]==7150 && clean[1]==-1150);
    rc_repair(iq,23,&mask,clean);
    CHECK(clean[36]==7230 && clean[37]==-1230 && clean[38]==7230);
    CHECK(iq[23*256+36]==INT16_MIN);
    rc_configure(RC_BLANK);
    rc_detect(iq,&mask);
    rc_repair(iq,23,&mask,clean);
    CHECK(clean[36]==0 && clean[37]==0 && clean[38]==7230);
    rc_configure(RC_NO_MITIGATION);
    rc_detect(iq,&mask);
    CHECK(!rc_mitigation() && !rc_detector_mode());
    rc_configure(RC_AUTO);
}

static void rotating_gap(void) {
    static int16_t iq[8192],out[256];
    const int a[4]={8000,0,-8000,0};
    for(int m=0;m<32;m++)for(int n=0;n<128;n++) {
        iq[m*256+2*n]=m>=10 && m<=15 ? 25000 : a[m%4];
        iq[m*256+2*n+1]=a[(m+3)%4];
    }
    rc_configure(RC_AUTO);
    rc_mask_t mask;
    rc_detect(iq,&mask);
    CHECK(q15_clip(INT32_MAX)==32767 && q15_clip(INT32_MIN)==-32768);
    rc_repair(iq,14,&mask,out);
    CHECK(abs(out[0]+8000)<3 && abs(out[1])<3);
    rc_repair(iq,12,&mask,out);
    CHECK(abs(out[0]-8000)<3 && abs(out[1])<3);
    for(int i=0;i<64;i++)for(int j=0;j<32;j++)map[i][j]=100;
    map[20][16]=1000000; map[23][16]=15000;
    rc_detections_t d;
    CHECK(rc_cfar(map,&d) && d.count==2);
    rc_configure(RC_AUTO);
    CHECK(rc_cfar(map,&d) && d.count==2 && rc_detector_mode());
    rc_configure(RC_AUTO);
}

static void track_tests(void) {
    rc_tracker_t tr;
    rc_tracker_reset(&tr);
    rc_detections_t det={.count=1,.peaks={{400,10000}}};
    CHECK(rc_tracker_step(&tr,&det,0xffffff00u));
    CHECK(tr.tracks[0].id && !tr.tracks[0].confirmed);
    CHECK(rc_tracker_step(&tr,&det,49744));
    CHECK(tr.tracks[0].confirmed);
    CHECK(!rc_tracker_step(&tr,&det,49744));
    det.count=2;det.peaks[0].cell=401;det.peaks[1]=(rc_peak_t){399,10000};
    CHECK(rc_tracker_step(&tr,&det,99744));
    CHECK(tr.tracks[0].cell==399);
    det.count=0;
    for(int i=1;i<=4;i++){
        CHECK(rc_tracker_step(&tr,&det,99744+50000*i));
        if(i<4) CHECK(tr.tracks[0].confirmed && tr.tracks[0].coast==i);
    }
    CHECK(!tr.tracks[0].id);
    det.count=1;
    CHECK(rc_tracker_step(&tr,&det,349744));
    tr.tracks[0].range_m=NAN;
    CHECK(!rc_tracker_step(&tr,&det,399744));
    rc_tracker_reset(&tr);
    det=(rc_detections_t){.count=1,.peaks={{400,10000},{800,9999},{1200,9998}}};
    CHECK(rc_tracker_step(&tr,&det,0));
    tr.next_id=UINT32_MAX;
    det.count=3;
    CHECK(rc_tracker_step(&tr,&det,50000));
    CHECK(tr.tracks[0].id==1 && tr.tracks[1].id==UINT32_MAX && tr.tracks[2].id==2);
    det.count=17;
    CHECK(!rc_tracker_step(&tr,&det,449744));
}
static void support_limits(void) {
    static int16_t iq[8192];
    rc_mask_t mask;
    int16_t out[256];
    rc_configure(RC_AUTO);
    CHECK(rotation(iq,UINT32_MAX)==0);
    for(int n=0;n<4096;n++) iq[n*2]=32;
    iq[4]=INT16_MIN;
    rc_detect(iq,&mask);
    CHECK(rc_mitigation()==1 && rc_gain_shift()==9);
    rc_configure(RC_AUTO);
    for(int m=0;m<32;m++) for(int n=0;n<128;n++)
        iq[m*256+2*n]=m<3?7000:16000;
    rc_detect(iq,&mask);
    CHECK(rc_degraded() && !rc_mitigation());
    for(int m=0;m<32;m++) for(int n=0;n<128;n++)
        iq[m*256+2*n]=(int16_t)(10000*cos(2*3.14159265*m/16));
    rc_configure(RC_AUTO);
    rc_detect(iq,&mask);
    CHECK(!rc_mitigation());
    /* Force both boundary cases and an unrecoverable column. */
    for(int i=0;i<2;i++) {
        for(int m=0;m<32;m++) {
            double phase=2*3.141592653589793*(i?0.25:-0.25)*m/32;
            iq[256*m]=(int16_t)(8000*cos(phase));
            iq[256*m+1]=(int16_t)(8000*sin(phase));
            for(int n=1;n<128;n++) {
                iq[256*m+2*n]=iq[256*m];
                iq[256*m+2*n+1]=iq[256*m+1];
            }
        }
        mask=(rc_mask_t){.phase=rotation(iq,0)};
        CHECK(mask.phase==(i?64u:8128u));
        mask.bad[0]=UINT32_MAX;
        mask.bad[1]=i?0xfffffffcu:0x3fffffffu;
        mask.bad[2]=i?(1u<<31):1u;
        mask.bad[3]=i?0xfffffffeu:0x7fffffffu;
        mask.bad[4]=0x17;
        rc_repair(iq,i?31:0,&mask,out);
        CHECK(out[0]==0 && out[1]==0);
        CHECK(abs(out[2]-iq[(i?31:0)*256])<80);
    }
}
static void majority_burst(void) {
    static int16_t iq[8192];
    rc_mask_t mask;
    rc_configure(RC_AUTO);
    for(int m=0;m<32;m++) for(int n=0;n<128;n++)
        iq[m*256+n*2]=(m<17)?15000:7000;
    rc_detect(iq,&mask);
    CHECK(rc_mitigation()==17*128 && mask.dirty==0x1ffff);
    CHECK(!rc_degraded() && !rc_gain_shift());
    for(int n=0;n<4096;n++) iq[n*2]=15000;
    rc_detect(iq,&mask);
    CHECK(!rc_mitigation() && rc_degraded());
    rc_configure(RC_AUTO);
    for(int n=0;n<4096;n++) iq[n*2]=n<28*128?200:32;
    rc_detect(iq,&mask);
    CHECK(rc_degraded() && rc_gain_shift()==9 && rc_mitigation()==28*128);
    for(int m=0;m<32;m++) for(int n=0;n<128;n++) {
        double a=2*3.141592653589793*2.4*m/32;
        iq[m*256+2*n]=(int16_t)(m>=8 && m<24 ? 20000:8000*cos(a));
        iq[m*256+2*n+1]=(int16_t)(8000*sin(a));
    }
    rc_configure(RC_AUTO);
    rc_detect(iq,&mask);
    int16_t x[256];
    rc_repair(iq,16,&mask,x);
    CHECK(abs(x[0]-2472)<120 && abs(x[1]-7608)<120);
    CHECK(rc_exponent(1)==12 && rc_exponent(0)==0 && rc_exponent(UINT32_MAX)==0);
    memset(iq,0,sizeof iq);
    rc_detect(iq,&mask);
    CHECK(!rc_gain_shift() && !rc_mitigation());
    rc_configure(RC_AUTO);
    CHECK(rc_floor_estimate(400)==400 && rc_floor_estimate(2000)==501);
    CHECK(rc_floor_estimate(200)==200);
    rc_configure(RC_AUTO);
    CHECK(rc_floor_estimate(2000)==2000);
    memset(map,0,sizeof map);
    map[30][15]=1;
    rc_detections_t d;
    CHECK(rc_cfar(map,&d) && d.count==1 && d.confidence[0]==1);
    for(unsigned train=0;train<=56;train++) {
        map[30][15]=100;
        map[30][18]=train;
        CHECK(rc_cfar(map,&d) && d.count && d.confidence[0]==100);
    }
    map[30][15]=1;
    map[30][18]=0;
    rc_configure(RC_FORCE_OS);
    CHECK(rc_cfar(map,&d) && d.count==1 && d.confidence[0]==1);
    rc_configure(RC_AUTO);
}

int main(void) {
    support_limits();
    majority_burst();
    memset(map,0,sizeof map);
    rc_note_rails(300); CHECK(rc_overdriven());
    rc_note_rails(0); CHECK(!rc_overdriven());
    track_tests();
    rc_configure(RC_NO_MITIGATION);
    cfar_boundaries();
    cfar_widening();
    cfar_ranking();
    rc_configure(RC_AUTO);
    initiation();
    ordered_statistic();
    sliding_matches_full_scan();
    interference();
    rotating_gap();
    puts("PASS portable CFAR and Kalman");
    return 0;
}
