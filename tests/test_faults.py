"""Target stress campaign and reusable checks for captured UART records."""
import json
import sys
import unittest
from pathlib import Path as P

import numpy as np

sys.path.insert(0, 'tools')
import build
from transport import KEYS, STATS, bank, decode, reconcile, trial
from scenes import frame, pair
from bench import save

RELEASES = 10_000
WRAP_START = 2**32 - 80
STAGES = ('copy_us', 'ready_us', 'map_us', 'cfar_us', 'filter_us', 'jitter_us')
REJECTS = {
    'truncated': 1, 'duplicate': 2, 'offset': 3, 'checksum': 4,
    'checksum_poison': 4, 'timestamp_duplicate': 7, 'timestamp_reverse': 7,
    'timestamp_half': 7,
}
CASES = {
    'transfer': dict(flags=8, delay=200),
    'transfer_120': dict(flags=8, delay=120, n=2),
    'transfer_120_wrap': dict(flags=8, delay=120, n=2, variant='wrap'),
    'transfer_120_long': dict(flags=8, delay=120),
    'transfer_120_pressure': dict(flags=8 | 128, delay=120),
    'repeat_wrap': dict(fault='repeat_wrap'),
    'overload': dict(delay=120),
    'stall': dict(delay=200),
    'warm_stall': dict(delay=200, delay_at=3),
    **{name: dict(fault=name) for name in REJECTS},
    'rollover': dict(first=0xfffffffd, clock=0xfffe0000),
    'ring_full': dict(flags=512),
    'missed_irq': dict(flags=256, delay_at=9),
    'counter_wrap': dict(flags=1024),
    'slow_logger': dict(flags=128),
    'uart_timeout': dict(flags=2048),
    'nominal': dict(n=RELEASES),
    'quiet': dict(n=RELEASES, flags=4),
}
EXPECTED_LOSS = {
    'transfer_120_long': 1, 'transfer_120_pressure': 7,
    'slow_logger': 8, 'uart_timeout': 1,
}


