"""Target campaign with a separate floating-point CFAR calculation."""
import sys,unittest,itertools
sys.path.insert(0,'tools')
from pathlib import Path as P
import numpy as np
from fixtures import DR,DV,map_numpy
from transport import trial,save
from scenes import pair,frame,signal,setting,settings

def oracle(raw):
    power=abs(map_numpy(raw))**2
    grid=np.pad(power,((0,0),(4,4)),mode='wrap')
    w=np.lib.stride_tricks.sliding_window_view(grid,(9,9))
    train=w.sum(axis=(-2,-1))-w[:,:,2:7,2:7].sum(axis=(-2,-1))
    return int(np.count_nonzero(power[4:-4]>(.001**(-1/56)-1)*train))

def coordinates(cell):return (cell//32*DR,(cell%32-16)*DV)
def assignment(truth,coords):
    # Maximize eligible matches, then minimize their joint squared bin error.
    costs=[]
    for r,v,*_ in truth:
        options={-1:0}
        for j,(a,b) in enumerate(coords):
            x,y=(a-r)/DR,(b-v)/DV
            if max(abs(x),abs(y))<=1+1.e-12:options[j]=x*x+y*y
        costs.append(options)
    valid=(a for a in itertools.product(*costs) if len(set(a)-{-1})==len(a)-a.count(-1))
    return min(valid,key=lambda a:(a.count(-1),sum(c[j] for c,j in zip(costs,a))))

class Detection(unittest.TestCase):
    def test_no_double_assignment(self):
        self.assertEqual(assignment([(12,0),(12.7,0)],[(12.6,0)]),(-1,0))
        self.assertEqual(assignment([(12,0),(12.7,0)],[(12.6,0),(12.1,0)]),(1,0))
    def test_outside_gate(self):
        self.assertEqual(assignment([(0,0)],[(DR*1.01,0)]),(-1,))
        self.assertEqual(oracle(bytes(16384)),0)

def evaluate(name,frames):
    rows=[]
    e,s,_=trial(name,frames)
    assert s['completed']==len(frames)
    for (raw,meta),ev in zip(frames,[r for r in e if r['type']==2],strict=True):
        truth=meta['truth']
        peaks=[coordinates(c) for c,p in ev['peaks']]
        ids=assignment(truth,peaks)
        matched=sum(j>=0 for j in ids)
        details=[]
        for j,(r,v) in enumerate(peaks):
            nearest=min(range(len(truth)),key=lambda i:((r-truth[i][0])/DR)**2+((v-truth[i][1])/DV)**2,default=None)
            idx=ids.index(j) if j in ids else nearest
            err=[abs(r-truth[idx][0]),abs(v-truth[idx][1])] if idx!=None else None
            details.append(dict(r=r,v=v,nearest=nearest,assigned=ids.index(j) if j in ids else None,abs_error=err))
        rows.append(dict(id=ev['id'],seed=meta['seed'],matched=matched,missed=len(truth)-matched,
                         false_peaks=len(peaks)-matched,raw=ev['raw'],grouped=ev['grouped'],details=details,
                         clipped=meta['clipping'],oracle=oracle(raw) if not truth else None,assignment=ids))
    save('evidence/runs/'+name+'/matches.json',rows)
    return rows,[r for r in e if r['type']==2]

def track_score(results,frames):
    errors=[[],[]]; ids=[];hits=[0,0];coasts=[0,0]; history=[]
    for k,(r,(_,meta)) in enumerate(zip(results,frames,strict=True)):
        tracks=r['tracks'];truth=meta['truth']
        order=assignment(truth,[(t['r'],t['v']) for t in tracks])
        assert len(tracks)<=2
        if k<2:
            if -1 not in order:
                ids=[tracks[j]['id'] for j in order]
                history.append(dict(frame=k+1,ids=ids))
            continue
        assert -1 not in order and len(tracks)==2,(k,r)
        now=[tracks[j]['id'] for j in order]
        if not ids:ids=now
        assert now==ids and len(set(ids))==2
        history.append(dict(frame=k+1,ids=now))
        observed=[coordinates(t['cell']) if not t['miss'] else (1e5,1e5) for t in tracks]
        measurements=assignment(truth,observed)
        for i,j in enumerate(order):
            t=tracks[j];a,b=truth[i][:2]
            errors[i].append([t['r']-a,t['v']-b])
            hits[i]+=int(measurements[i]==j)
            coasts[i]+=int(t['miss']>0)
    rmse=np.sqrt(np.mean(np.square(errors),axis=1))
    assert np.all(rmse<=[DR,DV]) and min(hits)>=37 and max(coasts)<=1 and all(len(e)==38 for e in errors)
    return dict(ids=ids,confirmed_frame=history[0]['frame'],hits=hits,coasts=coasts,rmse=rmse.tolist(),swaps=0,lost=0,errors=errors)

def rates(counts):
    a=np.array(counts)
    boot=np.random.default_rng(133).choice(a,size=(5000,len(a))).mean(axis=1)/1792
    return dict(exceedances=int(a.sum()),eligible=int(1792*len(a)),rate=float(a.mean()/1792),
                interval=np.percentile(boot,[2.5,97.5]).tolist())
def campaign():
    data={}
    frames=[pair(k) for k in range(40)]
    _,r=evaluate('track',frames)
    data['tracking']=track_score(r,frames)
    print('tracking',data['tracking']['rmse'],flush=True)
    signals=[];noise=[]
    for k in range(4):
        signals.extend(evaluate(f'single{k}',[signal(k*50+i) for i in range(50)])[0])
        noise.extend(evaluate(f'noise{k}',[frame([],30000+k*64+i,.08) for i in range(64)])[0])
    data.update(hits=sum(x['matched'] for x in signals),total=len(signals),clipped=sum(x['clipped'] for x in signals),
                firmware=rates([r['raw'] for r in noise]),numpy=rates([r['oracle'] for r in noise]),
                grouped_noise=sum(r['grouped'] for r in noise),noise_clips=sum(r['clipped'] for r in noise))
    print('signal',data['hits'],'noise',data['firmware'],data['numpy'],flush=True)
    sweep=[]
    for k,(axis,val) in enumerate(settings()):
        seeds=list(range(100000+k*50,100050+k*50))
        frames=[setting(axis,val,i,seed) for i,seed in enumerate(seeds)]
        name=f'{axis}_{val}'
        rows,_=evaluate(name,frames)
        full=sum(x['missed']==0 for x in rows)
        row=dict(axis=axis,value=val,seeds=seeds,all_detected=full,total=len(rows),
                 hits=sum(r['matched'] for r in rows),misses=sum(r['missed'] for r in rows),
                 false_peaks=sum(r['false_peaks'] for r in rows),clipping=sum(r['clipped'] for r in rows),
                 merged_or_one_missing=sum(r['matched']==1 for r in rows) if axis in ('range','velocity') else 0)
        print(name,full,'/50',flush=True);sweep.append(row)
    data['sweep']=sweep
    save('evidence/detection.json',data)
    assert len(noise)==256 and len(sweep)==22 and len(signals)==200
    assert data['hits']>=196 and data['firmware']['rate']<.005
if __name__=='__main__':campaign()
