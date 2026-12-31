# Two minutes with RadarCore

Open `dist/RadarCore_Replay.html` in a browser. The file plays locally without a server. The firmware ran under FreeRTOS on a Cortex-M4 in QEMU. The input is synthetic and all timestamps are virtual.

| Time | Show | Explain |
| --- | --- | --- |
| 0–20 s | Open **Interference A/B**. The replay starts on the first frame with the most false baseline tracks. | Both modes process identical I/Q bytes. White diamonds show truth, gold dots mark measured peaks and brackets identify confirmed tracks. A coral bracket marks a track with no matching target. |
| 20–40 s | Select **Reset**, then **Play**. Watch the two rows of false track counts as the interference starts and stops. Click a column to pause on that frame. | Frames 1–6 are clean, 7–30 contain interference on 17 of 32 chirps, and 31–40 show recovery. The power scale stays fixed across both recordings. The detector name and treated sample count show what the firmware did on each frame. |
| 40–60 s | Select **Most false tracks**. Point at a cell in either map, or focus it and use the arrow keys. Toggle **Tracks** to uncover the peak. | The cursor probes the same range and Doppler bin on both maps. Compare the full-run false track reports with the target detections. A reduction in false reports can come at the cost of missing a real target. |
| 60–75 s | Inspect **Raw UART records** and the input SHA-256. | The two records come from separate runs of the same firmware image. The input digests match frame by frame. Static RAM is the linked footprint for both modes. The v1 figure is a separate build reference. |
| 75–95 s | Select **Two targets** and play. Pause on the last frame. | The stationary reflector stays near 12 m. The approaching target moves from 35 m to 27.2 m. Negative radial velocity means approaching. The history shows when the tracker first confirms both targets. |
| 95–120 s | Select **Truncated input**, **Overload** and **Stalled worker**. | A short input is rejected. The drop at 100 ms protects occupied buffers. A watchdog trips at 150 ms. The old completion at 200 ms cannot publish. Two fresh completions restore valid output. |

## Reading the comparison

- A target detection requires a retained peak within one range bin and one Doppler bin of the target. Count at most one detection per frame, even when two peaks qualify.
- Track matching uses the same bounds and pairs each target with at most one track. A coasting track can match between measurements. A false track lasting three frames contributes three reports.
- The power reference is the maximum cell across all 80 maps. The display floor is −60 dB. Changing the frame or hiding markers leaves the reference fixed.
- The latency shown with a map comes from that diagnostic run. For the separate timing campaign, use the results in [Measurements](results.md). Device cycles, RF performance and hardware deadlines remain unmeasured.

## Show the limit too

Open the [duration sweep](results.md#interference) after the replay. Contrast a 24-chirp burst with a continuous tone. At full duty the signal resembles the stationary reflector control. Removing every stationary peak would remove a valid target as well. Then show how the two deadline counters differ on the 120 ms transfer.

## Reproduce or present offline

Run `make demo` from the project root to replace the local recording with a fresh QEMU capture. The terminal reports live progress until the emulator exits. Reopen the HTML file to inspect the new recording.

On macOS, `make clip` checks playback with JavaScriptCore and builds `dist/RadarCore_Demo.gif` from the recorded frames. It needs no screen capture. The clip shows the interference pair first, followed by the two-target scene and selected fault events. Older recordings without a comparison open on **Two targets** and still export a clip.

For the underlying records, inspect `evidence/demo.json` and `evidence/runs/stall/uart.log` in the evidence archive. See the [wire format](protocol.md) to decode the UART fields.
