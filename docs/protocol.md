# RC1 sample bank and serial records

A run has one read-only sample bank, a header on UART, optional diagnostics and events, one summary and a terminal marker. A complete capture has exit status 0 and ends in `DONE RC1`. Read a capture with the copy of [transport.py](../tools/transport.py) from the same release. The binary bank remains version 1. RadarCore v3 adds four fields after `detector_mode` and five after `uart_timeouts`. The tag stays RC1, so the decoder checks record widths using the release-specific schema.

## Input

The simulated board maps up to 2 MiB at `0x00200000`. All header and descriptor words are little-endian uint32. The 32-byte header contains these eight words in order.

| Word | Meaning |
| --- | --- |
| 0 | Magic `0x52434431`. An absent bank selects the standalone interrupt and tone check. |
| 1 | Run ID derived by the host from the scenario name |
| 2 | Release count, from 1 through 10,000 |
| 3 | Total bytes, including header and descriptors |
| 4 | Flags from the table below |
| 5 | Delay in milliseconds, from 0 through 500 |
| 6 | Bank version 1 |
| 7 | Zero-based ordinal for an injected delay or omitted IRQ |

Each 20-byte descriptor holds the frame ID, timestamp in µs, byte offset from the header, length and FNV-1a checksum. A frame contains 4,096 complex pairs, each with signed little-endian int16 I and Q scaled by 1/32768. See the [signal model](signal-model.md). The offset must be four-byte aligned, beyond the descriptor table and no greater than the bank size minus 16,384. A bank can repeat sample bytes with separate descriptors. Each 10,000-release timing run cycles ten distinct frames, using 363,872 bytes including descriptors.

For both ID and timestamp, subtract the last admitted value using unsigned 32-bit arithmetic. The difference must be in [1, 2³¹ − 1]. The offset from the first admitted value must also stay below 2³¹. A wrap through zero is valid. This limits the span of a single bank. Only admission to the READY ring after checksum verification advances the two reference values. A rejected or dropped descriptor cannot advance either value.

| Mask or field | Meaning |
| --- | --- |
| 1 | Emit a power map for each completion |
| 2 | Emit complex range and Doppler traces. Requires the `RC_TRACE=1` build |
| 4 | Suppress event lines. The final summary and stage measurements remain enabled |
| 8 | Apply the delay to the specified release during transfer. Otherwise the worker holds a result until the delay from its release tick has elapsed, using the processing ordinal |
| Bits 4–6 | DSP mode. 0 selects the original detector, 1 automatic mitigation and detector selection, 2 forced ordered-statistic detection, 3 mitigation disabled and 4 sample blanking |
| 128 | Delay the logger task once by 250 ticks at startup |
| 256 | Omit the software IRQ for the selected release |
| 512 | Hold the worker for 110 ticks before its first dequeue |
| 1024 | Initialize both telemetry FIFO indices at 2³² − 3 |
| 2048 | Hold the first UART event readiness check busy through its entire poll budget |

Undefined flags, invalid modes, unsupported trace output or an invalid header size, version or count stop a bank run before acquisition. The flags from 128 upwards are fault controls for the software bench.

## Event lines

UART starts with `BOOT RC1 M4` and `BANK 1 run count flags`. Each `E` line contains the following space-separated unsigned decimal integers. The header applies to the entire stream.

| Fields in order | Meaning |
| --- | --- |
| seq, type, id, gen | Sequence of emitted events starting at 1, event kind, frame ID and pipeline generation |
| tick, end, slot, depth, busy | Release and event tick in ms, slot index (2 if absent), READY depth and occupied slot count |
| reason, valid, rails | Reason code, track publication gate and Q15 components on either rail |
| latency_us, filter_us | Time since the actual release tick and tracker processing interval |
| rejected, dropped, cancelled, watchdogs | Cumulative pipeline counters at the event |
| raw, grouped, count | CFAR exceedances, local peaks and retained peaks. Excess equals grouped minus count |
| copy_us, ready_us | Input copy including checksum, then time from READY to worker ownership |
| map_us, cfar_us | Range-Doppler map including input conditioning, then CFAR and peak selection |
| jitter_us | Time between the planned periodic release and entry to acquisition |
| mitigation, detector_mode | Number of complex samples flagged for repair and detector used (0 CA, 1 OS) |
| planned_tick, scheduled_us | Periodic release tick in ms and elapsed µs from that tick to commit |
| gain_shift, degraded | Input gain exponent from 0 through 12, then 1 for a frame with reduced confidence in interference conditioning, otherwise 0 |
| count pairs | Linear cell, power in squared Q15 counts. At most 16 peaks |
| Remaining groups of six | Confirmed track ID, range and velocity as binary32 bit patterns in m and m/s, consecutive misses, matched cell and confidence. At most four tracks |

For cells, use `32 × range_bin + signed_doppler_bin + 16`. Column 16 is stationary. A track with cell 65535 is predicting through a miss. Confidence is the last associated local power-to-noise ratio, capped at 255. A value of zero denotes unavailable confidence. Peak powers and the power map reflect input amplification by `2^gain_shift`. Divide powers by `2^(2 × gain_shift)` before comparing levels across exponents. The degraded flag describes the frame and is independent of the track publication gate.

