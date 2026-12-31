"""Replay the 116 v2 audit banks and stress the firmware on additional inputs.
The original scene generator and exhaustive association counter are preserved.
"""
import numpy as np,json
from itertools import product
from fixtures import DR,DV,encode,decode,generate,sha
from transport import trial
from qualify import metrics
def scene(j,k,name):
    seed=6200000+100*j+k
    phase=np.random.default_rng(seed+50000).uniform(-np.pi,np.pi)
    rms=.25/np.sqrt(10)
    v=-3*DV
    truth=[(40*DR+.05*k*v,v,.25,phase)]
    if name.startswith('dual'):truth.append((12*DR,0,.25,phase+.7))
    if name.startswith('cross'):
        vel=float(name[5:])*DV
        truth=[(30*DR+vel*.05*(k-20),vel,.25,phase),(30*DR-vel*.05*(k-20),-vel,.25,phase+.7)]
    if name.startswith('step'):
        acc=float(name[4:])
        t=.05*k
        truth=[(32*DR-4*t+acc*t*t/2,-4+acc*t,.25,phase)]
    raw,clips=generate(truth,seed,rms,0)
    z=decode(raw).reshape(32,128)
    if name.startswith('tone') or name.startswith('dual'):
        amp=float(name[4:]);z[:8]+=(amp*np.exp(2j*np.pi*24*np.arange(128)/128))
    if name.startswith('wide'):
        z[:int(name[4:])]+=.4*np.exp(2j*np.pi*24*np.arange(128)/128)
    if name.startswith('sweep'):
        amp=float(name[5:]);t=np.arange(128)/128
        z[10:16]+=amp*np.exp(2j*np.pi*(11*t+17*t*t))
    raw,extra=encode(z)
    return raw,dict(truth=truth,seed=seed,clips=clips+extra)
def independently_match(truth,coords):
    matches=[[-1]+[j for j,(x,y) in enumerate(coords) if abs(x-r)<=DR+1e-10 and abs(y-v)<=DV+1.e-10] for r,v,*_ in truth]
    return max(sum(i!=-1 for i in sol) for sol in product(*matches) if len(set(sol)-{-1})==sum(i!=-1 for i in sol))

from pathlib import Path
from math import sqrt
from bench import save
import build

ORIGINAL='tone0 tone0.4 tone0.3 tone0.25 tone0.20 tone0.15 dual0 dual0.4 wide16 wide17 cross3 cross1.5 cross1 step1 step2 step4 step6 sweep0.58 sweep0.30'.split()
LEGACY='tone0.4 tone0.20 dual0.4 wide17 sweep0.58'.split()
MOTION='step-1 step-2 step-4 step-6 reverse mirror'.split()
BURSTS=(8,16,17,20,24,26,29,32)
FRESH=MOTION+['reflector','faint','faint2','loss']+[f'burst{w}' for w in BURSTS]
SCALES=(.08,.02,.008,.004,.002,.001,.0005,.00025)
# Repeat the original review verbatim, including the same paired seeds.
def cases():
    for label in ORIGINAL+FRESH:
        for mode in ([1,0] if label in LEGACY else [1]):
            for j in range(3):
                yield f'v3_{label}_{j}_{mode}',label,j,dict(mode=mode)
    for i,level in enumerate(SCALES):
        for j in range(5):yield f'v3_noise{i}_{j}','noise',j,dict(mode=1)
    for ms in (95,97,110,120):
        yield f'v3_hold{ms}','hold',0,dict(flags=8,delay=ms)
    for variant in ('','noassert'):
        yield 'v3_assert_'+(variant or 'normal'),'assert',0,dict(flags=1,variant=variant)

