"""Run an untimed, full-map capture, followed by independent timed fault trials."""
import sys,json
from pathlib import Path
from fixtures import sha
from replay import match
from scenes import frame
import numpy as np
from scenes import pair,DR,DV
from transport import trial,save

def paired_frame(k):
    v=-3*DV
    return frame([(38*DR+k*.05*v,v,.25,.35*k)],4900000+k,.25/np.sqrt(10),17 if 6<=k<30 else 0)

def capture(side,frames):
    ev,s,m=trial('compare_'+side,frames,flags=1,mode=int(side=='after'))
    assert s['completed']==40
    sequence=[]
    for (raw,meta),row,p in zip(frames,[r for r in ev if r['type']==2],m['M'],strict=True):
        truth=[point[:2] for point in meta['truth']]
        sequence.append(dict(id=row['id'],ms=row['tick'],power=np.frombuffer(p,dtype='<u4').reshape(64,32).tolist(),
            truth=truth,peaks=[[c//32*DR,(c%32-16)*DV] for c,_ in row['peaks']],tracks=row['tracks'],raw=row['line'],
            digest=sha(raw),latency_us=row['latency_us'],os=row['detector_mode'],mitigated=row['mitigation'],
            interference=bool(meta['burst']),false_tracks=match(truth,row['tracks'],DR,DV).count(None)))
    return sequence

def demo():
    print('LIVE • QEMU starting. Ctrl+C stops this capture.',flush=True)
    frames=[pair(k) for k in range(40)]
    events,stats,maps=trial('demo_scene',frames,flags=1)
    assert stats['completed']==40
    timeline=[]
    for k,(ev,power) in enumerate(zip([e for e in events if e['type']==2],maps['M'],strict=True)):
        timeline.append(dict(id=ev['id'],ms=ev['tick'],power=np.frombuffer(power,dtype='<u4').reshape(64,32).tolist(),
                   truth=[t[:2] for t in frames[k][1]['truth']],peaks=[[cell//32*DR,(cell%32-16)*DV] for cell,_ in ev['peaks']],
                   tracks=ev['tracks'],raw=ev['line']))
    faults={}
    for key,options in [('truncated',dict(fault='truncated')),('overload',dict(delay=120)),('stall',dict(delay=200))]:
        print('LIVE • QEMU',key,flush=True)
        ev,s,_=trial('demo_'+key,frames[:10],**options)
        faults[key]=[dict(ms=e['end'],event=e['event'],raw=e['line'],**{k:e[k] for k in
                     ('gen','valid','rejected','dropped','cancelled','watchdogs')}) for e in ev]
        for e in ev:
            if e['type']>=3:print('%4d ms  %-18s'%(e['end'],e['event']),e['line'])
    assert any(e['event']=='Watchdog' for e in faults['stall'])
    inputs=[paired_frame(k) for k in range(40)]
    comparison=dict(before=capture('before',inputs),after=capture('after',inputs),
            ram=json.loads(Path('evidence/build/manifest.json').read_text())['ram'],baseline_ram=84272,
            description='One approaching target. A tone contaminates the first seventeen chirps of frames 7–30. Both modes process identical Q15 samples.')
    counts=[sum(f['false_tracks'] for f in comparison[side]) for side in ('before','after')]
    print('Paired unmatched track observations',counts)
    assert counts[0]>0 and counts[1]<=.1*counts[0]
    save('evidence/demo.json',dict(dr=DR,dv=DV,frames=timeline,faults=faults,comparison=comparison))
    print('FINISHED • QEMU exited. Replay is a local recording.')
if __name__=='__main__':
    try:demo()
    except BaseException:
        print('DISCONNECTED • capture incomplete',file=sys.stderr)
        raise
