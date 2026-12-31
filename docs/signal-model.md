# Signal model and reference checks

RadarCore starts with a simulated complex receiver output. Each frame holds
32 chirps of 128 samples. Range increases with positive beat frequency.
A positive slow-time phase slope indicates a receding target. An approaching
target therefore has negative radial velocity.

## From physical units to bins

The profile in `config/profile.json` fixes the propagation speed at
299,792,458 m/s, the carrier at 24 GHz and the sampled sweep at 150 MHz
over 128 µs. The chirp starts are 200 µs apart. At 1 MS/s the 128 samples
span the entire sweep. The frame interval is 50 ms.

For fast-time index $n=0,\ldots,127$ and slow-time index $m=0,\ldots,31$,
a target contributes

$$
x[m,n] = A \exp\left(j\left[2\pi\left(\frac{2 S R}{c}\frac{n}{F_s}
       + \frac{2 v}{\lambda}m\,T_r\right)+\phi\right]\right).
$$

Here $S=B/T=1.171875\times10^{12}$ Hz/s is the slope, $T_r$ is the
chirp interval and $\lambda=c/f_c=0.01249135$ m. Round-trip propagation
accounts for both factors of two. A caller supplies each target's range
and deterministic start phase for the frame. In a constant-velocity scene
$R(t)=R(0)+vt$ with $t$ measured at the frame start. For example, a target
at 35 m approaching at 4 m/s reaches 27.2 m on frame 40 at 1.95 s.

| Quantity | Expression | Value |
| --- | --- | --- |
| Range increment | $c/(2B)$ | 0.99930819 m |
| Velocity increment | $\lambda/(2\cdot32\cdot T_r)$ | 0.97588691 m/s |
| Velocity interval | $[-16,16)$ times the velocity increment | [−15.61419, +15.61419) m/s |
| Range bins retained | Lowest 64 nonnegative beat frequencies | 0 through 63 |

Windowing spreads energy across neighbouring bins. The two-object separation
sweep measures the ability to distinguish simultaneous returns. Grid spacing
alone cannot predict that result. This first-order single-channel model
omits angle, antenna response, multipath, within-frame range migration
and fast-time Doppler coupling. This profile applies to the synthetic trials only. The captured ADC experiment uses its own [input profile](recordings.md).

## From tones to receiver bytes

`tools/fixtures.py` sums the target contributions in complex double precision.
For a burst of length $k$, a complex tone of amplitude 0.4 at range bin 24
is added to chirps 0 through $k-1$, with zero start phase on each chirp.
A NumPy PCG64 stream draws all I values followed by all Q values. Each
Gaussian component has standard deviation $\sigma/\sqrt{2}$ for total
complex RMS $\sigma$. Input SNR is $10\log_{10}(A^2/\sigma^2)$ dB per
target before applying windows or rounding. At +10 dB with $A=0.25$,
$\sigma=0.07905694$.

Each component is scaled by 32768, rounded to nearest with ties to even,
then clamped to [−32768, 32767]. A clipping count is the number of scalar
components changed by the clamp. The byte order is little-endian signed
16-bit I followed by signed 16-bit Q. Samples vary fastest, then chirps,
then frames. One frame is 16,384 bytes. A 16,380-byte frame is one pair
short and must be rejected before processing.

`make vectors` writes three clean frames to `build/vectors/`. The host-only
manifest includes the profile, generator version, event time, byte count,
SHA-256, seeds, fault labels, clipping counts and a hash of `truth.json`.
The firmware receives samples and transport metadata only. The clean
cases use exact multiples of the spacings. Their physical values differ
slightly from the rounded tracking scene.

| File | Expected range and signed Doppler bins | Range (m) | Velocity (m/s) |
| --- | --- | ---: | ---: |
| stationary.iq16 | (12, 0) | 11.991698 | 0 |
| approaching.iq16 | (35, −4) | 34.975787 | −3.903548 |
| receding.iq16 | (35, +4) | 34.975787 | +3.903548 |

## Two independent transforms

NumPy decodes a 32 × 128 array and transforms each row. MATLAB reads the
same pairs with `fread`, reshapes to 128 × 32, then transforms each column.
A periodic Hann window $0.5-0.5\cos(2\pi n/N)$ precedes each forward FFT.
Divide the range transform by 128, retain bins 0 through 63, then divide
the Doppler transform by 32. Only the Doppler axis is shifted. Both
outputs have 64 range rows and 32 velocity columns. Zero velocity occupies
column 16 in zero-based indexing and column 17 in MATLAB.

Each periodic Hann multiplies the coherent amplitude by 1/2 for a centred
tone. An amplitude-0.5 input therefore gives an ideal normalized peak
amplitude of 0.125 and linear power of 0.015625 before quantization error.
Use squared magnitude for power, and compute dB ratios on nonzero powers
only. Comparing the full complex map catches a phase error even when
the linear power is unchanged.

## How to reproduce the check

Run `make reference` at the project root. This stages the frozen bank under
`evidence/reference/vectors/`, checks all NumPy peaks, then imports a
matching MATLAB receipt or invokes MATLAB in batch with a 90 s limit.
The base MATLAB script uses the standard JVM for SHA-256. It needs no
radar or signal processing toolbox.

If restricted batch execution fails, leave the staged files in place.
With the RadarCore root as MATLAB's current folder, run the following
command, or substitute its absolute path for `pwd`.

```matlab
run(fullfile(pwd,'reference','run_radarcore.m'))
```

The entry script uses function-local variables. MATLAB's `run` restores
the original folder. Run `make reference` again to validate the receipt.
A missing or invalid MATLAB result cannot pass this gate.

The evidence directory contains `batch.log` when batch was attempted,
`summary.json`, `short.iq16`, and the per-language `numpy/` and `matlab/`
map folders. Each `.c128` file stores 2,048 complex values as interleaved
little-endian double real and imaginary parts in column-major order,
32,768 bytes total. The MATLAB script writes `matlab.json` only after
checking source inputs, the short frame, all peaks and the full maps.
Python recomputes the NumPy arrays, checks the receipt's release and
version, hashes the scripts, inputs and outputs, and requires a maximum
absolute complex difference of at most $10^{-9}$ on every frame.

For a read-only audit use `python -B tools/reference.py --check`. For
a host-only CI check run `make vectors` followed by
`python -B tools/reference.py --numpy-only`. The latter leaves the MATLAB
gate unverified.
