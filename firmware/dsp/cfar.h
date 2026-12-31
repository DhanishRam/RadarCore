#ifndef RC_CFAR_H
#define RC_CFAR_H

#include <stdbool.h>
#include <stdint.h>

enum { RC_MAX_PEAKS = 16 };
enum {
    RC_BASELINE = 0, RC_AUTO = 1, RC_FORCE_OS = 2,
    RC_NO_MITIGATION = 3, RC_BLANK = 4
};

/* One bank and one DSP worker. Configure before the first map. */
void rc_configure(unsigned mode);
unsigned rc_mode(void);
uint32_t rc_gain_shift(void);
uint32_t rc_degraded(void);
uint32_t rc_floor_estimate(uint32_t level);
void rc_note_quality(uint32_t shift, bool degraded);
void rc_note_rails(uint32_t count);
bool rc_overdriven(void);
void rc_note_mitigation(uint32_t samples);
uint32_t rc_mitigation(void);
unsigned rc_detector_mode(void);    /* 0 CA, 1 OS */

typedef struct {
    uint16_t cell;  /* range * 32 + (signed Doppler + 16) */
    uint32_t power;
} rc_peak_t;

typedef struct {
    uint16_t raw, grouped, count, excess;
    rc_peak_t peaks[RC_MAX_PEAKS];   /* descending power, then ascending cell */
    uint8_t confidence[RC_MAX_PEAKS]; /* linear power/noise, 0 = unavailable */
} rc_detections_t;

bool rc_cfar(const uint32_t map[64][32], rc_detections_t *out);

#endif
