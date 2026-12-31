# RadarCore v3 · supplemental validation

The most important failure is a persistent echo. The detector preserves the direct target but usually reports its delayed copy as a second object. The shipped firmware and original test gates are unchanged. The new observations are outside the original verification index.

## Whole pipeline in QEMU

The same v3 ELF ran 25 additional banks of 40 frames. All 1,000 frames completed with no scheduled misses, noncompletions or telemetry loss. These checks measure execution integrity. Object accuracy is reported separately.

| Scene | Peak hits | Matched track reports after startup | Frames with extra tracks | Coasting reports |
| --- | ---: | ---: | ---: | ---: |
| One direct return | 200/200 | 195/195 | 0/195 | 0 |
| 10% echo amplitude | 200/200 | 195/195 | 183/195 | 13 |
| 30% echo amplitude | 200/200 | 195/195 | 195/195 | 0 |
| 60% echo amplitude | 200/200 | 195/195 | 195/195 | 0 |
| Four simultaneous targets | 800/800 | 760/780 | 0/195 | 65 |

Five seeds per condition control initial phase and noise. Each bank starts with a fresh tracker. Counts include coasting estimates. No ID changes were observed under the existing matching rule. The four paths cross at one range with separable Dopplers of −6, −2, +2 and +6 bins. This does not test unresolved equal-velocity targets.

The echo is six range bins farther than the direct target with identical radial velocity and a 1.1 radian phase offset. Its amplitude is relative to the direct complex signal. Scoring counts only the direct path as truth. A genuine second reflector could produce the same sampled signal. A blanket rejection rule would lose legitimate targets. A useful next experiment would compare time-varying echoes with true second reflectors using independent angle, geometry or motion information.

## Isolated C tracker

The sanitizer-enabled production tracker completed 100,000 consecutive 50 ms stationary updates, including 32-bit timestamp rollover, with one stable ID after startup. This is a host test. The longest continuous RTOS run remains 10,000 releases.

A separate deterministic experiment uses 1,000 paths with initial range 28–34 m, speed ±2 m/s, constant acceleration ±6 m/s² and random 40–60 ms sampling. Each path supplies one ideal quantized cell per update. A 500 ms timestamp gap expires the prior tracks. The first update of each path is excluded. Exactly one report within one bin on both axes counts as a match. Multiple reports count against the rate and are excluded from the RMS errors.

| Model | Matches | Missing | Multiple | Range RMSE | Speed RMSE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Legacy | 23,793/39,000 | 0 | 182 | 0.241 m | 1.088 m/s |
| Automatic | 39,000/39,000 | 0 | 0 | 0.137 m | 0.190 m/s |

This tests the estimator independently of detection. The results do not predict performance in recorded traffic.

## Reproduce

Use the project environment described in the root README, with Python, NumPy, Clang sanitizers and QEMU. The script checks the v3 ELF digest before running QEMU and writes new emulator files in a temporary directory. From the extracted project root run the following commands.

```sh
shasum -a 256 -c SHA256SUMS
make verify
python3 -B validation/challenge.py > rerun.json
diff -u validation/results.json rerun.json
```

These commands require the full local evidence archive and the original ELF. The source checkout includes the script and recorded counters. Cross-platform floating point differences are possible. Review the per-seed counters and numerical errors if results differ.
