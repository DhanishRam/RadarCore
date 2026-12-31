# RadarCore v3 measurement ledger

The release verifier checks 443 QEMU run directories, including variants and negative controls. Each run carries a command, ELF digest and UART record. The session manifest is `evidence/index.json`. Run `make verify` before regenerating any file. The earlier comparison is the independent v2 audit of ad45b47. Mode 0 is a separate legacy algorithm compiled into v3.

![Motion error and the failure boundary](limits.svg)

## Interference

The original 116 audit trials cover 6,888 releases. The regression suite also exercises 54 fresh banks and two 20-frame assertions-on/off banks. A frame may contain a matched object and an unmatched track simultaneously. The scorer maximizes one-to-one matches within one bin on both axes. The independent enumerator rechecks aggregate counts. For a single target there are 120 peak opportunities and 117 post-startup tracking opportunities across three banks.

| Original audit | Earlier result | v3 result |
| --- | --- | --- |
| 16 affected chirps | 0 extra-track frames | 0 |
| 17 affected chirps | 117 extra-track frames | 0 |
| Crossing at ±3 Doppler bins | 20 unmatched reports in 12 frames | 0 in 0 |
| Noise RMS 0.0005 | 6/500 frames with tracks | 0/500 |
| Noise RMS 0.00025 | 23/500 frames with tracks | 0/500 |

A stationary target at the interference frequency and a separate moving target yield 240/240 true peaks and 234/234 post-startup matches. This guards against rejecting a convenient bin. The original three 40-frame tone, chirp and impulse trials produce 75 unmatched reports in legacy mode and 0 in auto. The weaker-neighbour case recovers 73/80 peaks.

| Affected chirps | True peaks / 120 | Matched tracks / 117 | Extra-track frames | Degraded / 120 |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 120 | 117 | 0 | 0 |
| 16 | 120 | 117 | 0 | 0 |
| 17 | 120 | 117 | 0 | 0 |
| 20 | 120 | 117 | 0 | 0 |
| 24 | 120 | 117 | 0 | 0 |
| 26 | 120 | 117 | 27 | 120 |
| 29 | 120 | 117 | 117 | 120 |
| 32 | 120 | 117 | 117 | 0 |

The three paired conditions place the burst at the start, middle or end, with amplitudes 0.40, 0.34 and 0.46, and change range offset and target speed together. These are exploratory stress cases. They do not isolate each factor or establish a universal duty limit. Full occupancy can defeat the support flag because the energy is uniform. The observed 26-chirp failure should remain visible in a demonstration.

## Motion

Three banks per row, retaining estimates outside the gate. Errors are RMS in m/s. Model parameters and long-gap handling are in [motion.md](motion.md).

| Acceleration or reversal | In gate | Missing | Multiple | Peak error | Filtered error |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 117/117 | 0 | 0 | 0.282 | 0.272 |
| -1 | 117/117 | 0 | 0 | 0.282 | 0.270 |
| 2 | 117/117 | 0 | 0 | 0.282 | 0.177 |
| -2 | 117/117 | 0 | 0 | 0.282 | 0.177 |
| 4 | 117/117 | 0 | 0 | 0.281 | 0.116 |
| -4 | 117/117 | 0 | 0 | 0.281 | 0.116 |
| 6 | 117/117 | 0 | 0 | 0.282 | 0.117 |
| -6 | 117/117 | 0 | 0 | 0.282 | 0.116 |
| reverse | 117/117 | 0 | 0 | 0.277 | 0.182 |
| mirror | 117/117 | 0 | 0 | 0.277 | 0.182 |

After six blank frames the three recovery delays were [1, 1, 1] updates. At ±1.5 bins the crossing produced 228/234 matches. The 1,000-frame continuous test retained 1998/1,998 in-gate reports and 0 ID changes. That trial repeats 100 input frames while clocks and tracking state keep advancing.

## Noise and numerical checks

The original 200 positive scenes gave 200/200 detections. Across 256 noise frames 859 of 458,752 eligible raw cells crossed threshold. The rate was 0.001872 with a whole-frame bootstrap interval of 0.001711–0.002029. Raw CFAR exceedances differ from confirmed tracks.

On the separate +10 dB on-grid test, 500/500 matched peaks give a 95% Wilson interval of 99.24–100%. Across 10,000 fresh Gaussian frames, 0 contained an unmatched track. The event “at least one such frame per 100-frame bank” occurred in 0/100 independent banks. Its 95% Wilson upper bound is 3.70%. This is a bank probability. Successive tracker outputs are correlated.

The eight paired RMS levels were 0.08, 0.02, 0.008, 0.004, 0.002, 0.001, 0.0005 and 0.00025. The respective counts of noise frames with tracks were [0, 0, 0, 0, 0, 0, 0, 0] out of 500 each. At the two lowest RMS levels the +10 dB injected targets retained 240/240 peaks. Smaller amplitudes remain unqualified.

The worst clean Arm peak error was 0.00849 dB. The reversed-Doppler control was caught. The MATLAB R2026b desktop reference was revalidated against identical hashes. The largest complex map difference versus NumPy was 2.85e-17. MATLAB batch had previously failed to start in this environment. This run reused the matching receipt.

## Labelled detection

