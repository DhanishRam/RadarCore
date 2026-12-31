"""The quality gate must fail when one measured module disappears or regresses."""
from pathlib import Path
import unittest

from quality import score


def result(cfar=(100, 100), kalman=(9, 10), mitigation=(19, 20)):
    records = []
    for name, (covered, count) in (
        ('firmware/dsp/cfar.c', cfar),
        ('firmware/tracking/kalman.c', kalman),
        ('firmware/dsp/mitigation.h', mitigation),
        ('tests/fuzz_dsp.c', (1000, 1000)),
    ):
        records.append({'filename': str(Path(name).resolve()),
                        'summary': {'branches': {'covered': covered, 'count': count}}})
    return {'data': [{'files': records}]}


class QualityGate(unittest.TestCase):
    def test_weights_branch_counts_and_omits_test_code(self):
        grade = score(result())
        self.assertAlmostEqual(grade['branch_percent'], 100 * 128 / 130)
        self.assertEqual(len(grade['files']), 3)
        self.assertEqual(grade['files']['firmware/tracking/kalman.c']['percent'], 90.0)
        self.assertNotIn(str(Path.cwd()), str(grade))

    def test_aggregate_cannot_hide_weak_module(self):
        with self.assertRaises(ValueError):
            score(result(kalman=(8, 10)))

    def test_unmeasured_or_impossible_counts_fail(self):
        for pair in ((0, 0), (10, 9), (-1, 1), (90, 101)):
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                score(result(cfar=pair))

    def test_missing_or_duplicate_source_fails(self):
        report = result()
        rows = report['data'][0]['files']
        rows.pop(1)
        with self.assertRaises(ValueError):
            score(report)
        rows.append(rows[0])
        with self.assertRaises(ValueError):
            score(report)
