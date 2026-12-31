#ifndef RC_KALMAN_H
#define RC_KALMAN_H

#include "../dsp/cfar.h"

enum { RC_MAX_TRACKS = 4 };

typedef struct {
    uint32_t id;                /* 0 means unused */
    float range_m, velocity_mps;
    float p00, p01, p11;        /* range and velocity covariance */
    uint16_t cell;              /* measurement this frame or UINT16_MAX */
    uint8_t coast;              /* consecutive misses */
    bool confirmed;             /* valid output, including short coasts */
    uint8_t confidence;         /* last associated local power/noise */
    uint8_t age,hits;           /* tentative track's initiation window */
    float acceleration_mps2;
    float p02, p12, p22;        /* acceleration column, zero in mode 0 */
} rc_track_t;

typedef struct {
    rc_track_t tracks[RC_MAX_TRACKS];
    uint32_t next_id, timestamp_us;
    bool started;
} rc_tracker_t;

void rc_tracker_reset(rc_tracker_t *tracker);
bool rc_tracker_step(rc_tracker_t *tracker, const rc_detections_t *det,
                     uint32_t timestamp_us);

#endif
