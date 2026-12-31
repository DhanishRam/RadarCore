# How a cell becomes a track

## What failed

The original detector found the injected +10 dB target in all 200 frames. It also returned 481 unmatched grouped peaks. In four 64-frame noise banks, 104 frames contained confirmed objects. The old initiator could combine two unrelated peaks under a broad gate. A threshold crossing, a peak and a published object therefore need three different counters.

In the short tone experiment an interferer repeatedly created peaks near the same range. Tightening initiation alone could not reject this coherent disturbance. The code now tests sample repair and confirmation separately.

## Fixed-point signal path

The board admits exactly 4,096 complex pairs per frame. The worker keeps the original slot unchanged. It computes per-chirp mean and peak complex power before windowing. The old median could follow the interference after 17 of 32 chirps. The new estimator looks for the largest adjacent jump over 25% in the sorted means and takes the lower cluster's median. Broad power distributions without a clear split and rapid repeated transitions are evidence of beating. The screen avoids whole-chirp rejection when it detects this pattern.

The inter-frame estimate can fall immediately and rises at most 25% plus one power count per update after initialization. A sudden uniform scene change falls back to current observations. Less than four supporting chirps triggers a median fallback. Fewer than eight, a large level change or more than 3,072 masked samples flags degraded confidence. A continuous coherent disturbance from startup may be indistinguishable from a stationary return. The flag cannot detect all such ambiguities. The supervisor clears the history after quiescent cancellation.

For individual outliers the power limit is the greater of six times that reference and the smaller of sixteen times the reference and 2²⁹. After excluding those samples, a chirp above 1.8 times the reference is masked as a whole. The mask costs 128 words plus two state words on the worker stack.

Blanking replaces flagged samples with zero. The automatic mode interpolates I and Q across clean adjacent chirps at the same fast-time index. It holds the clean boundary at an edge and uses zero for a wholly corrupted column. Large gaps need special treatment. Ordinary interpolation across six missing chirps created a second apparent velocity for one target. The regression uses a complex tone advancing by a quarter-turn per chirp.

For at least 384 flagged samples the worker estimates the common phase increment from adjacent clean chirps, sampling every fourth fast-time index. It evaluates 32 unit phasors, requiring correlation above approximately 0.7. For a coherent nonzero increment and a gap of at least three missing samples it fits a fractional phase by interpolating the correlation peak and rotates up to four clean samples from the nearer boundary to the missing time. Averaging these samples reduces coherent repetition of edge noise. Q15 products accumulate in signed 32 bits with clipping on conversion. Weak correlation falls back to interpolation. Different velocities in the same corrupted interval can violate the shared-phase assumption.

The gain estimator uses the largest complex magnitude that survived masking. A single removed rail therefore cannot waste the block's dynamic range. A nonzero peak can be scaled by a power of two up to 4,096 with magnitude bounded by 16,384 counts. A shift below two keeps nominal data at unity. Zero data, legacy mode and mode 3 use unity. Divide exported cell power by 4 raised to `gain_shift` when comparing across blocks in original Q15 units. The original ADC quantization remains irreversible. The synthetic RMS sweep covers 0.00025 through 0.08 of normalized full scale.

The two CMSIS-DSP transforms use periodic Hann windows and stage scaling. Static scratch stores only the 32 × 64 complex range bins and the 64 × 32 power map. Diagnostic firmware additionally stores the intermediate complex Doppler map. The host compares these traces to double precision [references](signal-model.md).

## Detection and association

Each 9 × 9 neighbourhood excludes a 5 × 5 guard, leaving 56 training cells. Doppler wraps. Range does not. Range cells 4 through 59 give 1,792 tests per frame. A strict comparison and deterministic tie breaking precede the 16-peak cap.

- CA-CFAR evaluates the cell power times 8,508,819 against the training sum times 1,117,067. Rolling 64-bit column and row sums match the full scan on the differential test set.
- OS-CFAR uses the 42nd smallest training value and multiplier 5.588717. Finding 15 samples at or above the test cutoff permits early rejection. The full rank is needed for the surviving local peaks.
- Automatic selection uses OS following repair. On a clean map it runs the sliding detector first. If a top detection with confidence at least 200 has a local maximum at least 1/128 as strong in its training ring, it repeats the map with OS. This helps a weaker neighbour at extra compute cost. It cannot resolve two returns in the same main lobe.

Confidence is a capped linear power-to-background ratio. The CA mean has a one-count lower bound so that going from zero to one training count cannot raise a weak cell's confidence. OS also uses one count for an empty reference. It is neither a probability nor a calibrated SNR in dB. Unlabelled ratios of zero are reserved for external callers with no training estimate. The improved tracker requires at least 12 for supplied values. An unconfirmed track uses a squared innovation gate of 2. Two consecutive observations with ratios at least 32 confirm it quickly. Other candidates need three observations in their first five updates. A candidate with three misses cannot reach that bound. The normal initiation floor is 1/100 of the strongest peak power. More than 256 input components at a rail raises this to 1/20 to limit harmonic tracks. That can hide genuine weak returns.

Mode 0 preserves the two-state comparison. The other modes propagate range, radial velocity and acceleration at the measured sample interval. The [motion model](motion.md) separates the association allowance from the quantization variance used during correction. The smallest eligible squared Mahalanobis innovation wins up to 9.21, with ID and cell as tie breakers. This greedy association is bounded but can make a locally attractive wrong choice. Three missed detections can coast. A fourth deletes the track. The estimator computes on a private copy and only commits to the still-current generation.

## Reading the experiments

| Mode | Front end | Detector | Confirmation |
| --- | --- | --- | --- |
| 0 legacy | Original data | Full CA | Legacy two hits |
| 1 auto | Phase-aware repair | Sliding CA with OS fallback | Confidence gates |
| 2 ordered | Phase-aware repair | Forced OS | Confidence gates |
| 3 ca | Original data | Sliding CA | Confidence gates |
| 4 blank | Zero flagged samples | OS on flagged samples, otherwise CA | Confidence gates |

Mode 0 replays the historical algorithm in the current binary. RAM and whole-system instruction counts therefore reflect the same current scheduler and logger. The historical memory reference comes from the original separate image.

Independent scoring maximizes one-to-one matches within one bin on both axes, then minimizes squared bin error. Every remaining published track contributes one false report for that frame, including coasts. Repeated reports from the same ID are not distinct objects. A miss in the three-frame outage is expected. A valid prediction can bridge it. Ground truth stays outside the emulator.
