"""Paired firmware experiments. Scene metadata goes to the scorer only."""
import numpy as np
from fixtures import DR,DV,decode,encode
from scenes import frame
from transport import trial,save
from replay import match

# SNR holds use independent draws, scenario comparisons are paired by frame.
NOISE=10000
BATCH=100
SCENES=('tone','chirp','impulse','clipped','neighbour','bias','imbalance','crossing','outage','fade','clean','weak')
MODES=('legacy','auto','ordered','ca','blank')
def cases():
    for name in SCENES:
        for m in range(5):yield name+'_'+MODES[m]
    yield 'continuous'
    for j in range(5):yield 'positive_%02d'%j
    for j in range(NOISE//BATCH):yield 'holdout_%03d'%j

def scenario(name,i):
    seed=2900000+100*SCENES.index(name)+i
    rng=np.random.default_rng(seed)
    a=.25
    v=-3*DV
    r=40*DR+.05*i*v
    phase=rng.uniform(-np.pi,np.pi)
    if name=='weak':a=.012
    if name=='fade' and 10<=i<24:a=.014
    if name=='clipped':a=1.35
    if name=='outage' and 15<=i<=17:a=0.
    targets=[(r,v,a,phase)]
    if name=='neighbour':targets.append((r+3*DR,v,.035,phase+.7))
    if name=='crossing':targets.append((40*DR+(.05*i-2)*(-v),-v,.22,phase+.45))
    raw,meta=frame(targets,seed,.25/np.sqrt(10),8 if name=='tone' else 0)
    z=decode(raw).reshape(32,128)
    # Disturbance on finite chirp intervals and independent impulsive samples.
    if name=='chirp':
        t=np.arange(128)/128
        z[10:16]+=.58*np.exp(2j*np.pi*(11*t+17*t*t))
    if name=='impulse':
        z.ravel()[rng.choice(z.size,64,replace=False)]+=1.4*np.exp(2j*np.pi*rng.random(64))
    if name=='bias':z+=.24-.08j
    if name=='imbalance':z=z.real+1j*(.8*z.imag+.12*z.real)
    raw,extra=encode(z)
    meta['clipping']+=extra
    return raw,meta

def loop(i):
    t=2*np.pi*i/100
    # 5 s sinusoid. Velocity is dR/dt. Repeat input bytes, keep state and clocks.
    return frame([(12.,0.,.25,.33),(36+1.1*np.sin(t),1.1*2*np.pi/5*np.cos(t),.25,.2*i)],1100000+i,.079)

def metrics(events,meta):
    totals=dict(frames=len(events),false_frames=0,false_tracks=0,matched_tracks=0,coasts=0,
                peak_hits=0,missed=0,other_peaks=0,targets=0,swaps=0,os=0,mitigated=0,
                latency_sum_us=0,worst_us=0)
    previous={};ghosts=set();errors=[]
    for e,f in zip(events,meta,strict=True):
        truth=[t[:2] for t in f['truth']]
        tracks=e['tracks']
        a=match(truth,tracks,DR,DV)
        totals['false_frames']+=int(None in a)
        totals['false_tracks']+=a.count(None)
        totals['matched_tracks']+=len(a)-a.count(None)
        totals['targets']+=len(truth)
        for j,t in zip(a,tracks):
            totals['coasts']+=int(t['miss']>0)
            if j is None:ghosts.add(t['id']);continue
            if j in previous:totals['swaps']+=int(previous[j]!=t['id'])
            previous[j]=t['id']
            errors.append([t['r']-truth[j][0],t['v']-truth[j][1]])
        # Enumerate assignments per truth (at most two) instead of 3^16 peak assignments.
        coords=[[c//32*DR,(c%32-16)*DV] for c,p in e['peaks']]
        hits=len(truth)-match(coords,[dict(r=r,v=v) for r,v in truth],DR,DV).count(None)
        totals['peak_hits']+=hits
        totals['missed']+=len(truth)-hits
        totals['other_peaks']+=len(coords)-hits
        totals['os']+=e['detector_mode']
        totals['mitigated']+=e['mitigation']
        totals['latency_sum_us']+=e['latency_us']
        totals['worst_us']=max(totals['worst_us'],e['latency_us'])
    totals['unmatched_ids']=len(ghosts)
    totals['rmse']=np.sqrt(np.mean(np.square(errors),axis=0)).tolist() if errors else []
    return totals

def experiment(name,frames,mode=1,n=None):
    e,s,_=trial(name,frames,mode=mode,n=n)
    assert s['completed']==(n or len(frames)) and not s['late'] and not s['scheduled_late'] and not s['telemetry_lost']
    return metrics([t for t in e if t['type']==2],[frames[i%len(frames)][1] for i in range(s['completed'])])

def evaluate(rows):
    noise=[rows['holdout_%03d'%j] for j in range(NOISE//BATCH)]
    false=sum(x['false_frames'] for x in noise)
    hits=sum(rows['positive_%02d'%j]['peak_hits'] for j in range(5))
    results={}
    for mode in MODES:
        group=[rows[x+'_'+mode] for x in SCENES[:3]]
        results[mode]={k:sum(x[k] for x in group) for k in ('targets','peak_hits','false_tracks','false_frames','matched_tracks','mitigated','latency_sum_us')}
    from regression import wilson
    before=results['legacy']['false_tracks']
    contaminated=sum(x['false_frames']>0 for x in noise)
    return dict(positive_wilson95=wilson(hits,500),noise_banks=len(noise),
                banks_with_unmatched_tracks=contaminated,
                noise_bank_wilson95=wilson(contaminated,len(noise)),noise_frames=NOISE,noise_false_frames=false,noise_false_tracks=sum(x['false_tracks'] for x in noise),
                hits=hits,total=500,interference=results,reduction=1-results['auto']['false_tracks']/before if before else None,
                continuous=rows['continuous'])

def gates(s):
    c=s['continuous']
    assert s['noise_false_frames']<NOISE*.01 and s['hits']>=490
    assert c['frames']==1000 and c['swaps']==0 and c['matched_tracks']>=1998 and not c['false_tracks'],c
    assert s['reduction']>=.90 and s['interference']['auto']['peak_hits']>=118,s['interference']

def run():
    rows={}
    for x in SCENES:
        frames=[scenario(x,i) for i in range(40)]
        for m,mode in enumerate(MODES):rows[x+'_'+mode]=experiment(x+'_'+mode,frames,m)
        print(x,[(z['peak_hits'],z['false_tracks'],z['matched_tracks']) for z in list(rows.values())[-5:]],flush=True)
    rows['continuous']=experiment('continuous',[loop(i) for i in range(100)],n=1000)
    print('continuous',rows['continuous'],flush=True)
    for j in range(5):
        name='positive_%02d'%j
        frames=[]
        for i in range(BATCH):
            seed=3500000+100*j+i
            g=np.random.default_rng(seed+20000)
            frames.append(frame([(int(g.integers(8,56))*DR,int(g.integers(-12,13))*DV,.25,g.uniform(-np.pi,np.pi))],seed,.25/np.sqrt(10)))
        rows[name]=experiment(name,frames)
    for j in range(NOISE//BATCH):
        name='holdout_%03d'%j
        rows[name]=experiment(name,[frame([],4000000+BATCH*j+i,.08) for i in range(BATCH)])
        if j%10==9:print(name,flush=True)
    summary=evaluate(rows)
    print(summary,flush=True)
    save('evidence/qualification.json',dict(summary=summary,runs=rows))
    gates(summary)
if __name__=='__main__':run()
