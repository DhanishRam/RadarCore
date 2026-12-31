"""Run the production CFAR C module on independent labelled RD maps."""
import numpy as np
import json,subprocess,sys
from pathlib import Path
from itertools import product
from bench import save
from build import digest

DATA=Path('examples/carrada.npz')
SHA='7895f95fb9eee82ab06347509d3ca43577fa1d2a4a8a292e089f26ea8310e460'
def load():
    if digest(DATA)!=SHA:raise ValueError('changed RD input')
    with np.load(DATA,allow_pickle=False) as source:
        x=source['rd']/100.
        labels=[[(float(r),float(d),float(h),float(w)) for c,d,r,w,h in f if c>=0] for f in source['labels']]
        ids,seq=source['frame_id'],source['seq']
    assert set(seq[:100]).isdisjoint(seq[100:]) and len(set(seq))==2
    return x,labels,ids,seq

def adapt(db,calibrated):
    if not np.isfinite(db).all() or abs(db).max()>200:raise ValueError("invalid power map")
    if calibrated:
        # Stored per-cell clutter floor from the calibration recording only.
        db=db-np.median(db[:100],axis=0)
    p=np.maximum(0,10**(db/10)-1)
    scale=1.e9/np.maximum(1,p.max(axis=(1,2),keepdims=True))
    return np.rint(scale*p).astype('=u4')

def hits(labels,points):
    # A peak represents a pooled cell. Its centre must be inside the
    # annotation expanded by half a pooled bin on each axis.
    def eligible(label,point):
        r,d,h,w=label
        dr,dd=abs(r-point[0]),abs(d-point[1])
        return dr<=h/2+2 and min(dd,64-dd)<=w/2+1
    choices=[[-1]+[i for i,p in enumerate(points) if eligible(label,p)] for label in labels]
    return max(sum(i>=0 for i in a) for a in product(*choices)
               if len(set(a)-{-1})==sum(i>=0 for i in a))

def metrics(rows,labels,limit):
    count=miss=extra=0
    for boxes,row in zip(labels,rows,strict=True):
        cells=[(4*(p//32)+1.5,2*(p%32)+.5) for p,power,confidence in row[:limit]]
        n=hits(boxes,cells)
        count+=n
        extra+=len(cells)-n
        miss+=len(boxes)-n
    return dict(matched=count,unmatched=extra,missed=miss,precision=count/max(1,count+extra),
                recall=count/(count+miss),frames=len(rows))

def select(rows,labels):
    # Choose a relative peak cut by calibration micro-F1 only. Ties use
    # the stricter threshold. No information about held-out box counts.
    def filter_by(ratio):
        return [[p for p in row if p[1]*ratio>=row[0][1]] for row in rows]
    def objective(ratio):
        a=metrics(filter_by(ratio)[:100],labels[:100],16)
        return 2*a['matched']/(2*a['matched']+a['missed']+a['unmatched'])
    ratio=max((1,2,4,8,16,32,64,128,256),key=objective)
    return ratio,filter_by(ratio)

def evaluate(runs):
    x,labels,ids,seq=load()
    assert set(runs)=={'legacy','auto','calibrated'}
    report={}
    for variant,rows in runs.items():
        assert len(rows)==len(labels)==193 and all(len(r)<=16 for r in rows)
        assert all(128<=c<1920 and p>0 and 0<=v<=255 for r in rows for c,p,v in r)
        report[variant]={}
        ratio,selected=select(rows,labels)
        for name,s in [('calibration',slice(100)),('test',slice(100,None))]:
            report[variant][name]={k:metrics(rows[s],labels[s],n) for k,n in [('top1',1),('top2',2),('all',16)]}
            report[variant][name]['selected']=dict(metrics(selected[s],labels[s],16),ratio=ratio)
            report[variant][name]['sequence']=str(seq[s][0])
        assert report[variant]['test']['all']['matched']+report[variant]['test']['all']['missed']==115
    return dict(summary=report,runs=runs,source=SHA,frame_ids=ids.tolist())

def run():
    x,*_=load()
    exe=Path('build/field_cfar')
    exe.parent.mkdir(exist_ok=True)
    subprocess.run(['clang','-std=c11','-O2','-Wall','-Wextra','-Werror','-Ifirmware',
                    'tests/field.c','firmware/dsp/cfar.c','-o',exe],check=True)
    runs={}
    for variant in ('legacy','auto','calibrated'):
        data=adapt(x,variant=='calibrated')
        raw=subprocess.run([exe,'0' if variant=='legacy' else '1'],input=data.tobytes(),
                           check=True,stdout=subprocess.PIPE).stdout
        rows=[]
        for line in raw.splitlines():
            n,*a=map(int,line.split())
            assert len(a)==3*n
            rows.append([a[i:i+3] for i in range(0,len(a),3)])
        runs[variant]=rows
    report=evaluate(runs)
    save('evidence/field.json',report)
    for name,v in report['summary'].items():print(name,v['test'])

if __name__=='__main__':run()