class Faults(unittest.TestCase):
    @staticmethod
    def stream(event, summary, payload=''):
        def wire(row, keys):
            return ' '.join(str(row.get(k, 0)) for k in keys)
        release = dict(type=1, seq=1, tick=event['tick'])
        return (f'BOOT RC1 M4\nBANK 1 42 1 0\nE {wire(release, KEYS)}\n'
                f'E {wire(event, KEYS)}{payload}\nS {wire(summary, STATS)}\nDONE RC1\n')

    def test_deadline_boundary_across_tick_rollover(self):
        # The delayed release crosses zero. Fractional tick jitter must not
        # be added twice to the tick-based latency.
        for elapsed, late in ((49999, 0), (50000, 0), (50001, 1)):
            row = dict(type=2, seq=2, tick=3, end=3 + (elapsed - 10000) // 1000,
                       planned_tick=2**32 - 7, jitter_us=10037,
                       latency_us=elapsed - 10000, scheduled_us=elapsed)
            stats = dict(releases=1, completed=1, events_sent=2, events_attempted=2,
                         scheduled_late=late, max_scheduled_us=elapsed, scheduled_sum_us=elapsed,
                         latency_sum_us=elapsed - 10000, max_us=elapsed - 10000)
            events, summary, _ = decode(self.stream(row, stats))
            self.assertEqual(events[1]['scheduled_us'], elapsed)
            self.assertEqual(summary['scheduled_late'], late)
            with self.assertRaises(ValueError):
                decode(self.stream(row | dict(scheduled_us=elapsed + 37), stats))
            for bad in (dict(scheduled_late=1-late), dict(late=1), dict(noncompletions=1),
                        dict(events_attempted=3), dict(max_scheduled_us=elapsed+1),
                        dict(scheduled_sum_us=elapsed-1)):
                with self.assertRaises(ValueError):
                    decode(self.stream(row, stats | bad))

    def test_full_event_payload(self):
        # Maximal peak and track counts exercise the tail of the wire record.
        row = dict(type=2, seq=2, tick=0xffffffff, planned_tick=0xffffffff,
                   id=0xffffffff, valid=1, count=16, gain_shift=12, degraded=1)
        stats = dict(releases=1, completed=1, events_attempted=2, events_sent=2)
        peaks = ''.join(f' {1919-i} 2147483648' for i in range(16))
        tracks = ''.join(f' {0xffffffff-i} 3212836864 3212836864 255 65535 255' for i in range(4))
        events, _, _ = decode(self.stream(row, stats, peaks + tracks))
        result = events[-1]
        self.assertEqual(len(result['peaks']), 16)
        self.assertEqual(result['tracks'][-1]['id'], 0xffffffff-3)
        self.assertEqual((result['gain_shift'], result['degraded']), (12, 1))
        self.assertLessEqual(len(result['line']) + 1, 970)
        with self.assertRaises(ValueError):
            decode(self.stream(row, stats, peaks + tracks + ' '*970))
        for bad in (dict(gain_shift=13), dict(degraded=2)):
            with self.assertRaises(ValueError):
                decode(self.stream(row | bad, stats, peaks + tracks))
        with self.assertRaises(ValueError):
            decode(self.stream(row, stats, peaks + tracks + ' 1 0 0 1 65535 0'))

    def test_pressure_rejects_unaccounted_loss(self):
        stats = dict(releases=1, completed=1, events_sent=0, telemetry_peak=4)
        for attempted, lost in ((2, 1), (1, 1), (3, 3)):
            stats.update(events_attempted=attempted, telemetry_lost=lost)
            line = ' '.join(str(stats.get(k, 0)) for k in STATS)
            with self.assertRaises(ValueError):
                decode(f'BOOT RC1 M4\nBANK 1 42 1 128\nS {line}\nDONE RC1\n')

    def test_decoder_rejects_malformed(self):
        for log in ('', 'E 1 2 3', 'BOOT RC1 M4\nDONE RC1\n'):
            with self.assertRaises(ValueError):
                decode(log)

    def test_reconcile(self):
        with self.assertRaises(ValueError):
            reconcile(dict(releases=3, completed=1, rejected=0, dropped=1, cancelled=0))

    def test_short(self):
        with self.assertRaises(ValueError):
            bank('bad', [(bytes(16380), {})])

    def test_bad_sequence(self):
        event = 'E 3 1' + ' 0' * (len(KEYS) - 2)
        stats = 'S 1 1' + ' 0' * (len(STATS) - 2)
        with self.assertRaisesRegex(ValueError, 'invalid event'):
            decode(f'BOOT RC1 M4\nBANK 1 42 1 0\n{event}\n{stats}\nDONE RC1\n')

    def test_incomplete_profiling_fails(self):
        # An apparently fast run with no stage measurements cannot pass.
        with self.assertRaises(AssertionError):
            check_timing([], dict(max_us=100, latency_sum_us=100))

    def test_inconsistent_stage_counters_fail(self):
        # A zero wait is valid at microsecond resolution.
        row = dict(copy_us=80, ready_us=0, map_us=500, cfar_us=300,
                   filter_us=17, jitter_us=0, latency_us=900,
                   planned_tick=0, tick=0, scheduled_us=900)
        stats = dict(max_copy_us=80, max_ready_us=0, max_map_us=500, max_cfar_us=300,
                     max_filter_us=17, max_jitter_us=0, max_us=900, latency_sum_us=900,
                     late=0, scheduled_late=0, max_scheduled_us=900, scheduled_sum_us=900)
        check_timing([row], stats)
        with self.assertRaises(AssertionError):
            check_timing([row], stats | dict(max_cfar_us=299))
        with self.assertRaises(AssertionError):
            check_timing([row | dict(cfar_us=305)], stats | dict(max_cfar_us=305))


def check_timing(done, stats):
    assert done, 'no timing observations'
    assert sum(r['latency_us'] for r in done) == stats['latency_sum_us']
    assert max(r['latency_us'] for r in done) == stats['max_us']
    assert sum(r['scheduled_us'] for r in done) == stats['scheduled_sum_us']
    assert max(r['scheduled_us'] for r in done) == stats['max_scheduled_us']
    assert sum(r['latency_us'] > 50000 for r in done) == stats['late']
    assert sum(r['scheduled_us'] > 50000 for r in done) == stats['scheduled_late']
    for key in STAGES:
        assert max(r[key] for r in done) == stats['max_' + key], key
    for row in done:
        # Jitter is relative to the planned release, latency to the actual tick.
        delay_us = ((row['tick'] - row['planned_tick']) & 0xffffffff) * 1000
        assert delay_us <= row['jitter_us'] < delay_us + 1000
        assert row['scheduled_us'] == row['latency_us'] + delay_us
        assert sum(row[k] for k in STAGES if k != 'jitter_us') <= row['latency_us']
        assert row['copy_us'] and row['map_us'] and row['cfar_us']


