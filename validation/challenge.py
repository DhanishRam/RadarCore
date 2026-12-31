"""Reproducible software challenges. All emulator writes are temporary."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from fixtures import DR, DV, generate
from qualify import metrics
from transport import trial

IMAGE = ROOT/'evidence/build/radarcore.elf'
HASH = 'e6276977703cff75e0bbf681355120a2c5eb610bab13559934eb5d5fd084cefd'


def target_frames(seed, kind):
    """Generate the same noise and direct returns for paired echo trials."""
    rng = np.random.default_rng(seed)
    phases = rng.uniform(-np.pi, np.pi, 4)
    frames = []
    for k in range(40):
        t = .05*(k-20)
        speeds = [-6, -2, 2, 6] if kind == 'crossing' else [-2]
        truth = [(32*DR+t*d*DV, d*DV, .15, phases[j]) for j, d in enumerate(speeds)]
        returns = truth.copy()
        if kind.startswith('echo'):
            r, v, amp, phase = truth[0]
            returns.append((r+6*DR, v, amp*float(kind[4:]), phase+1.1))
        raw, clips = generate(returns, seed*100+k, .15/np.sqrt(10))
        assert clips == 0
        frames.append((raw, dict(truth=truth, seed=seed*100+k)))
    return frames


def emulator():
    assert hashlib.sha256(IMAGE.read_bytes()).hexdigest() == HASH
    Path('build').mkdir()
    shutil.copyfile(IMAGE, 'build/radarcore.elf')
    cases = {}
    for kind in ['direct','echo0.1','echo0.3','echo0.6','crossing']:
        rows = []
        for seed in range(97400,97405):
            bank = target_frames(seed, kind)
            events, stats, _ = trial(f'{kind}_{seed}', bank, mode=1)
            assert stats['completed']==40 and not any(stats[k] for k in
                ('noncompletions','scheduled_late','telemetry_lost'))
            done = [x for x in events if x['type']==2]
            assert [x['id'] for x in done] == list(range(1,41))
            result = metrics(done, [meta for _,meta in bank])
            rows.append({k:result[k] for k in ('targets','peak_hits','matched_tracks',
                         'false_frames','false_tracks','swaps','coasts')})
        cases[kind] = dict(totals={k:sum(x[k] for x in rows) for k in rows[0]},banks=rows)
    return cases


def host():
    exe = Path.cwd()/'tracker'
    subprocess.run(['clang','-std=c11','-O2','-Ifirmware','-fsanitize=address,undefined',
                    '-fno-sanitize-recover=all','tests/motion.c','firmware/tracking/kalman.c',
                    'firmware/dsp/cfar.c','-lm','-o',exe],cwd=ROOT,check=True)

    def replay(mode, stream):
        return subprocess.run([exe,mode],input=stream,text=True,capture_output=False,
                              stdout=subprocess.PIPE,check=True).stdout.splitlines()

    stationary = ''.join(f'{(i*50000) % 2**32} 1 400\n' for i in range(100000))
    rows = replay('auto', stationary)
    assert len(rows)==100000 and not rows[0]
    for line in rows[1:]:
        ident,r,v,miss = line.split()
        assert ident=='1' and miss=='0' and abs(float(r)-12*DR)<1e-4 and abs(float(v))<1e-6

    rng = np.random.default_rng(913702)
    stream, truth = [], []
    clock = 0
    for _ in range(1000):
        times = np.r_[0,np.cumsum(rng.integers(40000,60001,39))]
        t = times/1e6
        r,v,a = rng.uniform([28,-2,-6],[34,2,6])
        trajectory = np.column_stack([r+t*v+.5*a*t*t,v+a*t])
        cells = np.rint(trajectory/[DR,DV]).astype(int)
        assert np.all((cells[:,0]>=4)&(cells[:,0]<60)&(abs(cells[:,1])<16))
        for ts,(rb,db) in zip(times,cells):
            stream.append(f'{(clock+ts)%2**32} 1 {rb*32+db+16}\n')
        clock += int(times[-1])+500000
        truth.extend(trajectory)
    result = {}
    for mode in ['legacy','auto']:
        rows = replay(mode,''.join(stream))
        assert len(rows)==40000
        matched = missing = multiple = 0
        errors = []
        for i,(line,target) in enumerate(zip(rows,truth)):
            if i%40==0:
                assert not line
                continue
            fields = line.split()
            if not fields:
                missing+=1
            elif len(fields)>4:
                multiple+=1
            else:
                delta = np.array(fields[1:3],float)-target
                errors.append(delta)
                matched+=int(np.all(abs(delta)<=[DR,DV]))
        result[mode]=dict(matched=matched,eligible=39000,missing=missing,multiple=multiple,
                          single_output_rmse=np.sqrt(np.mean(np.square(errors),axis=0)).tolist())
    return dict(stationary_updates=100000,random_paths=1000,models=result)


if __name__=='__main__':
    if not __debug__:raise SystemExit('Assertions required')
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        report=dict(elf=HASH,host=host(),qemu=emulator())
        os.chdir(ROOT)
    print(json.dumps(report,indent=2,allow_nan=False))
