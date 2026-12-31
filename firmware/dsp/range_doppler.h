#ifndef RC_RANGE_DOPPLER_H
#define RC_RANGE_DOPPLER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* One DSP worker owns the non-reentrant workspace. Each complex sample is I,Q. */
bool rc_map(const int16_t *iq, size_t pairs, uint32_t out[64][32]);

/* Diagnostic views of the last successful frame. Invalidated by the next map. */
const int16_t *rc_range_trace(void);   /* [32 chirps][64 ranges][2] */
const int16_t *rc_doppler_trace(void); /* [64 ranges][32 centred columns][2] */
uint32_t rc_saturations(void);         /* Q15 input components at either rail */

#endif