def check_trial(name, events, stats):
    """Recheck an entire case from decoded data, without changing the evidence."""
    s = stats
    reconcile(s)
    count = CASES[name].get('n', {'transfer': 1, 'repeat_wrap': 4}.get(name, 10))
    assert s['releases'] == count, (name, s['releases'], count)
    assert min(s['free_' + t] for t in ('acquire','worker','supervisor','uart','idle')) >= 256
    assert s['max_depth'] <= s['peak_busy'] <= 2 and s['telemetry_peak'] <= 4
    assert s['events_sent'] == len(events)
    assert s['telemetry_lost'] == EXPECTED_LOSS.get(name, 0)
    assert s['events_attempted'] == len(events) + s['telemetry_lost']
    assert [r['seq'] for r in events] == list(range(1, len(events) + 1))
    assert s['irq_missed'] == s['irq_recovered'] == int(name == 'missed_irq')
    assert s['uart_timeouts'] == int(name == 'uart_timeout')
    done = [r for r in events if r['type'] == 2]
    ids = [r['id'] for r in done]
    drops = [r['end'] for r in events if r['type'] == 4]
    if done and len(done) == s['completed']:
        check_timing(done, s)
    if not name.startswith('transfer_120'):
        assert s['scheduled_late'] == s['late']
        assert s['scheduled_sum_us'] == s['latency_sum_us']
    if name in ('nominal', 'quiet'):
        assert s['completed'] == RELEASES and s['late'] == s['watchdogs'] == 0
        assert 0 < s['max_us'] == s['max_scheduled_us'] <= 50000 and s['max_jitter_us'] < 1000
        # A complete task switch can quantize to zero microseconds.
        assert 0 <= s['max_ready_us'] < 1000
        assert min(s['max_copy_us'], s['max_map_us'], s['max_cfar_us'], s['max_filter_us']) > 0
        if name == 'nominal':
            assert ids == list(range(1, RELEASES + 1))
            assert [r['tick'] for r in done] == list(range(0, RELEASES * 50, 50))
            assert [r['planned_tick'] for r in done] == list(range(0, RELEASES * 50, 50))
            assert len(events) == 2 * RELEASES
        else:
            assert not events and s['telemetry_peak'] == 0
    elif name == 'transfer':
        assert s['cancelled'] == s['stale'] == s['watchdogs'] == 1 and not done
        assert s['noncompletions'] == 1 and s['scheduled_late'] == s['late'] == 0
        assert [r['type'] for r in events] == [5, 6]
        assert [r['end'] for r in events] == [150, 200]
    elif name.startswith('transfer_120'):
        assert (s['scheduled_late'], s['late']) == (2, 1)
        assert s['watchdogs'] == s['cancelled'] == s['rejected'] == 0
        assert s['max_depth'] == s['peak_busy'] == 2 and s['telemetry_peak'] == 4
        assert s['scheduled_sum_us'] - s['latency_sum_us'] == 70000
        assert 120000 <= s['max_copy_us'] < s['max_scheduled_us'] < 150000
        assert 70000 <= s['max_jitter_us'] < 71000
        if count == 2:
            start = WRAP_START if name == 'transfer_120_wrap' else 0
            assert ids == [1, 2] and s['noncompletions'] == 0
            assert [r['planned_tick'] for r in done] == [start, start + 50]
            assert [r['tick'] for r in done] == [start, (start + 120) & 0xffffffff]
            assert done[0]['scheduled_us'] == done[0]['latency_us'] > 50000
            assert done[1]['scheduled_us'] > 50000 >= done[1]['latency_us']
            if start:
                assert all(r['end'] < r['planned_tick'] for r in done)
        else:
            # Five events precede the first logger opportunity. Frame 2
            # committed and missed its scheduled deadline despite no E line.
            assert s['completed'] == 9 and s['noncompletions'] == s['dropped'] == 1
            assert s['events_attempted'] == 19 and drops == [120]
            assert [(r['type'], r['id']) for r in events[:4]] == [(1, 1), (1, 2), (4, 3), (2, 1)]
            resume = 7 if name == 'transfer_120_pressure' else 4
            assert ids == [1, *range(resume, 11)] and done[-1]['valid']
            assert [r['planned_tick'] for r in done] == [(i-1)*50 for i in ids]
            assert sum(r['scheduled_us'] > 50000 for r in done) == 1
    elif name == 'repeat_wrap':
        assert s['rejected'] == 2 and ids == [1, 0x70000001]
    elif name in ('overload', 'stall', 'ring_full'):
        assert [r['tick'] for r in events if r['type'] in (1, 4)][:3] == [0, 50, 100]
        assert s['peak_busy'] == 2 and drops[0] == 100
        if name == 'stall':
            assert s['watchdogs'] == s['stale'] == 1 and s['cancelled'] == 2
            assert 150 <= next(r['end'] for r in events if r['type'] == 5) <= 155
            assert next(r['end'] for r in events if r['type'] == 6) == 200
            assert all(r['gen'] == 2 and r['id'] > 2 and r['tick'] >= 200 for r in done)
            assert not done[0]['valid'] and not done[0]['tracks']
            assert done[1]['valid'] and len(done[1]['tracks']) == 2
            assert [r['id'] for r in events if r['type'] == 7] == [done[1]['id']]
        else:
            assert drops == [100] and s['watchdogs'] == s['cancelled'] == 0 and s['late'] == 2
            assert ids == [1, 2, 4, 5, 6, 7, 8, 9, 10]
            queued = next(r for r in events if r['type'] == 1 and r['tick'] == 50)
            assert queued['busy'] == 2
            if name == 'overload':
                assert done[0]['end'] == 120 and queued['depth'] == 1
            else:
                assert queued['depth'] == s['max_depth'] == 2
                assert done[0]['ready_us'] >= 109000 and done[1]['ready_us'] >= 59000
                assert done[0]['slot'] != done[1]['slot']
    elif name == 'warm_stall':
        assert done[1]['valid'] and len(done[1]['tracks']) == 2
        assert [r['end'] for r in events if r['type'] == 5] == [300]
        assert [r['id'] for r in events if r['type'] == 6] == [4]
        assert all(not r['tracks'] and not r['valid'] for r in events if 300 <= r['end'] < done[-1]['end'])
        assert done[-2]['gen'] == 2 and not done[-2]['valid']
        assert done[-1]['gen'] == 2 and done[-1]['valid'] and len(done[-1]['tracks']) == 2
        assert not any(r['degraded'] for r in done[-2:])
    elif name in ('rollover', 'counter_wrap', 'missed_irq'):
        first = CASES[name].get('first', 1)
        assert ids == [(first + i) & 0xffffffff for i in range(10)]
        assert s['completed'] == 10 and s['watchdogs'] == s['late'] == 0
        assert len(events) == 20 and s['max_us'] <= 50000
        if name == 'missed_irq':
            # A final lost notification cannot be rescued by a future release.
            assert 4000 <= done[-1]['ready_us'] <= 10000
    elif name in ('slow_logger', 'uart_timeout'):
        assert s['completed'] == 10 and s['late'] == s['watchdogs'] == s['dropped'] == 0
        assert 0 < s['telemetry_lost'] < 20 and len(events) + s['telemetry_lost'] == 20
        assert ids[-1] == 10 and done[-1]['valid']
        if name == 'slow_logger':
            assert s['telemetry_peak'] == 4 and s['telemetry_lost'] > 1
        else:
            assert s['telemetry_lost'] == 1 and events[0]['type'] == 2
    else:
        assert s['completed'] == 9 and s['rejected'] == 1 and not s['watchdogs']
        assert [r['reason'] for r in events if r['type'] == 3] == [REJECTS[name]]
        assert ids == [1, 2, 4, 5, 6, 7, 8, 9, 10]


