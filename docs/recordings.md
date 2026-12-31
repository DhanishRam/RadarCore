# Recorded receiver validation

The included [BGT60TR13C acquisition](../examples/receiver.md) contains 256 frames with three receiver channels. Each channel contains eight chirps of 64 real ADC samples. The bundled profile records a sweep from 58 to 63.5 GHz, 2 MS/s and a chirp interval of approximately 591.125 µs. See [receiver.json](../examples/receiver.json) for the full device settings.

## Exact procedure

1. Check the original SHA-256 and the non-pickled array shape, dtype and input range. Reject malformed arrays.
2. Process each receiver independently. Remove the per-chirp mean and apply a constant gain of 1/1024. The adapter rejects saturation. It sets Q to zero and places the acquired samples in a centred zero-padded 32 × 128 grid. Padding adds no physical resolution.
3. Send the Q15 bytes to the release ELF in 12 diagnostic banks of 64 frames each. Disable repair because most padded chirps are intentionally zero. Ignore tracker output and all synthetic-profile SI coordinates. The test compares Doppler and range bin indices only.
4. Independently compute a double-precision direct DFT, including both periodic Hann windows, using complex matrix products. Compare Q15 power divided by 32768² with reference power. Report the strongest cell, peak error in dB, and the Frobenius norm of the difference divided by the reference norm.

All 768 channel maps selected the same top cell. The largest absolute peak error was 0.2343 dB rounded up. Relative map error had median 2.01% and maximum 5.61%. Some channels share a scene. These are 256 physical frame times. The 768 comparisons are not independent scene trials.

Run `make measured`. Inspect `evidence/measured.json` and `evidence/runs/recorded_<receiver>_<offset>/`. The release verifier re-creates each Q15 input, checks its digest and recomputes every map score from UART.

The dominant bin is (2, 0) on all 768 maps, outside the detector's range gate. A perfect top-bin count alone says nothing about recall on labelled objects.

## Independent labelled maps

The [CARRADA fixture and conversion notes](../examples/carrada.md) pin three source archives, labels and checksums. The first 100 maps calibrate a per-cell median background. The other 93 come from a different recording. The calibration and test labels were inspected during development. Treat the split as a transfer check and reserve an untouched third session for future confirmation.

The offline adapter keeps the maximum within each four-row, two-column tile and rounds to 0.01 dB. It converts the result to relative linear power, with optional subtraction of the per-cell median in dB before conversion. It normalizes each map to fit integer arithmetic. This adapter runs on the host. The resulting 64 by 32 arrays enter the same C CFAR function as the Arm application, before tracking. The ADC repair stage is bypassed. The scorer uses the source grid, no conversion to the simulated sensor's metres or speeds.

A target is matched at most once. A proposed cell centre must fall within its labelled box expanded by half a pooled bin on each side, with wrapping on the Doppler axis. Every label enters the recall denominator, including objects beyond the detector's searchable region. Matching ignores semantic class. This lenient location criterion is easier than precise localization. Reported precision is relative to the available annotations. Some unmatched peaks may be legitimate unannotated clutter.

The observer compares all retained peaks, the top one, the top two and an operating point where a peak must exceed a fraction of the frame's strongest peak. Ratios are powers of two from 1 to 256. Only the first session's aggregate F1 selects the ratio. Results are in [the measurement ledger](results.md#labelled-detection). The mirror drops source timestamps, intervals without labels and persistent identifiers. It cannot measure elapsed false-track rate or identity consistency.

## Injected tracks on a recorded background

Run `make hybrid`. Four 64-frame blocks reuse the first BGT60TR13C channel. Each adapted background is multiplied by 0.15, then combined with a matched synthetic noise draw at RMS 0.001 and either no injection, amplitude 0.004 or amplitude 0.04. A moving target has a speed of ±2.25 Doppler bins. Compare automatic processing with mode 3 on identical input bytes. The tracker restarts between blocks. The time grid, signal and truth are synthetic. The measured component retains its original padding and does not represent a calibrated sensor operating at the simulated waveform.

The empty-injection control still contains real energy. Its unmatched reports are useful diagnostics of residual structure. A low unmatched count could also indicate loss of that structure. The paired responses cannot establish sensitivity to real objects. The release test assesses only retention and identity of the injected paths.

## Further recordings

The larger parking-lot and SyMeRAD60 corpora are outside this distribution. A useful follow-up would retain raw timesteps, channel calibration and independent truth for empty frames, crossings and stationary reflectors.
