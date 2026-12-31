# Twelve questions to defend the design

### 1. How does a mixed signal encode distance?

The round-trip delay is twice the distance divided by light speed. Multiplying delay by chirp slope gives the ideal beat frequency. With a 150 MHz sweep sampled over the full chirp, adjacent bins are 0.9993 m apart. Within-frame migration and fast-time Doppler coupling are excluded.

### 2. Why is the approaching reflector negative?

The model adds phase proportional to signed velocity at successive chirp starts. A decreasing phase falls on the negative side of the shifted Doppler FFT. The sign-mutant ELF changes the detected bin from −4 to +4. A magnitude-only range plot would miss that bug.

### 3. Why apply two Hann windows?

They reduce leakage when the tone falls between cells but broaden its main lobe. The per-axis coherent gain is one half. Measured equal-amplitude separation was poor at one bin. At three bins, 50 of 50 seeds per axis produced two matches.

### 4. What protects fixed-point arithmetic?

The CMSIS forward Q15 transforms downscale internally. The impulse traces check total scaling of 1/128 and 1/32. Products are formed from int32 values, then converted to uint32 before addition so even two squared −32768 values fit. Training energy uses uint64. At −60 dBFS the measured peak error rose to 2.81 dB. The host counts samples actually clipped and the target separately counts input rails.

### 5. What does a nominal false alarm probability of 0.001 mean?

The theoretical factor assumes independent exponential cell powers. The two Hann windows correlate neighbours. I observed 859 raw exceedances in 458,752 eligible noise cells. I bootstrap entire frames to keep within-frame dependence. Grouping and track confirmation are subsequent filters and cannot be used to improve that denominator.

### 6. What if two peaks want one track?

The tracker predicts all active tracks to the sample timestamp. It chooses the smallest eligible squared Mahalanobis distance, up to 9.21, then resolves ties by track ID and cell. Each match consumes both members. Unmatched peaks can initiate tracks within 20 dB of the strongest measurement. This reduces nuisance initiations but can delay a weak object beside a strong one. Scoring independently uses minimum total squared error under a one-bin gate.

### 7. What happens during a measurement gap?

A confirmed track predicts through at most three unmatched updates and is removed on the fourth. Lower-confidence candidates have a five-update window to collect three hits. Two strong consecutive hits can confirm sooner. A rejected transport frame supplies no update. The next accepted frame uses the actual timestamp difference. A watchdog incident invalidates the entire generation.

### 8. Can a task notification lose a frame?

The notification wakes the task. The protected two-entry descriptor queue determines how many frames are ready. The IRQ never moves a full frame. A producer finding both slots occupied increments the drop counter. The overload trial checks the queued slot and the order of later completions.

### 9. Why can a stalled worker not overwrite a recovered estimate?

It updates a private tracker copy and checks its slot generation at the commit point. The supervisor invalidates the old generation in a critical section. A delayed worker acknowledges the cancellation before the pipeline can reuse slots. Recovery tests include an existing confirmed track and a stalled transfer.

### 10. How would you move this to a board?

Choose an ADC or radar front end with a documented I/Q interface. Replace the copy with DMA half/full callbacks, validate cache and ownership rules, use independent watchdog reset, and measure timing under bus and interrupt contention with GPIO or a cycle counter. Compare real recordings against the same reference before claiming a usable range, resolution or deadline.

### 11. Why do both the detector and tracker need changes?

Noise peaks occasionally land inside a wide association gate on consecutive releases. Confidence-aware initiation fixes that failure in the noise controls. With a stable interferer, two high-confidence returns can also be false. Treating disturbed I/Q before the FFT removes that cause. The CA-only and blanking comparisons separate the effects.

### 12. How much does the real recording prove?

The real ADC input covers three receiver channels independently and checks Q15 power maps against a direct DFT. The recording has no object truth, and its geometry differs from the synthetic profile. I can defend the numerical comparison in bins. Claims about measured detection or field robustness would need labelled data.

Separately, I ran the host C detector on two labelled radar recordings. On the test session, calibration improved the top-ranked match count from 24 to 43 of 115 annotations. The 50 unmatched proposals show why tracking and measured clutter remain open problems. These labels carry no persistent IDs or acquisition times.

## Three résumé bullets

- Built a FreeRTOS FMCW signal chain for a QEMU Cortex-M4, with Q15 range–Doppler processing, adaptive CA/OS-CFAR and four-track Kalman estimation in 63,576 bytes of RAM.
- Reduced emulated instruction dispatches by about 45% over 40 matched frames and validated the peak bins of 768 maps from recorded ADC samples against a direct DFT.
- Reproduced a false-track defect on 104 of 256 synthetic noise frames, eliminated it on the same bank, and exercised dropped interrupts, saturation, rollover and watchdog recovery.
