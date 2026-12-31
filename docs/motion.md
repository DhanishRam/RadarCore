# Motion estimation and its limits

An object with a clear Doppler peak can still leave a poor reported velocity. On the v2 +4 m/s² path, all 120 peaks were observed. Only 33 of 117 estimates after startup stayed within one bin on both axes. Filtering made velocity error larger than the raw observation.

## Model

Each active track stores range, signed radial velocity, acceleration and six independent entries of a symmetric covariance. For a gap of t seconds, prediction advances range by vt + at²/2 and velocity by at. Before this step the acceleration variance grows by 8t. This discrete diffusion model and the initial acceleration variance of 16 are engineering choices in SI units. The tracker checks finite states and nonnegative principal minors. Four slots remain statically allocated. The acceleration and three additional covariance entries cost 16 bytes per slot.

The observation is a quantized cell centre. The uniform quantization model gives variance Δ²/12 for each axis. Association retains the more permissive one-bin variance and deterministic tie breaks. Correction uses the smaller variance. For +4 m/s², the raw residual RMS was 0.281 m/s versus 0.282 m/s predicted by Δv/√12. This agreement is specific to the simulated bin sampling. It does not establish a universal radar noise model.

The modular timestamp difference must be positive and below 2³¹ microseconds. Gaps exceeding 200,000 µs expire the active slots before propagation. Reacquisition starts unconfirmed and retains the next ID counter. A 20-second gap previously made a stationary update fail through floating-point cancellation. Unit tests cover the exact boundary, one microsecond over it, 20 s, 60 s and the largest accepted delta with and without rollover. Rejected transport frames and coasting remain distinct.

## Evidence

- `tests/test_motion.py` feeds quantized detections to production C, compares the legacy velocity model with acceleration-aware correction, and checks crossing, coasting, reinitialization and reversal.
- `tests/motion.c` checks 10,000 stationary updates. Fused host arithmetic can leave residuals of order 10⁻⁸ m/s. The speed tolerance is 10⁻⁶ m/s and the covariance diagonals must stay positive.
- `tools/regression.py` drives whole frames through QEMU. Motion RMS uses all post-startup frames having exactly one output, including out-of-gate values. Missing and ambiguous frames are counted separately. The acceptance gate requires 117 single-output observations per case and at least 95% within one bin.
- The separate six-frame outage removes the signal at frames 16 through 21. The counter records the number of updates from return until a matched estimate. A zero would mean immediate recovery. The track is allowed to acquire a new identity after expiry.

The model is radial and assumes constant speed within each acquired frame. It lacks angle, ego-motion compensation and explicit multipath modelling. Greedy association can swap closely spaced targets and short coasts can hide missed measurements. The [measurements](results.md) therefore list peak hits separately from track matches.

## Independent variable-rate check

After fixing the model parameters I compared both C paths on 128 additional trajectories. Intervals range from 40 through 60 ms, with off-grid starting range and velocity, uniform constant acceleration in ±6 m/s² and 40 updates each. Ranges are in metres and speeds in m/s. The harness assigns a single ideal cell without clutter at each timestamp. It therefore measures the filter in isolation.

| Model | One reported track in gate / 4,992 | Multiple reports | ID changes between single reports | Range RMSE | Speed RMSE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raw quantized observations | 4,992 | 0 | N/A | 0.291 | 0.281 |
| Legacy | 2,884 | 23 | 11 | 0.249 | 1.097 |
| Acceleration state | 4,992 | 0 | 0 | 0.138 | 0.186 |

These are supplemental host observations. They are not part of the sealed QEMU campaign count. Both trackers produced at least one report on every eligible update. Multiple reports count against the match rate. Their errors are omitted from the single-estimate legacy RMS. The fixed one-bin gate applies independently on both axes. The raw row is a bound imposed by the generator.

Run this experiment from the root with NumPy available.

```sh
mkdir -p build
clang -std=c11 -O2 -Ifirmware tests/motion.c firmware/tracking/kalman.c firmware/dsp/cfar.c -o build/paths
PYTHONPATH=tools python3 -B - <<'PYTHON'
import numpy as np,subprocess
from fixtures import DR,DV
from pathlib import Path
import json
def run():
    rng=np.random.default_rng(19472)
    summary={}
    for model in ('legacy','auto'):
        summary[model]=dict(outputs=0,matches=0,extra=0,missing=0,changed_id=0,frames=0,errors=[],residuals=[])
    for seq in range(128):
        times=np.r_[0,np.cumsum(rng.integers(40000,60001,size=39))]
        t=times/1e6
        r,v,a=rng.uniform([28, -2,-6],[34,2,6])
        truth=np.column_stack((r+v*t+a*t*t/2,v+a*t))
        cells=np.rint(truth/[DR,DV]).astype(int)
        target=cells[:,0]*32+cells[:,1]+16
        assert all((target>=128)&(target<1920))
        data=''.join(f'{ts} 1 {c}\n' for ts,c in zip(times,target))
        for mode,s in summary.items():
            p=subprocess.run(['build/paths',mode],input=data,capture_output=True,text=True,check=True)
            rows=p.stdout.splitlines()
            assert len(rows)==40 and not rows[0]
            s['residuals'].extend((cells[1:]*[DR,DV]-truth[1:]).tolist())
            last=None
            for line,y in zip(rows[1:],truth[1:]):
                s['frames']+=1
                fields=line.split()
                if len(fields)==0:s['missing']+=1;continue
                if len(fields)!=4:s['extra']+=1;continue
                if last!=None and fields[0]!=last:s['changed_id']+=1
                last=fields[0]
                diff=np.array(fields[1:3],float)-y
                s['outputs']+=1
                s['matches']+=int(np.all(abs(diff)<=[DR,DV]))
                s['errors'].append(diff.tolist())
    for s in summary.values():
        for k in ('errors','residuals'):
            data=s.pop(k)
            s[k+'_rms']=np.sqrt(np.mean(np.square(data),axis=0)).tolist()
    print(summary)
    Path('build/unseen.json').write_text(json.dumps(summary,indent=2))
if __name__=='__main__':run()
PYTHON
```
