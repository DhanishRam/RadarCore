import sys,unittest,struct
from pathlib import Path as P
sys.path.insert(0,'tools')
import numpy as np
from fixtures import DR,DV,map_numpy,decode,WINDOW_R
from scenes import frame
from transport import trial
from bench import save
import build

def dominant(p):
    if p.shape!=(64,32) or not p.any():raise ValueError('missing map')
    r,c=np.unravel_index(p.argmax(),p.shape)
    return int(r),int(c)-16

def agree(p,expected):
    actual=dominant(p)
    if actual!=expected:raise AssertionError(f'{actual} != {expected}')

class Dsp(unittest.TestCase):
    def test_negative_velocity(self):
        raw,_=frame([(35*DR,-4*DV,.5,0)])
        z=abs(map_numpy(raw))
        agree(z,(35,-4))
        with self.assertRaises(AssertionError):agree(z,(35,4))
    def test_zero(self):
        with self.assertRaises(ValueError):dominant(np.zeros((64,32)))

def trace(b,shape):
    x=np.frombuffer(b,dtype='<i2').reshape(*shape,2).astype('int64')
    return x[...,0]+1j*x[...,1]

def campaign():
    imp=bytearray(16384)
    struct.pack_into('<hh',imp,4*(16*128+64),32767,0)
    cases={'silence':frame([]),'impulse':(bytes(imp),dict(seed=0,clipping=0,truth=[],impulse=[16,64,32767])),
           'stationary':frame([(12*DR,0,.5,0)]),'approach':frame([(35*DR,-4*DV,.5,0)]),
           'recede':frame([(35*DR,4*DV,.5,0)]),'offbin':frame([(19.35*DR,-5.4*DV,.5,1.2)]),
           'clip':frame([(26*DR,6*DV,1.5,.1)]),'pair':frame([(12*DR,0,.25,0),(35*DR,-4*DV,.4,.4)])}
    for level in (-60,-54,-48,-42,-36,-30,-24,-18,-12,-6,-3,0):
        cases[str(level)]=frame([(35*DR,4*DV,10**(level/20),.25)])
    build.make('trace')
    events,s,m=trial('dsp',list(cases.values()),flags=3,mode=3,variant='trace')
    assert s['completed']==len(cases)
    rows={};errors=[]
    for (name,(raw,meta)),p,r,z,ev in zip(cases.items(),m['M'],m['R'],m['D'],[e for e in events if e['type']==2],strict=True):
        power=np.frombuffer(p,dtype='<u4').reshape(64,32)
        rd=trace(z,(64,32))
        arm_r=trace(r,(32,64))
        assert np.array_equal(power,rd.real**2+rd.imag**2) and power.max()<=2**31
        ref_r=np.fft.fft(decode(raw).reshape(32,128)*WINDOW_R,axis=1)[:,:64]/128
        ref=map_numpy(raw);gold=abs(ref)**2
        observed=power.astype(float)/32768**2
        if name=='silence':assert not power.any() and not gold.any()
        if name=='impulse':
            assert 253<=abs(arm_r).max()<=257 and 5<=abs(rd).max()<=11
        if name in ('stationary','approach','recede','pair','offbin','clip'):agree(power,dominant(gold))
        if name=='pair':assert {12*32+16,35*32+12}.issubset({v[0] for v in ev['peaks']})
        if name=='clip':assert ev['rails']>0 and meta['clipping']>0
        db=float(10*np.log10(observed.max()/gold.max())) if gold.max() and observed.max() else None
        if name in ('stationary','approach','recede'):
            assert abs(db)<=1
            errors.append(abs(db))
        rows[name]=dict(peak=dominant(power) if power.any() else None,db=db,clipping=meta['clipping'],rails=ev['rails'],
                range_peak_counts=float(abs(arm_r).max()),rd_peak_counts=float(abs(rd).max()),
                range_max_error=float(abs(arm_r/32768-ref_r).max()),map_max_error=float(abs(rd/32768-ref).max()),
                power_max_error=float(abs(observed-gold).max()),arm_peak=float(observed.max()),ref_peak=float(gold.max()))
    build.make('flip')
    _,_,bad=trial('flip',[cases['approach']],variant='flip',flags=1,mode=3)
    wrong=np.frombuffer(bad['M'][0],dtype='<u4').reshape(64,32)
    try: agree(wrong,(35,-4))
    except AssertionError:assert dominant(wrong)==(35,4)
    else:raise AssertionError('sign control survived')
    save('evidence/dsp.json',dict(rows=rows,worst_clean_db=max(errors),mutant=dominant(wrong)))
    print('Q15 worst clean error in dB',max(errors),'sign control caught',dominant(wrong))
if __name__=='__main__':campaign()
