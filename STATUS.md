# RadarCore v3 software validation

Recorded software results from the v3 release. Reproduction instructions are in [setup](docs/setup.md).

| Check | Recorded result |
| --- | --- |
| Firmware | SHA-256 `e6276977703cff75e0bbf681355120a2c5eb610bab13559934eb5d5fd084cefd` |
| QEMU | 443 run directories, including deliberate fault and timeout controls |
| Host | 71 native-enabled tests, including both macOS exports. See [the transcript](docs/native-tests.md). |
| Resources | 63,576 bytes of release RAM and 44.90% lower guest dispatch count on the paired 40-frame trial |
| Timing | 10,000 nominal completions with 0 scheduled misses. Independent quiet run has 10,000 completions. |
| Portable testing | 95.42% branch coverage over four selected sources. Sanitizers, Clang analyzer, clang-tidy, Cppcheck and Arm GCC analyzer checked locally. |
| Data | 768 captured ADC maps, 193 labelled maps from two sessions and 256 backgrounds with paired injections |
| Limits | Hosted CI, separate GNU distribution, RF, hardware and EMC unverified. MATLAB results revalidated against an existing desktop receipt. |

See [the detailed evidence](docs/results.md) and [additional challenges](validation/README.md).
