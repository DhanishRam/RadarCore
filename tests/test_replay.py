"""Exercise the recorder in disposable directories. No emulator required."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


sys.path.insert(0, str(ROOT))


def scene():
    frames = []
    for n in range(40):
        power = [[0] * 32 for _ in range(64)]
        power[12][16], power[35][12] = 1000, 100
        r = 35 - n * 0.2
        tracks = [] if not n else [
            dict(id=7, r=r + 0.2, v=-4.1, miss=int(n == 12)),
            dict(id=8, r=12, v=0.0, miss=0)]
        frames.append(dict(id=n + 1, ms=n * 50, truth=[[12, 0], [r, -4]],
                           peaks=[[12, 0], [round(r), -4]], power=power,
                           tracks=tracks, raw=f"frame {n + 1} </script><b> &"))
    faults = {}
    for key, event in [('truncated', 'Rejected'), ('overload', 'Dropped'), ('stall', 'Watchdog')]:
        faults[key] = [dict(ms=0, event="Released", raw="release"),
                       dict(ms=150, event=event, raw=key + " raw"),
                       dict(ms=250, event="Recovered", raw="fresh")]
    counters = dict(rejected=0, dropped=1, cancelled=2, watchdogs=1, gen=2, valid=0)
    faults["stall"] = [
        dict(ms=0, event="Released", raw="release"),
        dict(ms=150, event="Watchdog", raw="trip < &", **counters),
        dict(ms=200, event="Stale suppressed", raw="late", **(counters | {"gen": 1})),
        dict(ms=250, event="Completed", raw="held", **counters),
        dict(ms=300, event="Completed", raw="fresh", **(counters | {"valid": 1})),
        dict(ms=300, event="Recovered", raw="recovered", **counters)]
    return dict(frames=frames, dr=1, dv=1, faults=faults)


def paired_scene():
    data = scene()
    pair = dict(before=[], after=[], ram=86016, baseline_ram=81920,
                description="One target </script><b> & two bursts")
    for n in range(40):
        burst = n in (6, 7)
        for key in ("before", "after"):
            treated = key == "after"
            power = [[0] * 32 for _ in range(64)]
            power[12][16] = 100
            peaks = [[12, 0]]
            tracks = [dict(id=1, r=12, v=0, miss=0)] if n else []
            if burst and not treated:
                power[35][12] = 1000
                # Two eligible peaks still count as one detection. A coasting
                # track in the next frame does not count as a measured peak.
                peaks = [[12, 0], [13, 0], [35, -4]] if n == 6 else [[35, -4]]
                tracks[0]["miss"] = int(n == 7)
                tracks.append(dict(id=2, r=35, v=-4, miss=0))
            pair[key].append(dict(id=n + 1, ms=n * 50, truth=[[12, 0]], peaks=peaks,
                                  power=power, tracks=tracks, raw=f"{key} {n + 1} </script><b>",
                                  digest=f"{n:064x}", interference=burst, latency_us=4000 + n + 500 * treated,
                                  mitigated=64 if burst and treated else 0, os=int(burst and treated),
                                  false_tracks=int(burst and not treated)))
    return dict(data, comparison=pair)


def generate(folder, data):
    target = folder / 'evidence' / 'demo.json'
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(data), encoding="utf-8")
    return subprocess.run([sys.executable, '-B', str(ROOT / 'tools/replay.py')],
                          cwd=folder, capture_output=True, text=True, timeout=10)


class TestReplay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.html = self.folder / 'dist' / 'RadarCore_Replay.html'
        self.graphic = self.folder / 'evidence' / 'overview.svg'

    def test_standalone_recording_round_trips_uart_and_signed_axes(self):
        data = scene()
        result = generate(self.folder, data)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = self.html.read_text(encoding='utf-8')
        self.assertNotRegex(page, r'(?:src|href)="https?://|\bfetch\(')
        self.assertNotIn("</script><b>", page)
        recording = re.search(r'<script id="recording" type="application/json">(.*?)</script>', page)
        self.assertIsNotNone(recording)
        self.assertEqual(json.loads(recording[1]), data)
        svg = ET.parse(self.graphic)
        labels = " ".join(svg.getroot().itertext())
        for label in ["Track 7", "Track 8", "Range (m)", "Radial velocity (m/s)",
                      "Truth", "Peak", "−4.10", "27.40"]:
            self.assertIn(label, labels)
        self.assertNotIn("http://", self.graphic.read_text().replace("http://www.w3.org/2000/svg", ''))

    def test_pairing_preserves_two_matches_and_limits_both_axes(self):
        from tools.replay import match
        truth = [[1, -2], [2, -2]]
        tracks = [dict(r=1.1, v=-2), dict(r=0.5, v=-2)]
        # The closest first choice would leave the second track unpaired.
        self.assertEqual(match(truth, tracks, 1, 1), [1, 0])
        tracks[0]['v'] = -3.01
        self.assertEqual(match(truth, tracks, 1, 1), [None, 0])

    def test_power_map_orientation_and_layers(self):
        data = scene()
        result = generate(self.folder, data)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = self.html.read_text()
        plots = json.loads(re.search(r'<script id="plots" type="application/json">(.*?)</script>', page)[1])
        self.assertEqual(len(plots), 40)
        self.assertEqual(plots[0]["matches"], [])
        self.assertEqual(plots[-1]["matches"], [1, 0])
        # The strongest station is on zero Doppler, then -4 appears lower.
        self.assertIn('fill="#fff4b8" d="M12,15h1v1h-1Z"', plots[0]['map'])
        self.assertIn('fill="#c5f7e1" d="M35,19h1v1h-1Z"', plots[0]['map'])
        self.assertIn('translate(492.00 248.00)', plots[0]['markers'])
        self.assertIn('class="tracks"', plots[1]['markers'])

    def test_compared_maps_share_a_scale_and_preserve_both_records(self):
        data = paired_scene()
        result = generate(self.folder, data)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = self.html.read_text()
        self.assertNotIn("</script><b>", page)
        self.assertNotRegex(page, r'(?:src|href)="https?://|\bfetch\(')
        recording = re.search(r'<script id="recording" type="application/json">(.*?)</script>', page)
        self.assertEqual(json.loads(recording[1]), data)
        charts = re.search(r'<script id="comparisonPlots" type="application/json">(.*?)</script>', page)
        self.assertIsNotNone(charts)
        plots = json.loads(charts[1])
        for side in ("before", "after"):
            self.assertEqual(len(plots[side]), 40)
            self.assertIn('fill="#c5f7e1" d="M12,15h1v1h-1Z"', plots[side][6]["map"])
        self.assertIn('fill="#fff4b8" d="M35,19h1v1h-1Z"', plots["before"][6]["map"])
        self.assertEqual(plots["before"][6]["matches"], [0, None])
        self.assertEqual(plots["after"][6]["matches"], [0])
        self.assertTrue(plots["before"][6]["detected"])
        self.assertFalse(plots["before"][7]["detected"])
        self.assertTrue(plots["after"][7]["detected"])
        before, after = plots["totals"]["before"], plots["totals"]["after"]
        self.assertEqual((before["detected"], after["detected"]), (39, 40))
        self.assertEqual((before["tracked"], after["tracked"]), (39, 39))
        self.assertEqual((before["false_tracks"], after["false_tracks"]), (2, 0))
        self.assertEqual((before["max_us"], after["max_us"]), (4039, 4539))

    def test_misaligned_or_invalid_comparisons_do_not_replace_a_recording(self):
        self.html.parent.mkdir()
        self.html.write_text("preserve")
        for key, value in (("digest", "a" * 64), ("digest", "not a hash"), ("truth", [[13, 0]]),
                           ("id", 500), ("ms", 301), ("interference", False), ("latency_us", -1), ("os", 2),
                           ("mitigated", -1), ("false_tracks", 1), ("power", []),
                           ("ram", 0), ("baseline_ram", -1), ("description", ""), ("after", [])):
            data = paired_scene()
            pair = data["comparison"]
            with self.subTest(field=key, value=value):
                target = pair if key in pair else pair["after"][6]
                target[key] = value
                if value == "not a hash":
                    pair["before"][6][key] = value
                result = generate(self.folder, data)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(key, result.stderr)
                self.assertEqual(self.html.read_text(), "preserve")
                self.assertFalse(self.graphic.exists())

    def test_comparison_clip_follows_all_paired_frames_then_scene_and_faults(self):
        result = generate(self.folder, paired_scene())
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/replay.py'),
                                 '--clip-frames', 'stills'], cwd=self.folder,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        slides = sorted((self.folder / "stills").glob("*.svg"))
        self.assertEqual(len(slides), 85)
        labels = [" ".join(ET.parse(slide).getroot().itertext()) for slide in slides]
        self.assertIn("Baseline", labels[0])
        self.assertIn("Mitigation", labels[0])
        self.assertIn("300 ms", labels[6])
        self.assertIn("1 false track", labels[6])
        self.assertIn("0 false tracks", labels[6])
        self.assertIn("4.506 ms", labels[6])
        self.assertIn("39/40", labels[6])
        self.assertIn("40/40", labels[6])
        self.assertIn("1950 ms", labels[39])
        self.assertIn("Range history", labels[40])
        self.assertIn("Rejected", labels[80])
        self.assertIn("Recovered", labels[-1])

    def test_clip_frames_show_scene_and_faults(self):
        result = generate(self.folder, scene())
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/replay.py'),
                                 '--clip-frames', 'stills'], cwd=self.folder,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        slides = sorted((self.folder / "stills").glob("*.svg"))
        self.assertGreaterEqual(len(slides), 43)
        labels = [" ".join(ET.parse(slide).getroot().itertext()) for slide in slides]
        self.assertIn("0 ms", labels[0])
        self.assertIn("1950 ms", labels[39])
        self.assertIn("Rejected", labels[40])
        self.assertIn("Dropped", labels[41])
        self.assertIn("Watchdog", labels[42])
        self.assertIn("Stale suppressed", labels[43])
        self.assertIn("Recovered", labels[-1])
        self.assertIn("Completed · valid", labels[-1])
        self.assertIn("Completed · held", labels[-1])
        self.assertIn("Generation 2", labels[42])
        self.assertIn("Cancelled 2", labels[42])
        self.assertIn("trip < &", labels[42])

    @unittest.skipUnless(os.environ.get('RADARCORE_NATIVE_TEST') == '1',
                         'Optional JavaScriptCore and ImageIO check on macOS')
    def test_playback_and_clip(self):
        self.test_clip_frames_show_scene_and_faults()
        self.check_native(45)

    @unittest.skipUnless(os.environ.get('RADARCORE_NATIVE_TEST') == '1',
                         'Optional JavaScriptCore and ImageIO check on macOS')
    def test_compared_playback_and_clip(self):
        self.test_comparison_clip_follows_all_paired_frames_then_scene_and_faults()
        self.check_native(85)

    def check_native(self, frames):
        movie = self.folder / "demo.gif"
        native = subprocess.run(["swift", "-module-cache-path", str(self.folder / "cache"),
                                 str(ROOT / "tools" / "capture.swift"), str(self.html),
                                 str(self.folder / "stills"), str(movie)],
                                timeout=360, capture_output=True, text=True)
        self.assertEqual(native.returncode, 0, native.stderr)
        self.assertIn("JavaScriptCore checks passed", native.stdout)
        encoded = movie.read_bytes()
        self.assertTrue(encoded.startswith(b'GIF89a'))
        self.assertIn(b'NETSCAPE2.0', encoded)
        self.assertGreaterEqual(encoded.count(b'!\xf9\x04'), frames)
        self.assertGreater(movie.stat().st_size, 100000)

    def test_corrupt_evidence_cannot_replace_existing_replay(self):
        self.html.parent.mkdir()
        self.html.write_text("preserve")
        for error in ("power", "frames", "id", "tracks", "faults", "truth", "ms", "raw", "dv"):
            data = scene()
            first = data["frames"][0]
            if error == "power":
                first["power"][2].pop()
            elif error == "id":
                first["id"] = data["frames"][1]["id"]
            elif error == "tracks":
                data['frames'][2]["tracks"][0]["r"] = float("nan")
            elif error == "frames":
                data["frames"].pop()
            elif error == "faults":
                del data["faults"]["stall"]
            elif error == "truth":
                first["truth"] = []
            elif error == "ms":
                first["ms"] = 100
            elif error == "raw":
                first["raw"] = ""
            else:
                data["dv"] = 0
            with self.subTest(field=error):
                result = generate(self.folder, data)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertEqual(self.html.read_text(), "preserve")
                self.assertFalse(self.graphic.exists())


if __name__ == '__main__':
    unittest.main()
