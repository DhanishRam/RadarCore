"""Render engineering plots from raw UART, without plotting dependencies."""
import json,math
import numpy as np
from pathlib import Path as P
from transport import decode as telemetry
from fixtures import decode,DR,DV,WINDOW_R,map_numpy
from scenes import pair
blue='#007098';red='#c24825'

def render():
    a=['<svg width="1200" height="810" viewBox="0 0 1200 810" xmlns="http://www.w3.org/2000/svg" font-family="Helvetica,Arial,sans-serif"><rect width="100%" height="100%" fill="#f5f7f9"/>']
    def label(x,y,s,size=14,c='#172e45',bold=400,anchor='start'):
        a.append(f'<text x="{x}" y="{y}" fill="{c}" font-size="{size}" font-weight="{bold}" text-anchor="{anchor}">{s}</text>')
    label(40,45,'RadarCore   /   From receiver samples to detection',28,bold=700)
    label(40,74,'Measured on the emulated Cortex-M4   •   128 samples per chirp   /   32 chirps per frame   /   coherent Hann gain 0.25',17)
    def axes(col,row,title,unit,legend,xlim,ylim,series):
        x=86+575*col;y=170+340*row;w=485;h=197
        label(x-40,y-48,title,19,bold=700)
        for k,(s,c) in enumerate(legend):label(x-40+k*200,y-25,s,15,c)
        def px(t):return x+w*(t-xlim[0])/(xlim[1]-xlim[0])
        def py(t):return y+h-h*(t-ylim[0])/(ylim[1]-ylim[0])
        for j in range(5):
            v=ylim[0]+(ylim[1]-ylim[0])*j/4
            a.append(f'<path d="M{x} {py(v)}h{w}" stroke="#ccd8e0"/>')
            label(x-8,py(v)+5,f'{v:.3g}',anchor='end')
            t=xlim[0]+(xlim[1]-xlim[0])*j/4
            label(px(t),y+h+20,f'{t:.3g}',anchor='middle')
        label(x+w/2,y+h+44,unit,15,anchor='middle')
        for xx,yy,c,dots in series:
            pts=[(px(t),py(v)) for t,v in zip(xx,yy)]
            path=' '.join(f'{u:.1f},{v:.1f}' for u,v in pts)
            a.append(f'<polyline points="{path}" fill="none" stroke="{c}" stroke-width="2"/>')
            if dots:
                for u,v in pts:a.append(f'<circle cx="{u}" cy="{v}" r="3.5" fill="{c}"/>')
    raw,_=pair(0)
    first=decode(raw)[:128]
    axes(0,0,'01   Receiver amplitude','Time (µs)  •  chirp 1 of frame 1',[('In-phase',blue),('Quadrature',red)],(0,128),(-.8,.8),
         [(range(128),first.real,blue,False),(range(128),first.imag,red,False)])
    _,_,maps=telemetry(P('evidence/runs/demo_scene/uart.log').read_text())
    power=np.frombuffer(maps['M'][0],dtype='<u4').reshape(64,32)/32768**2
    ref=abs(map_numpy(raw))**2
    def db(z):return 10*np.log10(np.maximum(1.e-10,z))
    r=np.arange(64)*DR
    axes(1,0,'02   Range spectrum (dBFS)','Range (m)  •  maximum over Doppler',[('NumPy',red),('Arm Q15',blue)],(0,64),(-90,-10),
        [(r,db(ref.max(axis=1)),red,False),(r,db(power.max(axis=1)),blue,True)])
    dsp=json.loads(P('evidence/dsp.json').read_text())['rows']
    levels=list(range(-60,-5,6))+[-3,0]
    errs=[dsp[str(k)]['db'] for k in levels]
    lim=math.ceil(max(abs(t) for t in errs)*2)/2
    axes(0,1,'03   Peak power error (dB)','Input amplitude (dBFS)  •  single tone',[('Arm relative to NumPy',red)],(-60,0),(-lim,lim),
         [(levels,errs,red,True)])
    sweep=json.loads(P('evidence/detection.json').read_text())['sweep'][:9]
    axes(1,1,'04   Detection probability','Input SNR (dB)  •  50 seeds per setting',[('Within one bin per axis',blue)],(-30,10),(0,1),
         [([s['value'] for s in sweep],[s['all_detected']/50 for s in sweep],blue,True)])
    label(45,790,'Synthetic complex baseband   /   Signed velocity   /   The separate scene view overlays truth, peaks and confirmed tracks.',15)
    P('evidence/measurements.svg').write_text(''.join(a)+'</svg>')
if __name__=='__main__':render()