def fresh(j,k,label):
    seed=8800000+100*j+k
    rng=np.random.default_rng(seed+50000)
    phi=rng.uniform(-np.pi,np.pi)
    a=.25
    t=.05*k
    v=(-3,2.4,-1.8)[j]*DV
    r=38*DR+t*v
    rms=a/np.sqrt(10)
    if label.startswith('step'):
        acc=float(label[4:])
        v=4+acc*t
        r=32*DR+4*t+.5*acc*t*t
    if label in ('reverse','mirror'):
        sign=1 if label=='reverse' else -1
        v=sign*(-2+4*t-8*max(t-1,0))
        r=32*DR+sign*(-2*t+2*t*t-4*max(t-1,0)**2)
    if label.startswith('faint'):
        rms=.00025 if label=='faint' else .0005
        a=rms*np.sqrt(10)
    if label=='loss' and 15<=k<21:a=0.
    truth=[(r,v,a,phi)]
    if label=='reflector':truth.append((24*DR,0,.4,.3))
    raw,clips=generate(truth,seed,rms,0)
    if label.startswith('burst'):
        w=int(label[5:])
        pos=(0,(32-w)//2,32-w)[j]
        z=decode(raw).reshape(32,128)
        z[pos:pos+w]+=(.4,.34,.46)[j]*np.exp(1j*(2*np.pi*(24,17.5,45)[j]*np.arange(128)/128+.2*j))
        raw,extra=encode(z)
        clips+=extra
    return raw,dict(truth=truth,seed=seed,clips=clips)

def bank(name,label,j):
    if label=='noise':
        level=SCALES[int(name.split('_')[1][-1])]
        seeds=range(7100000+100*j,7100100+100*j)
        return [(generate([],s,level,0)[0],dict(seed=s,truth=[],rms=level)) for s in seeds]
    if label=='hold':return [scene(0,k,'tone0') for k in range(2)]
    if label=='assert':return [scene(1,k,'wide17' if k<10 else 'tone0') for k in range(20)]
    fn=scene if label in ORIGINAL else fresh
    return [fn(j,k,label) for k in range(40)]

def wilson(k,n):
    if not 0<=k<=n or not n:raise ValueError('invalid trial count')
    z=1.959963984540054
    p=k/n
    mid=p+z*z/(2*n)
    radius=z*sqrt((p*(1-p)+z*z/(4*n))/n)
    return [max(0,(mid-radius)/(1+z*z/n)),min(1,(mid+radius)/(1+z*z/n))]

def unconditional(rows,frames):
    # No gating or choice of best estimate. Ambiguous and missing separated.
    g=dict(n=0,missing=0,ambiguous=0,velocity_sse=0.,range_sse=0.,raw_n=0,raw_sse=0.)
    for e,f in zip(rows[1:],frames[1:],strict=True):
        r,v=f['truth'][0][:2]
        if len(e['tracks'])==1:
            a=e['tracks'][0]
            g['n']+=1
            g['velocity_sse']+=(a['v']-v)**2
            g['range_sse']+=(a['r']-r)**2
        elif not e['tracks']:g['missing']+=1
        else:g['ambiguous']+=1
        if e['peaks']:
            g['raw_n']+=1
            g['raw_sse']+=((e['peaks'][0][0]%32-16)*DV-v)**2
    return g

def score(rows,frames,label):
    g=metrics(rows,frames)
    count=[0]*5
    recovered=None
    for i,(e,f) in enumerate(zip(rows,frames,strict=True)):
        coords=[(p['r'],p['v']) for p in e['tracks']]
        pc=[(c//32*DR,(c%32-16)*DV) for c,_ in e['peaks']]
        a=independently_match(f['truth'],coords)
        b=independently_match(f['truth'],pc)
        if label=='loss' and i>=21 and a and recovered is None:recovered=i-21
        for h,x in enumerate([a,b,len(coords)-a,int(len(coords)>a),len(pc)-b]):count[h]+=x
    assert count==[g[x] for x in ('matched_tracks','peak_hits','false_tracks','false_frames','other_peaks')]
    g['degraded']=sum(e['degraded'] for e in rows)
    g['scaled']=sum(e['gain_shift']>0 for e in rows)
    g['clips']=sum(f.get('clips',0) for f in frames)
    if label.startswith('step') or label in MOTION:g.update(unconditional(rows,frames))
    if label=='loss':g['reacquire_frames']=recovered
    return g

def evaluate(results):
    groups={}
    for name,label,j,opts in cases():
        if label in ('assert','hold'):continue
        key=name.split('_')[1] if label=='noise' else label+('_legacy' if not opts['mode'] else '')
        group=groups.setdefault(key,{})
        for k,v in results[name].items():
            if k not in ('rmse','worst_us','reacquire_frames'):
                group[k]=group.get(k,0)+v
        if 'n' in group and group['n']:
            group['velocity_rmse']=sqrt(group['velocity_sse']/group['n'])
            group['range_rmse']=sqrt(group['range_sse']/group['n'])
            group['raw_velocity_rmse']=sqrt(group['raw_sse']/group['raw_n'])
    return groups

def gates(data):
    g=data['groups']
    for k in ('wide16','wide17','reflector','faint','faint2'):
        x=g[k]
        assert x['peak_hits']==x['targets'] and x['matched_tracks']>=.95*x['targets'] and not x['false_frames'],(k,x)
    for k in MOTION+['step1','step2','step4','step6']:
        x=g[k]
        assert x['n']==117 and x['matched_tracks']>=.95*117 and x['velocity_rmse']<x['raw_velocity_rmse'],(k,x)
    for i in range(8):assert g['noise'+str(i)]['false_frames']<5
    assert g['faint']['scaled']==120 and g['burst26']['degraded']>=100
    for key in ('cross1','cross1.5','cross3'):
        assert not g[key]['false_frames'] and g[key]['matched_tracks']>=.95*234
    for w in (8,16,17,20,24):
        b=g['burst'+str(w)]
        assert b['matched_tracks']>=112 and b['false_frames']<5,(w,b)
    for j in range(3):assert data['runs'][f'v3_loss_{j}_1']['reacquire_frames']<=2
    assert data['runs']['v3_hold120']['scheduled_late']==2
    assert data['runs']['v3_hold120']['late']==1

def audit(read,live=False):
    results={}
    for name,label,j,opts in cases():
        source=bank(name,label,j)
        if live:
            ev,s,m=trial(name,source,**opts)
        else:ev,s,m=read(name)
        inp=json.loads((Path('evidence/runs')/name/'inputs.json').read_text())
        frames=inp['frames']
        assert inp['flags']==opts.get('flags',0)+16*opts.get('mode',1)
        assert s['completed']==len(frames) and not s['telemetry_lost'] and not s['noncompletions']
        rows=[e for e in ev if e['type']==2]
        assert len(rows)==len(source)
        for k,((raw,expected),frame,e) in enumerate(zip(source,frames,rows,strict=True),1):
            assert k==e['id']==frame['id'] and sha(raw)==frame['sha256'],(name,k)
            assert all(json.dumps(frame[key])==json.dumps(v) for key,v in expected.items()),(name,k)
        if label=='hold':
            assert inp['delay_ms']==opts['delay']
            results[name]={k:s[k] for k in ('scheduled_late','late','max_scheduled_us')}
            assert [e['scheduled_us'] for e in rows]==[e['tick']*1000+e['latency_us']-i*50000 for i,e in enumerate(rows)]
        else:
            assert not s['scheduled_late']
            if label=='assert':
                state=(frames,m['M'],[(r['peaks'],r['tracks'],r['mitigation']) for r in rows])
                if opts['variant']:assert normal==state and any(r['tracks'] for r in rows)
                else:normal=state
                results[name]={'equal_frames':len(rows)}
            else:results[name]=score(rows,frames,label)
        if live and j==2:print(name,results[name]['matched_tracks'],results[name]['false_frames'],flush=True)
    # Trials share seeds across paired conditions. Never pool correlated
    # frames for a binomial interval or claim precision beyond these draws.
    data=dict(groups=evaluate(results),runs=results)
    if live:save('evidence/regression.json',data)
    else:assert data==json.loads(Path('evidence/regression.json').read_text())
    gates(data)

if __name__=='__main__':
    assert __debug__
    build.make('noassert')
    audit(None,True)
