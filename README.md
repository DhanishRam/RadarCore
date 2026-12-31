# RadarCore v3

**FMCW radar processing and multi-target tracking on a virtual Arm Cortex-M4**

Embedded C · FreeRTOS · CMSIS-DSP · Q15 fixed point · QEMU · Python

A burst of interference created a second object in a scene with only one moving target. RadarCore reproduces that failure, repairs the affected samples and checks whether the real target survives. With 17 of 32 chirps corrupted, v3 reduced extra-track frames from **117 of 117 to zero** on the original regression inputs.

[Demo](#demo) · [Architecture](#architecture) · [Validation](#validation) · [Quick start](#quick-start) · [Failure analysis](docs/fmea.md)

## Demo

![Recorded Cortex-M4 output showing paired radar maps, two tracked targets and fault recovery](docs/media/RadarCore_Demo.gif)

Both pipelines receive identical Q15 samples. The white diamonds mark simulated targets. Watch the extra track appear during frames 7–30, then inspect the two-target scene and watchdog recovery.

**[Download the interactive replay](docs/media/RadarCore_Replay.html?raw=true)** and open it locally in a browser. Pause on a frame to compare power maps, track IDs, input hashes and raw UART output. The recording runs offline. [Two-minute walkthrough](docs/demo.md)

## Architecture

Python generates or adapts input samples. The emulated processor runs acquisition, signal processing, tracking and recovery. Only the host scorer sees target labels.

```mermaid
flowchart TD
  H["Python · I/Q frames"] --> A["Acquisition task · two static slots"]
  A --> I["IRQ0 · task notification"]
  I --> D["DSP task · interference repair and gain"]
  D --> F["Q15 FFT · 128 range × 32 Doppler"]
  F --> C["CA or OS CFAR · up to 16 peaks"]
  C --> K["Kalman tracking · four slots"]
  K --> P{"Generation still current?"}
  W["Supervisor · 150 ms watchdog"] -->|Invalidate stalled work| P
  P -->|Yes| L["Logger · bounded UART queue"]
  P -->|No| X["Discard stale result"]
  L --> S["Python · scoring and replay"]
  T["Reference labels"] --> S
```

| Design decision | Why it matters |
| --- | --- |
| [Static buffers and task ownership](docs/architecture.md) | A full acquisition queue drops the newest frame. The producer never overwrites a frame being processed. |
| [Phase-aware repair](docs/algorithms.md) | Clean chirps provide a phase estimate for filling gaps. Low-support frames carry a diagnostic flag. |
| [Acceleration-aware tracking](docs/motion.md) | The estimator uses sample timestamps and expires stale state after long gaps. |
| [Separate deadline counters](docs/protocol.md) | A 120 ms transfer stall misses two scheduled deadlines even though only one frame exceeds 50 ms after actual release. |

## Validation

The recorded release passed **71 host tests** and **443 QEMU campaigns**, including deliberately broken builds and fault injections. The supplemental suite adds 25 emulator runs and a separate host tracker endurance check.

| Experiment | Observed result | Scope |
| --- | --- | --- |
| Real-time scheduling | 20,000 completions, zero scheduled misses, 2.298 ms maximum response | Two 10,000-frame runs, 50 ms budget, QEMU virtual time |
| Memory and computation | 63,576 bytes RAM including stacks, 44.9% fewer guest instructions dispatched | Same firmware image, 40 paired frames, legacy versus automatic |
| Acceleration at +4 m/s² | Velocity RMSE fell from 1.344 to 0.116 m/s | All 117 post-startup estimates |
| Noise and target detection | Zero confirmed tracks in 10,000 noise frames, 500/500 on-grid peaks detected | Synthetic Gaussian inputs, +10 dB targets |
| Four-target crossing | 800/800 peak hits, 760/780 post-startup track matches | Same range at crossing, distinct velocities |
| Fixed-point arithmetic | 768/768 dominant cells agreed with a direct DFT | Recorded Infineon ADC data, three receivers |
| Independent labelled recording | 46.2% precision, 37.4% recall | Calibrated top-ranked host C detection, 43 matches across 115 boxes |
| Software quality | 95.42% branch coverage across four selected sources | ASan, UBSan, Clang analyzer, clang-tidy, Cppcheck and Arm GCC analysis |

![Velocity estimates against ground truth and unmatched track counts as burst duration increases](docs/limits.svg)

### Where it fails

- **Persistent echoes.** A delayed copy at 10% amplitude created an extra track in 183 of 195 eligible frames. Rejecting all such returns could also discard real reflectors.
- **Long interference bursts.** Extra tracks returned in 27 of 117 frames at 26 corrupted chirps and all 117 at full occupancy.
- **Transfer to recorded scenes.** The labelled maps lack original timestamps and persistent IDs. They establish per-frame detector performance only. Hardware deadlines, RF performance and EMC remain unmeasured.

[Measurement ledger](docs/results.md) · [Challenge methodology](validation/README.md) · [Per-seed results](validation/results.json) · [Coverage report](validation/quality.json) · [Recording provenance](docs/recordings.md)

## Quick start

With Python 3.13, NumPy, Make and Clang installed, run the host tests from the repository root.

```sh
python3 -m venv .venv
export PYTHON="$PWD/.venv/bin/python"
"$PYTHON" -m pip install numpy
make test
```

For the emulator, follow the [toolchain setup](docs/setup.md) first. Then run the following checks.

```sh
make doctor smoke
make dsp-test detect-test stress
make demo
```

Open `dist/RadarCore_Replay.html` for a fresh recording. See the [Linux workflow](.github/workflows/test.yml) for the automated test environment and [third-party notices](THIRD_PARTY.md) for data and dependency terms.
