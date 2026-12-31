"""Paired real clutter backgrounds with injected targets in benchmark coordinates."""
from pathlib import Path
import json
import numpy as np
import measured
from fixtures import generate,encode,decode,DR,DV,sha
from bench import save
from transport import trial
from qualify import metrics

def cases():
    for start in (0,64,128,192):
        for amp in (0,.004,.04):
            for mode in (3,1):yield f'mix_{start}_{amp}_{mode}',start,amp,mode

def bank(data,start,amp):
    result=[]
    for j in range(64):
        k=start+j
        clutter=decode(measured.adapt(data[k,0]))
        seed=9100000+k
        v=(2.25 if start%128 else -2.25)*DV
        truth=[(30*DR+.05*j*v,v,amp,.2*j)] if amp else []
        raw,_=generate(truth,seed,.001)
        raw,clips=encode(decode(raw)+.15*clutter)
        assert not clips
        result.append((raw,dict(truth=truth,seed=seed,background=measured.SHA,rx=0,source_index=k)))
    return result

def audit(read=None):
    data=measured.read()
    results={}
    for name,start,amp,mode in cases():
        f=bank(data,start,amp)
        ev,s,_=read(name) if read else trial(name,f,mode=mode)
        inp=json.loads((Path('evidence/runs')/name/'inputs.json').read_text())
        assert s['completed']==64 and not s['scheduled_late'] and not s['telemetry_lost'] and inp['flags']==16*mode
        for (raw,ref),row in zip(f,inp['frames'],strict=True):
            assert row['sha256']==sha(raw) and row['source_index']==ref['source_index']
            assert json.dumps(row['truth'])==json.dumps(ref['truth'])
        results[name]=metrics([e for e in ev if e['type']==2],inp['frames'])
    groups={}
    for name,start,amp,mode in cases():
        totals=groups.setdefault(f'{amp}_{mode}',{})
        for k in ('frames','targets','matched_tracks','peak_hits','false_tracks','false_frames','swaps','coasts','mitigated'):
            totals[k]=totals.get(k,0)+results[name][k]
    for label in ('0.004_1','0.04_1'):
        assert groups[label]['matched_tracks']>=245 and groups[label]['swaps']==0
    report=dict(groups=groups,runs=results)
    if read:assert report==json.loads(Path('evidence/hybrid.json').read_text())
    else:
        save('evidence/hybrid.json',report)
        print(groups)
if __name__=='__main__':audit()