The longest possible event has 32 fixed integers, 32 peak integers and 24 track integers. A conservative bound is 970 bytes including the E, spaces and line feed. The UART task streams each integer from an 11-byte decimal buffer. Summary totals use a 21-byte buffer for uint64 values. No whole line occupies the task stack.

Types 1–7 are released to READY, completed, rejected, dropped, watchdog, stale completion suppressed and recovered. Only a completion with `valid=1` can carry tracks. After initialization or a watchdog restart, the second fresh completion opens that gate. The watchdog and recovery describe the pipeline. Their tick is the event tick. Stage measurements, planned tick, scheduled latency and DSP metadata belong to completed records. Their fields are zero for other events.

| Reason | Action |
| --- | --- |
| 0 | No transport or scheduling error |
| 1, 2, 3, 4 | Reject for wrong length, sequence violation, invalid offset or checksum failure, respectively |
| 5, 6 | Drop newest while both slots are occupied or while cancellation is pending |
| 7 | Reject duplicate, backward or ambiguous timestamp |

## Summary and loss accounting

The final `S` line has these fields in order.

| Fields | Meaning |
| --- | --- |
| releases, completed, rejected, dropped, cancelled | Every release belongs to exactly one of the last four outcomes |
| watchdogs, late, stale | Trips, completed frames over 50,000 µs from their actual release tick and stale owner acknowledgements |
| max_depth, peak_busy, max_ms | Maximum READY depth, occupied slots and elapsed ticks to completion |
| latency_sum_us, max_us, max_filter_us | 64-bit sum of completion latencies, maximum latency and maximum tracker time |
| free_acquire, free_worker, free_supervisor, free_uart, free_idle | Minimum unused bytes on each task stack during this run |
| max_copy_us, max_ready_us, max_map_us, max_cfar_us, max_jitter_us | Per-field maxima over completions, including quiet runs |
| irq_missed, irq_recovered | READY slots lacking IRQ acknowledgement and those which later committed |
| telemetry_lost, telemetry_peak, events_sent, uart_timeouts | Complete events discarded, peak FIFO occupancy including any in-flight record, emitted lines and exhausted event readiness checks |
| scheduled_late, max_scheduled_us, scheduled_sum_us | Completed frames over 50,000 µs from their planned tick, maximum scheduled latency and 64-bit sum of scheduled latencies |
| noncompletions, events_attempted | Releases that never committed and event writes attempted before FIFO or UART loss |

The acquisition ledger is `releases = completed + noncompletions`, where `noncompletions = rejected + dropped + cancelled`. Both deadline counters cover completed frames only. The number of releases without an on-time commit is `scheduled_late + noncompletions`. A stale acknowledgement refers to a cancellation already counted.

The independent telemetry ledger is `events_attempted = events_sent + telemetry_lost`. The firmware checks both ledgers before the summary even when assertions are disabled. Deliberately quiet runs have zero attempts. Sequence numbers identify emitted lines. Check `telemetry_lost` even when the sequence appears continuous. A full four-record FIFO discards the new event. A timeout before the first byte discards that event and increments both loss and timeout counters. A timeout partway through a line exits with code 4 and no success marker. A damaged line cannot count as a complete capture.

## Timing and diagnostics

The board combines the FreeRTOS tick with the SysTick down-counter. The producer advances its periodic tick by 50 ms per descriptor even after a delay. Each admitted slot carries that tick and the actual tick at entry to acquisition. The worker samples the clock once at commit, before enqueueing the event. The measurement survives quiet mode, FIFO overflow and UART timeouts.

For a completed frame, `scheduled_us = latency_us + 1000 × ((tick − planned_tick) mod 2³²)`. Exactly 50,000 µs meets either deadline. Release jitter also contains the fraction of the actual tick before acquisition begins. Adding all of `jitter_us` to `latency_us` would count that fraction twice. Stage durations can include preemption and omit scheduling and commit overhead.

The two-frame `transfer_120` trial schedules releases at ticks 0 and 50. The first transfer takes at least 120 ms. The second acquisition begins at tick 120, already 70 ms after its planned tick. Both scheduled deadlines expire, while only the first frame exceeds 50 ms from its actual tick. The `wrap` build starts FreeRTOS at 2³² − 80 ticks and repeats this test across zero. Unsigned differences handle both tick and µs clock wrap. Each interval must be under one full µs counter period, about 71.6 minutes. All timings use QEMU virtual time under the recorded instruction-count settings. Hardware WCET requires a separate measurement.

`M`, `R` and `D` lines carry 8,192 bytes each in hex. M is a little-endian uint32 range-major power matrix. R holds 32 rows of 64 complex range bins. D holds 64 rows of 32 complex centred Doppler bins. Both complex traces interleave signed int16 I and Q. Match diagnostic lines with results by completion order. Diagnostic output can precede a queued event. Exclude all such runs from deadline measurements.

To audit a stall, open `evidence/runs/stall/uart.log`. Locate the type 5 trip, the type 6 suppression of frame 1 from generation 1 and the first two completions of generation 2. Only the second can publish tracks. For the other injections see [Failure modes and recovery](fmea.md).
