"""Deterministic, host-only FMCW scene generator and floating-point oracle."""

import hashlib
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "build" / "vectors"
PROFILE = json.loads((ROOT / "config" / "profile.json").read_text())
C = PROFILE["c_mps"]
WAVELENGTH = C / PROFILE["carrier_hz"]
SLOPE = PROFILE["bandwidth_hz"] / (PROFILE["sweep_us"] * 1e-6)
N = PROFILE["samples_per_chirp"]
M = PROFILE["chirps_per_frame"]
PRI = PROFILE["chirp_interval_us"] / 1e6
DR = C / (2 * PROFILE["bandwidth_hz"])
DV = WAVELENGTH / (2 * M * PRI)
BYTES = 4 * N * M
CLEAN = (("stationary", 12, 0), ("approaching", 35, -4), ("receding", 35, 4))
FAST_TIME = np.arange(N) / PROFILE["sample_rate_hz"]
SLOW_TIME = np.arange(M)[:, None] * PRI
WINDOW_R = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)
WINDOW_D = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(M) / M)


def encode(samples):
    """Return little-endian I,Q bytes and the number of saturated scalar values."""
    z = np.asarray(samples, dtype=np.complex128)
    if not np.isfinite(z).all():
        raise ValueError("nonfinite sample")
    scaled = np.rint(np.stack((z.real, z.imag), axis=-1) * 32768)
    clips = np.count_nonzero((scaled < -32768) | (scaled > 32767))
    return scaled.clip(-32768, 32767).astype("<i2").tobytes(), int(clips)


def decode(raw):
    iq = np.frombuffer(raw, dtype="<i2").reshape(-1, 2)
    return (iq[:, 0] + 1j * iq[:, 1]) / 32768


def generate(targets, seed=0, rms=0., burst=0):
    """One frame. Targets are (range_m, speed_mps, amplitude, phase_rad)."""
    if not np.isfinite(rms) or rms < 0 or not isinstance(burst, (int, np.integer)) or not 0 <= burst <= M:
        raise ValueError("invalid noise RMS or burst length")
    z = np.zeros((M, N), dtype=np.complex128)
    for distance, velocity, amplitude, phase in targets:
        if not np.isfinite((distance, velocity, amplitude, phase)).all() or amplitude < 0:
            raise ValueError("invalid target")
        beat = (2 * SLOPE * distance / C) * FAST_TIME
        doppler = (2 * velocity / WAVELENGTH) * SLOW_TIME
        z += amplitude * np.exp(1j * (2 * np.pi * (beat + doppler) + phase))
    if burst:
        z[:burst] += 0.4 * np.exp(2j * np.pi * 24 * np.arange(N) / N)
    if rms:
        rng = np.random.Generator(np.random.PCG64(seed))
        i, q = rng.standard_normal((2, M, N))
        z += (rms / np.sqrt(2)) * (i + 1j * q)
    return encode(z)


def map_numpy(raw: bytes):
    """Normalized complex map [range, centred Doppler]. Shift only slow time."""
    if len(raw) != BYTES:
        raise ValueError(f"expected {BYTES} bytes, got {len(raw)}")
    x = decode(raw).reshape(M, N)
    r = np.fft.fft(x * WINDOW_R, axis=1)[:, :PROFILE["range_bins"]] / N
    rd = np.fft.fft(r.T * WINDOW_D, axis=1) / M
    return np.fft.fftshift(rd, axes=1)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _json(obj):
    return (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode()


def _clean_bank():
    truth, frames, files = [], [], {}
    for index, (name, r, d) in enumerate(CLEAN):
        target = (r * DR, d * DV, 0.5, 0.0)
        raw, clipped = generate([target], seed=index)
        filename = name + ".iq16"
        files[filename] = raw
        frames.append(dict(frame_id=index, timestamp_us=index * PROFILE["frame_interval_us"],
                           scenario=name, file=filename, byte_count=len(raw), sha256=sha(raw),
                           seed=index, rms=0., clipped_components=clipped, intended_fault="none"))
        truth.append(dict(frame_id=index, range_bin=r, doppler_bin=d, range_m=target[0],
                          speed_mps=target[1], amplitude=target[2], phase_rad=target[3]))
    files["truth.json"] = _json(truth)
    files["manifest.json"] = _json(dict(schema=1, generator="radarcore-iq-v1", rng="PCG64",
                                        profile=PROFILE, truth_file="truth.json",
                                        truth_sha256=sha(files["truth.json"]), frames=frames))
    return files


def freeze(folder=VECTORS):
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in _clean_bank().items():
        (folder / name).write_bytes(data)


def verify_vectors(folder=VECTORS):
    # A checksum copied out of a stale manifest is insufficient. Recreate the
    # entire bank, including IDs, timestamps and the separately held truth.
    expected = _clean_bank()
    for name, data in expected.items():
        if (folder / name).read_bytes() != data:
            raise ValueError(f"changed or invalid frozen input {name}")
    return json.loads(expected["manifest.json"])


if __name__ == "__main__":
    freeze()
    for item in verify_vectors()["frames"]:
        print(item["file"], item["byte_count"], item["sha256"])
