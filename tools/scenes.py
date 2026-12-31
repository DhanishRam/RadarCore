"""Scenario definitions in SI units, never linked to the firmware."""
import numpy as np
from fixtures import generate,DR,DV

def frame(targets,seed=0,rms=0.,burst=0):
    raw,clips=generate(targets,seed,rms,burst)
    return raw,dict(seed=seed,rms=rms,truth=targets,burst=burst,clipping=clips)

def pair(k):
    return frame([(12.,0.,.25,.33),(35.-.2*k,-4.,.25,.8+0.4*k)],70000+k,.25/np.sqrt(10))

def signal(k):
    rng=np.random.default_rng(10000+k)
    r=int(rng.integers(8,56));v=int(rng.integers(-12,13))
    return frame([(r*DR,v*DV,.25,float(rng.uniform(-np.pi,np.pi)))],20000+k,.25/np.sqrt(10))

def setting(axis,value,i,seed):
    phi=float(np.random.default_rng(seed+500000).uniform(-np.pi,np.pi))
    targets=[(30*DR,-3*DV,.25,phi)]
    if axis in ('range','velocity'):
        targets.append(((30+(value if axis=='range' else 0))*DR,
                        (-3+(value if axis=='velocity' else 0))*DV,.25,phi+i*2*np.pi/50))
    # Keep noise fixed in the weak-signal sweep so the ADC stays linear.
    rms=.25/np.sqrt(10)
    if axis=='snr': targets=[(30*DR,-3*DV,float(rms*10**(value/20)),phi)]
    return frame(targets,seed,rms,value if axis=='burst' else 0)

def settings():
    for axis,values in [('snr',range(-30,11,5)),('range',range(1,6)),('velocity',range(1,6)),('burst',[0,2,8])]:
        for value in values: yield axis,value
