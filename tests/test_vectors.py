"""M2 contracts: frozen bytes, signal conventions and cross-language evidence."""

import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import fixtures, reference


class VectorTests(unittest.TestCase):
    def test_known_iq_bytes_and_nearest_even(self):
        # 0x1234 and -0x2345, then half-LSB ties at +2.5 and -3.5.
        pairs = np.array([complex(0x1234, -0x2345), 2.5 - 3.5j]) / 32768
        data, clips = fixtures.encode(pairs)
        self.assertEqual(data, bytes.fromhex("34 12 bb dc 02 00 fc ff"))
        self.assertEqual(clips, 0)
        np.testing.assert_array_equal(fixtures.decode(data), [complex(4660, -9029)/32768, (2-4j)/32768])

    def test_clipping_counts_components_before_saturation(self):
        data, clips = fixtures.encode(np.array([1-1j, 2-2j]))
        self.assertEqual(clips, 3)
        self.assertEqual(data, bytes.fromhex("ff 7f 00 80") * 2)

    def test_frame_length_must_be_exact(self):
        for n in (0, 16380, 16383, 16388):
            with self.subTest(n=n), self.assertRaises(ValueError):
                fixtures.map_numpy(bytes(n))

    def test_exact_bin_multiples_and_normalization(self):
        # Physical spacings calculated independently of the profile reader.
        for r, d in [(12, 0), (35, -4), (35, 4)]:
            with self.subTest(r=r, d=d):
                target = (r*299792458/300e6, d*299792458/(24e9*64*0.0002), 0.5, 0)
                iq, clips = fixtures.generate([target])
                self.assertEqual((len(iq), clips), (16384, 0))
                result = fixtures.map_numpy(iq)
                self.assertEqual(result.shape, (64, 32))
                self.assertEqual(np.unravel_index(np.argmax(abs(result)), result.shape), (r, d+16))
                self.assertAlmostEqual(result[r, d+16], 0.125, delta=1e-5)
                self.assertAlmostEqual(result[r+1, d+16], -0.0625, delta=1e-5)
                self.assertAlmostEqual(result[r, d+15], -0.0625, delta=1e-5)

    def test_signed_phase_and_interleaving(self):
        # Quarter-cycle fast time, negative quarter-cycle slow time.
        iq, _ = fixtures.generate([(32*fixtures.DR, -8*fixtures.DV, 0.5, math.pi/2)])
        self.assertEqual(iq[:8], bytes.fromhex("00 00 00 40 00 c0 00 00"))
        self.assertEqual(iq[512:516], bytes.fromhex("00 40 00 00"))

    def test_seed_and_complex_rms(self):
        a, clips = fixtures.generate([], seed=42, rms=0.08)
        b, _ = fixtures.generate([], seed=43, rms=0.08)
        self.assertEqual(a, fixtures.generate([], seed=42, rms=0.08)[0])
        self.assertNotEqual(a, b)
        self.assertEqual(clips, 0)
        self.assertAlmostEqual(np.sqrt(np.mean(abs(fixtures.decode(a))**2)), 0.08, delta=.003)

    def test_burst_on_first_two_chirps_only(self):
        iq, clips = fixtures.generate([], burst=2)
        self.assertEqual(clips, 0)
        self.assertEqual(iq[1024:], bytes(16384-1024))
        for offset in (0, 512):
            z = fixtures.decode(iq[offset:offset+512])
            self.assertEqual(np.argmax(abs(np.fft.fft(z))), 24)
            np.testing.assert_allclose(abs(z), .4, atol=3e-5)

    def test_invalid_inputs(self):
        for kw in ({"rms": -1}, {"rms": float("nan")}, {"burst": 33}, {"burst": -1}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                fixtures.generate([], **kw)
        with self.assertRaises(ValueError):
            fixtures.generate([(12, float("inf"), .5, 0)])

    def test_frozen_manifest_catches_stale_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            fixtures.freeze(folder)
            manifest = fixtures.verify_vectors(folder)
            self.assertEqual(len(manifest["frames"]), 3)
            for frame in manifest["frames"]:
                raw = (folder / frame["file"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), frame["sha256"])
                self.assertEqual(len(raw), 16384)
            first = folder / "stationary.iq16"
            first.write_bytes(first.read_bytes()[:-4])
            with self.assertRaisesRegex(ValueError, "stationary"):
                fixtures.verify_vectors(folder)
            fixtures.freeze(folder)
            manifest["frames"][1]["timestamp_us"] = -1
            (folder / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "manifest"):
                fixtures.verify_vectors(folder)
            fixtures.freeze(folder)
            (folder / "truth.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "truth"):
                fixtures.verify_vectors(folder)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name) / "out"
        folder = Path(self.temp.name) / "inputs"
        fixtures.freeze(folder)
        self.rows = reference.prepare(folder, self.out)

    def test_numpy_artifacts_have_correct_dimensions_and_signed_peaks(self):
        for row, expected in zip(self.rows, [(12, 0), (35, -4), (35, 4)], strict=True):
            data = (self.out / "numpy" / (row["scenario"] + ".c128")).read_bytes()
            result = np.frombuffer(data, dtype="<c16").reshape((64, 32), order="F")
            self.assertAlmostEqual(result[expected[0], expected[1]+16], .125, delta=1e-5)
            self.assertEqual((row["range_bin"], row["doppler_bin"]), expected)
        self.assertEqual((self.out / "short.iq16").stat().st_size, 16380)

    def test_missing_receipt_cannot_pass(self):
        with self.assertRaises(FileNotFoundError):
            reference.validate(self.out)

    def test_receipt_rejects_stale_and_malformed_metadata(self):
        sources = reference.identities(self.out)
        for change in ({"version": "not MATLAB"}, {"release": "2018a"}, {"dimensions": [32,64]},
                       {"manifest_sha256": "00"}, {"radar_sha256": "00"}, {"entry_sha256": "00"},
                       {"short_rejected": False}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, next(iter(change))):
                packet = dict(**sources, schema=1, release="2026b", version="26.2.0.3476561 (R2026b)",
                              dimensions=[64,32], short_rejected=True, frames=[])
                (self.out / "matlab.json").write_text(json.dumps(packet | change))
                reference.validate(self.out)

    def test_nonfinite_and_wrong_complex_phase_fail_even_with_matching_power(self):
        z = np.zeros((64, 32), dtype=complex)
        z[12, 16] = .125
        for bad in (z * 1j, z + np.nan, z + 1.1e-9, z.T):
            with self.subTest(shape=bad.shape), self.assertRaises(ValueError):
                reference.compare(z, bad)
        self.assertAlmostEqual(reference.compare(z, z + 0.9e-9), 0.9e-9, delta=1e-16)

    def test_altered_numpy_map_fails_revalidation(self):
        (self.out / "numpy" / "stationary.c128").write_bytes(bytes(32768))
        with self.assertRaisesRegex(ValueError, "stationary"):
            reference.validate(self.out)

    def test_batch_log_redacts_home_and_project(self):
        line = f"Qt: NEON failure at {Path.home()}/tmp; project {reference.ROOT}"
        clean = reference.sanitize(line)
        self.assertIn("NEON", clean)
        self.assertNotIn(str(Path.home()), clean)
        self.assertNotIn(str(reference.ROOT), clean)

    def test_batch_launch_failure_is_blocked_not_passed(self):
        status = reference.batch(self.out, str(self.out / "missing-matlab"))
        self.assertEqual(status, "BLOCKED")
        self.assertIn("missing-matlab", (self.out / "batch.log").read_text())
        self.assertFalse((self.out / "matlab.json").exists())

    def test_validation_cannot_overwrite_failed_status(self):
        (self.out / "summary.json").write_text('{"status":"FAIL"}')
        with self.assertRaisesRegex(ValueError, "status"):
            reference.check(self.out)
        self.assertEqual(json.loads((self.out / "summary.json").read_text()), {"status":"FAIL"})

    def test_matlab_qt_startup_error_blocks_gate(self):
        diagnostic = b"Incompatible processor. This Qt build requires the following features:\n    neon\n"
        self.assertEqual(reference.batch_status(-9, diagnostic), "BLOCKED")
        self.assertEqual(reference.batch_status(1, b"complex map mismatch"), "FAIL")
        self.assertEqual(reference.batch_status(0, b"success"), "PASS")


class CommandTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name) / "test project"
        for source in ("config/profile.json", "tools/fixtures.py", "tools/reference.py",
                       "reference/radar.m", "reference/run_radarcore.m"):
            dest = self.root / source
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / source, dest)
        self.out = self.root / "evidence" / "reference"
        self.invoke("tools/fixtures.py")

    def invoke(self, *args, expected=0):
        env = dict(os.environ, MATLAB=str(self.root / "missing-matlab"))
        result = subprocess.run([sys.executable, "-B", *args], cwd=self.root, env=env,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result

    def test_ci_check_preserves_existing_comparison(self):
        self.out.mkdir(parents=True)
        original = self.out / "numpy" / "approaching.c128"
        original.parent.mkdir()
        original.write_bytes(b"existing result")
        self.invoke("tools/reference.py", "--numpy-only")
        self.assertEqual(original.read_bytes(), b"existing result")
        self.assertFalse((self.out / "summary.json").exists())

    def test_unavailable_matlab_never_passes_release(self):
        self.invoke("tools/reference.py", expected=1)
        summary = self.out / "summary.json"
        before = summary.read_bytes()
        self.assertEqual(json.loads(before)["status"], "BLOCKED")
        verify = self.invoke("tools/reference.py", "--check", expected=1)
        self.assertNotIn(str(self.root), verify.stderr)
        self.assertEqual(before, summary.read_bytes())


if __name__ == "__main__":
    unittest.main()
