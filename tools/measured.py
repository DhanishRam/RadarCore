"""Replay real ADC at the fixed Q15 transform boundary. No synthetic labels."""
from pathlib import Path
import json
import numpy as np
from fixtures import encode,decode,sha as digest_bytes
from transport import trial
from bench import save
from build import digest

ROOT=Path('examples')
DATA=ROOT/'receiver.npy'
SHA='c7f8b50d1cd9137987396da097c81b5d6ea76ad7de262af41ee46bc0374a879b'
def adapt(adc):
    a=np.asarray(adc,dtype=np.float64)
    if a.shape!=(8,64) or not np.isfinite(a).all() or a.min()<0 or a.max()>4095:
        raise ValueError('expected an 8 by 64 unsigned ADC frame')
    a=(a-a.mean(axis=1,keepdims=True))/1024.
    raw,clips=encode(np.pad(a,((12,12),(32,32))))
    if clips:raise ValueError('ADC gain would saturate Q15')
    return raw

def matrix(n,bins):
    k=np.arange(n)
    return np.exp(-2j*np.pi*np.outer(bins,k)/n)*np.sin(np.pi*k/n)**2/n
FAST=matrix(128,np.arange(64))
SLOW=matrix(32,np.arange(-16,16))
def compare(raw,arm):
    # Direct complex DFT sums, independent of the FFT implementation in fixtures.
    x=decode(raw).reshape(32,128)
    golden=abs(FAST@x.T@SLOW.T)**2
    test=np.frombuffer(arm,dtype='<u4').reshape(64,32)/32768.**2
    assert np.any(golden) and np.any(test)
    error=float(np.linalg.norm(test-golden)/np.linalg.norm(golden))
    loss=float(10*np.log10(test.max()/golden.max()))
    r,d=np.unravel_index(golden.argmax(),golden.shape)
    i,j=np.unravel_index(test.argmax(),test.shape)
    return dict(relative_error=error,peak_db=loss,ref=[int(r),int(d)-16],
                arm=[int(i),int(j)-16],same_peak=bool(i==r and j==d))

def names():
    for rx in range(3):
        for offset in range(0,256,64):yield f'recorded_{rx}_{offset}',rx,offset

def read():
    if digest(DATA)!=SHA:raise ValueError('recording checksum')
    adc=np.load(DATA,allow_pickle=False)
    cfg=json.loads((ROOT/'receiver.json').read_text())['device_config']['fmcw_single_shape']
    assert adc.shape==(256,3,cfg['num_chirps_per_frame'],cfg['num_samples_per_chirp']) and adc.dtype==np.dtype('<u2')
    return adc

def summarize(rows):
    flat=[r for name,rx,k in names() for r in rows[name]]
    result=dict(sha256=SHA,frames=256,channels=3,maps=len(flat),exact_peak=sum(x['same_peak'] for x in flat),
                max_peak_db=max(abs(x['peak_db']) for x in flat),max_relative_error=max(x['relative_error'] for x in flat),
                median_relative_error=float(np.median([x['relative_error'] for x in flat])))
    return result

def gates(s):
    assert s['maps']==768 and s['exact_peak']>=.95*s['maps'] and s['max_peak_db']<1 and s['max_relative_error']<.10,s

def run():
    adc=read()
    rows={}
    for name,rx,k in names():
        frames=[(adapt(adc[i,rx]),dict(source=SHA,rx=rx,frame=i,source_profile='receiver.json')) for i in range(k,k+64)]
        _,s,record=trial(name,frames,mode=3,flags=1)
        assert s['completed']==64
        rows[name]=[compare(f[0],m) for f,m in zip(frames,record['M'],strict=True)]
    summary=summarize(rows)
    save('evidence/measured.json',dict(summary=summary,runs=rows))
    print('Real ADC DFT comparison',summary)
    gates(summary)
if __name__=='__main__':run()