The independent session contains 93 maps and 115 object boxes. Metrics below apply only to the host C detector. Location matching uses expanded boxes in native coordinates. The ratio selection criterion and assumptions are detailed in [recordings.md](recordings.md).

| Variant | Output selection | Matched | Unmatched | Missed | Precision | Recall |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Legacy | top1 | 24 | 69 | 91 | 25.8% | 20.9% |
| Legacy | top2 | 36 | 150 | 79 | 19.4% | 31.3% |
| Legacy | all | 85 | 761 | 30 | 10.0% | 73.9% |
| Legacy | calibration cut 1/2 | 37 | 106 | 78 | 25.9% | 32.2% |
| Auto | top1 | 24 | 69 | 91 | 25.8% | 20.9% |
| Auto | top2 | 36 | 150 | 79 | 19.4% | 31.3% |
| Auto | all | 85 | 767 | 30 | 10.0% | 73.9% |
| Auto | calibration cut 1/2 | 37 | 106 | 78 | 25.9% | 32.2% |
| Auto + background normalization | top1 | 43 | 50 | 72 | 46.2% | 37.4% |
| Auto + background normalization | top2 | 61 | 125 | 54 | 32.8% | 53.0% |
| Auto + background normalization | all | 89 | 1399 | 26 | 6.0% | 77.4% |
| Auto + background normalization | calibration cut 1/1 | 43 | 50 | 72 | 46.2% | 37.4% |

The test session has no verified source timestamps or object IDs. These data cannot support a per-minute false-track rate or identity claims. The low precision exposes an important gap in background rejection.

The separate Infineon receiver check gives 768/768 matching dominant cells with a maximum absolute peak difference of 0.23421 dB. Every maximum is at (2, 0), outside the searched range. The next table is a separate QEMU experiment on those recorded backgrounds with synthetic injections.

| Injection amplitude | Processing | Peak matches | Track matches | Unmatched reports | ID changes |
| --- | --- | ---: | ---: | ---: | ---: |
| 0 | Mode 3 | 0 | 0 | 249 | 0 |
| 0 | Automatic | 0 | 0 | 91 | 0 |
| 0.004 | Mode 3 | 256 | 251 | 193 | 0 |
| 0.004 | Automatic | 256 | 252 | 0 | 0 |
| 0.04 | Mode 3 | 256 | 252 | 0 | 0 |
| 0.04 | Automatic | 256 | 252 | 0 | 0 |

Each row covers 256 frames in four independent tracker starts. There are 252 post-startup opportunities for injected tracks. Unmatched reports have no ground-truth classification in the real component.

## Deadline and resource budget

Virtual timing uses the same single-threaded QEMU instruction-count mode throughout. A 50,000 µs budget is applied to both tick references. The nominal run contains 10,000 releases using ten repeated inputs. The separate quiet run contains another 10,000. Map dumps are disabled for timing.

| Trial | Completed | Noncompleted | Late from actual | Late from planned | Longest scheduled µs | Telemetry losses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| nominal | 10000 | 0 | 0 | 0 | 2298 | 0 |
| quiet | 10000 | 0 | 0 | 0 | 2298 | 0 |
| transfer_120 | 2 | 0 | 1 | 2 | 122365 | 0 |
| transfer_120_wrap | 2 | 0 | 1 | 2 | 122365 | 0 |
| transfer_120_long | 9 | 1 | 1 | 2 | 122365 | 1 |
| transfer_120_pressure | 9 | 1 | 1 | 2 | 122365 | 7 |
| overload | 9 | 1 | 2 | 2 | 120000 | 0 |
| stall | 5 | 5 | 0 | 0 | 2287 | 0 |
| warm_stall | 5 | 5 | 0 | 0 | 2285 | 0 |

Nominal actual-release latency was 2284.0 µs at p50, 2293.0 at p95 and 2298.0 at p99. The minimum unused DSP stack was 1436 bytes. The [memory map](architecture.md) accounts for 63,576 release bytes and 71,768 bytes with diagnostics. Assertions-on and assertions-off variants produced identical maps, peaks, mitigation counts and tracks on a 20-frame challenge.

The same ELF executed 166,873,791 guest instruction dispatches in legacy mode and 91,945,979 in automatic mode on a paired 40-frame bank, a 44.90% reduction. These are guest dispatches and modeled intervals. A board deadline or WCET cannot be derived from them.

## Reproduction

The native-enabled run exercised 71 host tests. The portable default skips the two macOS exports. Portable C checks include ASan and UBSan. Weighted branch coverage was 95.42% across the four selected sources. This omits RTOS, vendor FFT routines and most board glue.

| Source | Branch outcomes covered | Percentage |
| --- | ---: | ---: |
| firmware/dsp/cfar.c | 157/162 | 96.91% |
| firmware/dsp/mitigation.h | 150/156 | 96.15% |
| firmware/rt/guard.h | 42/42 | 100.00% |
| firmware/tracking/kalman.c | 151/164 | 92.07% |

The portable analysis uses Clang static analysis, clang-tidy and Cppcheck. The cross GCC analyzer processes all nine project firmware translation units and must reject a deliberate null dereference. The firmware integrity checks compare captured UART data to derived results, verify source digests, regenerate regression inputs and reject missing evidence. A fresh extraction is checked independently at packaging time. See `evidence/portability.json` for the actual compiler matrix. The hosted workflow was not triggered. No board, EMC or RF claim follows from the emulator.
