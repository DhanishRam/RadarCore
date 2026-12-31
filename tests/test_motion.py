"""Host-only comparison at the quantized detection interface."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from fixtures import DR, DV


BINS = np.array([DR, DV])
DT = .05


def ramp(a, flip=False):
    """Exactly integrate constant acceleration, optionally reversing at 1 s."""
    t = np.arange(40) * DT
    v0 = (-2 if flip else -4) * np.sign(a)
    after = np.maximum(t-1, 0) if flip else 0
    return np.column_stack((32*DR + v0*t + a*t*t/2 - a*after**2,
                            v0 + a*t - 2*a*after))


def cells(truth):
    indices = np.rint(truth/BINS).astype(int)
    return indices[..., 0]*32 + indices[..., 1] + 16


def score(estimates, truth):
    """Include every estimate after the first frame, even outside the gate."""
    error = estimates[1:] - truth[1:]
    return np.mean(np.all(np.abs(error) <= BINS, axis=1)), np.sqrt(np.mean(error**2, axis=0))


class Motion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = Path(folder.name) / 'motion'
        subprocess.run([os.getenv('HOST_CC', 'clang'), '-std=c11', '-O2', '-Ifirmware',
                        'tests/motion.c', 'firmware/tracking/kalman.c', 'firmware/dsp/cfar.c',
                        '-o', cls.exe], cwd=ROOT, check=True)

    def replay(self, observations, mode='auto'):
        data = ''.join(f"{i*50000} {len(row)} " + ' '.join(map(str, row)) + '\n'
                       for i, row in enumerate(observations))
        proc = subprocess.run([self.exe, mode], text=True, input=data,
                              check=True, capture_output=True)
        rows = [np.array(line.split(), float).reshape(-1, 4)
                for line in proc.stdout.splitlines()]
        self.assertEqual(len(rows), len(observations))
        self.assertEqual(len(rows[0]), 0)
        return rows

    def single(self, truth, mode='auto', misses=()):
        rows = self.replay([[] if i in misses else [c]
                            for i, c in enumerate(cells(truth))], mode)
        for i, row in enumerate(rows[1:], 1):
            self.assertEqual(row[:, 0].tolist(), [1], f'frame {i}')
            self.assertEqual(row[0, 3] > 0, i in misses)
        return np.vstack(([np.nan, np.nan], [row[0, 1:3] for row in rows[1:]]))

    def test_signed_acceleration_and_reversal(self):
        for a in (-6, -4, -2, -1, 1, 2, 4, 6):
            for flip in (False, True):
                with self.subTest(a=a, flip=flip):
                    truth = ramp(a, flip)
                    rate, rms = score(self.single(truth), truth)
                    self.assertGreaterEqual(rate, .95)
                    self.assertLess(rms[0], .35)
                    self.assertLess(rms[1], .32)

    def test_legacy_lag_includes_outliers(self):
        truth = ramp(4)
        rate, rms = score(self.single(truth, 'legacy'), truth)
        self.assertEqual(rate, 11/39)
        self.assertAlmostEqual(rms[1], 1.346, places=2)

    def test_coast_and_reacquire(self):
        truth = ramp(-6)
        rate, _ = score(self.single(truth, misses=(17, 18, 19)), truth)
        self.assertGreaterEqual(rate, .95)
        obs = [[c] for c in cells(truth)]
        obs[17:21] = [[], [], [], []]
        rows = self.replay(obs)
        self.assertEqual([len(r) for r in rows[20:23]], [0, 0, 1])
        self.assertNotEqual(rows[22][0, 0], rows[16][0, 0])

    def test_long_gap_expires_without_aborting(self):
        for start in (0,2**32-100000):
            for gap in (200000,200001,20000000,60000000,2**31-1):
                times=[start,start+50000,start+50000+gap,start+100000+gap]
                text=''.join(f'{k%2**32} 1 400\n' for k in times)
                proc=subprocess.run([self.exe,'auto'],input=text,text=True,capture_output=True,check=True)
                rows=proc.stdout.splitlines()
                self.assertEqual(rows[1].split()[0],'1')
                self.assertEqual(bool(rows[2].strip()),gap<=200000)
                self.assertEqual(rows[-1].split()[0],'2' if gap>200000 else '1')

    def test_crossing(self):
        for velocity in (DV, 1.5*DV, 3*DV):
            v = np.array([-velocity, velocity])
            r = 30*DR + (np.arange(40)[:, None]-20)*DT*v
            truth = np.stack((r, np.broadcast_to(v, r.shape)), axis=2)
            rows = self.replay([sorted(pair) for pair in cells(truth)])
            for row, target in zip(rows[1:], truth[1:], strict=True):
                self.assertEqual(row[:, 0].tolist(), [1, 2])
                self.assertTrue(np.all(abs(row[:, 1:3]-target[::-1]) <= BINS))


if __name__ == '__main__':
    unittest.main()