def campaign():
    out = {}
    frames = [pair(i) for i in range(10)]
    build.make('wrap')
    for name, options in CASES.items():
        n = options.get('n', {'transfer': 1, 'repeat_wrap': 4}.get(name, len(frames)))
        inputs = frames[:n]
        if name == 'warm_stall':
            # The cancelled update learns a very low background. Keeping
            # it would mark the next ordinary input as degraded.
            inputs[options['delay_at']] = frame([], seed=70003, rms=.00025)
        events, stats, _ = trial(name, inputs, **options)
        print(name, stats, flush=True)
        check_trial(name, events, stats)
        out[name] = dict(stats)
        if name == 'nominal':
            done = [r for r in events if r['type'] == 2]
            stages = {}
            for key in (*STAGES, 'latency_us', 'scheduled_us'):
                values = [row[key] for row in done]
                stages[key] = dict(zip(('p50','p95','p99','max'),
                                        map(float, np.percentile(values, [50,95,99,100])), strict=True))
            out[name].update(p50_us=stages['latency_us']['p50'], p95_us=stages['latency_us']['p95'],
                             p99_us=stages['latency_us']['p99'], stages=stages)
    out['ram'] = json.loads(P('evidence/build/manifest.json').read_text())['ram']
    assert 0 < out['ram'] < 72 * 1024
    out['telemetry_delta_us'] = (out['nominal']['latency_sum_us'] - out['quiet']['latency_sum_us']) / RELEASES
    save('evidence/stress.json', out)


if __name__ == '__main__':
    campaign()
