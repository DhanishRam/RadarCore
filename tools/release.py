"""Audit captured measurements before replacing a distribution. No network access."""
from pathlib import Path as P
import datetime as dt, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile
import bench, build, reference, transport, scenes, replay
sys.path.insert(0,'tests')
from test_boot import check as boot
from test_detection import track_score, rates
from test_faults import CASES,check_trial
import qualify, measured, instructions, regression, field, hybrid

E=P('evidence')
D=P('dist')
PAGE=D/'RadarCore_Replay.html'
CLIP=D/'RadarCore_Demo.gif'
SOURCE_DIRS=['firmware','config','tools','tests','cmake','reference','.github','licenses','examples','docs']
SOURCE_FILES=['Makefile','.gitignore','CMakeLists.txt','deps.lock','README.md','STATUS.md','THIRD_PARTY.md']
def files(path):
    return sorted(p for p in P(path).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='.DS_Store')
def source():
    return [P(f) for f in SOURCE_FILES]+[p for d in SOURCE_DIRS for p in files(d)]
def implementation():
    return [f for f in source() if f.parts[0] not in ('docs','licenses') and f.suffix not in ('.md',) and f.name!='.gitignore']
def load(path):return json.loads(P(path).read_text())
def need(x,msg):
    if not x: raise ValueError(msg)
def index(paths,root=P('.')):
    return {str(p.relative_to(root)):build.digest(p) for p in paths}
def check_files(mapping,root=P('.')):
    for name,digest in mapping.items():
        p=root/name
        need(p.is_file(),'missing '+name)
        need(build.digest(p)==digest,'changed '+name)
def scan(name,raw):
    if re.search(rb'(?:/Users/|/home/)[a-zA-Z0-9_.-]+/|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|gh[pousr]_[a-zA-Z0-9]{30,}|AKIA[A-Z0-9]{16}',raw):
        raise ValueError('private path or credential in '+name)
def stable_receipt(data):
    return {k:v for k,v in data.items() if k!='wall_s'}
def receipts():
    return {str(p):stable_receipt(load(p)) for p in sorted(E.glob('runs/*/run.json'))}
def captured():
    # A rerun may update wall time and UTC. Immutable UART, vectors, derived
    # numbers and source identities remain sealed. Audit volatile fields separately.
    return [p for p in files(E) if p.name not in ('run.json','summary.json','index.json','report.md','host.log','portability.json','batch.log')]+[PAGE]
def check_run(name,elf):
    d=E/'runs'/name
    info=load(d/'run.json')
    log=(d/'uart.log').read_text()
    need((d/'stderr.log').is_file() and 0<info['wall_s'] and 'shift=0,align=off,sleep=off' in info['command'],name+' timing')
    variant={'flip':'flip','broken':'broken','dsp':'trace','transfer_120_wrap':'wrap','v3_assert_noassert':'noassert'}.get(name)
    if variant:
        v=E/'build'/variant
        image=load(v/'manifest.json')
        need(image['sources']==build.sources() and build.digest(v/'radarcore.elf')==image['elf'],name+' image')
        elf=image['elf']
    need(info['elf']==elf,name+' stale ELF')
    if name=='broken':
        need(info['exit'] is None and info['expected_timeout'] and not info['marker'] and 'STATIC 2' in log and 'IRQ ' not in log,'interrupt negative')
        return
    need(info['exit']==0 and info['marker'],name+' exit')
    if name=='smoke':
        boot(log);return
    inp=load(d/'inputs.json')
    need(inp['bank_sha256']==info['bank'] and inp['scenario']==name,name+' bank')
    rows,s,m=transport.decode(log)
    need(log.splitlines()[1]==f"BANK 1 {inp['run']} {len(inp['frames'])} {inp['flags']}",name+' wire header')
    need(s==load(d/'stats.json') and len(inp['frames'])==s['releases'],name+' stats')
    need(rows==[json.loads(l) for l in (d/'events.jsonl').read_text().splitlines()],name+' event mismatch')
    return rows,s,m

def extended(elf):
    meta=lambda name:load(E/'runs'/name/'inputs.json')
    q=load(E/'qualification.json')
    scores={}; hashes=set(); paired={}
    for name in qualify.cases():
        events,stats,_=check_run(name,elf)
        inp=meta(name)
        frames=inp['frames']
        need(not stats['late'] and not stats['scheduled_late'] and not stats['telemetry_lost'] and stats['completed']==len(frames),name+' qualification')
        if name.startswith('holdout_'):
            hashes.update(f['sha256'] for f in frames)
            need(all(not f['truth'] for f in frames),'noise reference')
        if name.rsplit('_',1)[0] in qualify.SCENES:
            scene,mode=name.rsplit('_',1)
            need(inp['flags']==16*qualify.MODES.index(mode),name+' mode')
            need(paired.setdefault(scene,frames)==frames,name+' inputs')
        else:need(inp['flags']==16,name+' default mode')
        scores[name]=qualify.metrics([e for e in events if e['type']==2],frames)
    need(len(hashes)==qualify.NOISE and scores==q['runs'] and qualify.evaluate(scores)==q['summary'],'holdout scores')
    qualify.gates(q['summary'])
    measured_data=load(E/'measured.json')
    adc=measured.read()
    for name,rx,k in measured.names():
        _,stats,m=check_run(name,elf)
        source=meta(name)
        need(stats['completed']==64 and source['flags']==49,name+' ADC')
        for j,(raw_map,f,r) in enumerate(zip(m['M'],source['frames'],measured_data['runs'][name],strict=True)):
            raw=measured.adapt(adc[k+j,rx])
            need(f['sha256']==measured.digest_bytes(raw),name+' ADC provenance')
            test=measured.compare(raw,raw_map)
            for key,value in test.items():
                need(abs(value-r[key])<1e-9 if isinstance(value,float) else value==r[key],name+' ADC DFT')
    measured.gates(measured_data['summary'])
    need(measured.summarize(measured_data['runs'])==measured_data['summary'],'ADC scores')
    for name,mode in instructions.CASES.items():
        _,stats,_=check_run(name,elf)
        need(stats['completed']==40 and meta(name)['frames']==meta('count_auto')['frames'] and meta(name)['flags']==16*mode,'instruction comparison')
    r=instructions.report()
    need(r==load(E/'instructions.json') and r['reduction']>=.25,'instruction reduction')
    regression.audit(lambda name:check_run(name,elf))
    hybrid.audit(lambda name:check_run(name,elf))
    real=load(E/'field.json')
    need(real==field.evaluate(real['runs']),'labelled detection metrics')
    arm=load(E/'arm_analysis.json')
    need(arm['gcc_analyzer']=='PASS' and arm['negative_control']=='null dereference rejected'
         and arm['sources']==sorted(str(f) for f in P('firmware').rglob('*.c')),'Arm analysis')
    quality=load(E/'quality.json')
    need(len(quality['files'])==4 and min(x['percent'] for x in quality['files'].values())>=90 and quality['clang_analyzer']=='PASS','portable coverage')

def audit():
    b=load(E/'build/manifest.json')
    elf=b['elf']
    need(build.digest(E/'build/radarcore.elf')==elf and b['sources']==build.sources(),'firmware changed')
    need(0<b['ram']<72*1024 and (E/'build/radarcore.map').stat().st_size>10000,'linker budget')
    env=load(E/'environment.json')
    need({k:v['revision'] for k,v in env['dependencies'].items()}==load('deps.lock'),'dependencies')
    need(elf in (E/'build/gdb.txt').read_text() and '#0 ' in (E/'build/gdb.txt').read_text() and 'first_receive' in (E/'build/gdb.txt').read_text(),'debug breakpoint')
    reference.check()
    names='smoke broken flip dsp track demo_scene demo_stall demo_overload demo_truncated compare_before compare_after'.split()+list(CASES)
    names+=[f'{s}{i}' for s in ('noise','single') for i in range(4)]+[f'{axis}_{v}' for axis,v in scenes.settings()]
    required=set(names)|set(qualify.cases())|set(instructions.CASES)|{x for x,_,_ in measured.names()}
    required.update(x[0] for x in regression.cases())
    required.update(x[0] for x in hybrid.cases())
    diff=required^{d.name for d in (E/'runs').iterdir() if d.is_dir()}
    need(not diff,'run folder mismatch '+str(diff))
    extended(elf)
    need(len({elf,load(E/'runs/broken/run.json')['elf'],load(E/'runs/flip/run.json')['elf']})==3,'negative ELF reused')
    runs={name:check_run(name,elf) for name in names}
    dsp=load(E/'dsp.json')
    need(dsp['mutant']==[35,4] and dsp['worst_clean_db']<=1 and len(dsp['rows'])==20 and dsp['rows']['silence']['arm_peak']==0,'fixed point')
    d=load(E/'detection.json')
    hits=sum(x['matched'] for i in range(4) for x in load(E/f'runs/single{i}/matches.json'))
    counts=[e['raw'] for i in range(4) for e in runs[f'noise{i}'][0] if e['type']==2]
    need(len(counts)==256 and rates(counts)==d['firmware'] and d['firmware']['rate']<.005,'false alarms')
    need(hits==d['hits'] and hits>=196 and d['total']==200 and len(d['sweep'])==22,'detection')
    for row in d['sweep']:
        key=f"{row['axis']}_{row['value']}"
        matches=load(E/'runs'/key/'matches.json')
        need(len(matches)==50 and row['seeds']==[m['seed'] for m in matches] and runs[key][1]['completed']==50,key)
    tr=[r for r in runs['track'][0] if r['type']==2]
    need(track_score(tr,[scenes.pair(i) for i in range(40)])==d['tracking'],'tracking')
    st=load(E/'stress.json')
    for name in CASES:
        check_trial(name,*runs[name][:2])
        need(all(st[name][k]==v for k,v in runs[name][1].items()),name+' stress')
    for k in ('nominal','quiet'):
        need(st[k]['completed']==10000 and st[k]['max_us']<=50000 and st[k]['late']==0 and st[k]['scheduled_late']==0 and st[k]['noncompletions']==0,k)
    need(st['ram']==b['ram'] and st['stall']['watchdogs']==1 and st['stall']['stale']==1 and st['overload']['dropped']==1,'recovery')
    demo=load(E/'demo.json')
    replay.validate(demo)
    for side in ('before','after'):
        name='compare_'+side
        meta=load(E/'runs'/name/'inputs.json')
        need(meta['flags']==(1 if side=='before' else 17),'comparison mode')
        done=[r for r in runs[name][0] if r['type']==2]
        for f,r,m,src in zip(demo['comparison'][side],done,runs[name][2]['M'],meta['frames'],strict=True):
            need(f['digest']==src['sha256'] and f['raw']==r['line'] and f['tracks']==r['tracks'] and
                 f['truth']==[t[:2] for t in src['truth']] and f['mitigated']==r['mitigation'] and
                 scenes.np.asarray(f['power'],dtype='<u4').tobytes()==m,'A/B evidence')
    samples=[e for e in runs['demo_scene'][0] if e['type']==2]
    for f,r,m in zip(demo['frames'],samples,runs['demo_scene'][2]['M'],strict=True):
        need(f['raw']==r['line'] and f['tracks']==r['tracks'] and scenes.np.asarray(f['power'],dtype='<u4').tobytes()==m,'replay provenance')
    record=re.search(r'<script id="recording" type="application/json">(.*?)</script>',PAGE.read_text())
    need(record and json.loads(record[1])==demo,'stale HTML')
    for name in ('overview.svg','measurements.svg','build/size.txt','host.log'):
        need((E/name).stat().st_size>0,'empty '+name)
    need('PASS portable CFAR and Kalman' in (E/'host.log').read_text(),'host tests')
    return b,d,st,dsp

def negative():
    with tempfile.TemporaryDirectory() as tmp:
        root=P(tmp)
        path=root/'smoke.log'
        shutil.copyfile(E/'runs/smoke/uart.log',path)
        entries=index([path],root)
        check_files(entries,root)
        path.unlink()
        try:check_files(entries,root)
        except ValueError as e:need('missing' in str(e),'wrong failure')
        else:raise ValueError('missing evidence accepted')

def summarize(results):
    b,d,s,p=results
    def gate(cmd,threshold,observed,path,inputs):
        return dict(command='make '+cmd,threshold=threshold,observed=observed,path='evidence/'+path,inputs=inputs,status='PASS')
    gates=[
        gate('doctor','three pinned checkouts, M4 soft ABI',load(E/'environment.json')['abi'],'environment.json','deps.lock'),
        gate('smoke','100 ordered handoffs, bin 13 and timeout control','100 / 100, bin 13, broken IRQ timed out','runs/smoke/uart.log','firmware/tone.h'),
        gate('reference','max complex error <= 1e-9',load(E/'reference/summary.json')['matlab']['max_abs_error'],'reference/summary.json','evidence/reference/vectors/manifest.json'),
        gate('dsp-test','clean peak error <= 1 dB and sign mutant caught',p['worst_clean_db'],'dsp.json','evidence/runs/dsp/inputs.json'),
        gate('detect-test','>=196/200, Pfa < 0.005, >=37/38 each, RMSE <= 1 bin',dict(hits=d['hits'],noise=d['firmware'],tracks=d['tracking']['hits'],rmse=d['tracking']['rmse']),'detection.json','evidence/runs/*/inputs.json'),
        gate('stress','10000/10000 in 50 ms, <72 KiB, one stall trip',dict(nominal=s['nominal'],ram=b['ram'],trip_ms=next(x['end'] for x in map(json.loads,(E/'runs/stall/events.jsonl').read_text().splitlines()) if x['type']==5)),'stress.json','evidence/runs/nominal/inputs.json'),
        gate('qualify','<1% false frames, >=98% hits, >=90% interference reduction, 0 swaps',load(E/'qualification.json')['summary'],'qualification.json','evidence/runs/holdout_*/inputs.json'),
        gate('measured','768 ADC maps, >=95% same peak and <1 dB max peak error',load(E/'measured.json')['summary'],'measured.json','examples/receiver.npy'),
        gate('instructions','>=25% fewer QEMU dispatches',load(E/'instructions.json'),'instructions.json','tests/count.c'),
        gate('regression','v2 reproducer, fresh inputs, gain and assertions-off comparison',
             {k:load(E/'regression.json')['groups'][k] for k in ('wide17','step4','noise7','burst32')},'regression.json','evidence/runs/v3_*/inputs.json'),
        gate('field','two disjoint sessions, 215 annotations, reproduce all assignments',
             load(E/'field.json')['summary']['calibrated']['test'],'field.json','examples/carrada.npz'),
        gate('hybrid','>=245/252 post-startup matches per injected amplitude, zero ID changes',
             load(E/'hybrid.json')['groups'],'hybrid.json','examples/receiver.npy'),
        gate('analyze-arm','all project translation units, compiler negative control',
             load(E/'arm_analysis.json'),'arm_analysis.json','tools/analyze_arm.py'),
        gate('quality','>=90% branches in each portable source, ASan and UBSan',load(E/'quality.json'),'quality.json','tests/quality.py'),
        gate('demo verify package','paired replay, 3 faults, negative audit, archive extraction','40 paired frames, 40 tracking frames, 3 fault trials, deletion rejected, extracted replay and rebuild checked','portability.json','evidence/demo.json')]
    stamp=dt.datetime.now(dt.timezone.utc).isoformat()
    for i,g in enumerate(gates):g.update(milestone='M'+str(i),elf=b['elf'],date=stamp)
    return dict(schema=1,verified_utc=stamp,elf=b['elf'],gates=gates,hosted_ci='NOT RUN',hardware='NOT RUN',independent_arm_gnu_download='NOT RUN')

def verify():
    lock=load(E/'index.json')
    need(lock['code']==index(implementation()),'code or configuration changed. Run make record.')
    check_files(lock['files'])
    need(receipts()==lock['runs'],'changed run metadata or ELF')
    results=audit()
    negative()
    print('Verified stored V3 campaigns, reference, demo and missing-evidence control.')
    return results

def record():
    # Only a successful full rerun can issue a new index.
    code=index(implementation())
    with open('build/host.out','w') as f:
        subprocess.run(['make','test'],stdout=f,stderr=subprocess.STDOUT,check=True)
    (E/'host.log').write_text(bench.clean(P('build/host.out').read_text()))
    subprocess.run(['make','doctor','reference','smoke','dsp-test','detect-test','quality','instructions','qualify','stress','measured','regression','field','hybrid','analyze-arm','demo'],check=True)
    subprocess.run([sys.executable,'-B','tools/plots.py'],check=True)
    need(code==index(implementation()),'source changed during recording')
    audit();negative()
    bench.save(E/'index.json',dict(code=code,files=index(captured()),runs=receipts()))
    print('Recorded full validation suite.')

def archive(path,paths):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for f in sorted(paths):
            scan(str(f),f.read_bytes())
            z.write(f,'RadarCore/'+str(f))
    with zipfile.ZipFile(path) as z:need(z.testzip() is None,'damaged archive')

def package():
    import portability
    results=verify()
    D.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir='build') as tmp:
        stage=P(tmp)
        src=stage/'RadarCore_Source.zip'
        archive(src,source()+[E/'overview.svg',E/'measurements.svg',PAGE])
        portability.test(src,stage)
        summary=summarize(results)
        bench.save(E/'summary.json',summary)
        (E/'report.md').write_text('# Verification ledger\n\n'+summary['verified_utc']+' UTC  \nELF SHA-256 '+summary['elf']+'\n\n'+
            '\n'.join(f"## {g['milestone']} · {g['status']}\n\n`{g['command']}` · {g['threshold']}\n\nObserved `{g['observed']}`\n\nInput `{g['inputs']}` · Evidence `{g['path']}`\n" for g in summary['gates'])+
            '\nHosted CI, separate Arm GNU distribution and physical measurements were not run. See docs/results.md and evidence/portability.json.\n')
        dest=stage/'RadarCore_Evidence.zip'
        archive(dest,files(E)+files('licenses')+[P('THIRD_PARTY.md'),P('docs/results.md'),PAGE])
        entries=[src,dest,PAGE]+([CLIP] if CLIP.exists() else [])
        lines=''.join(f'{build.digest(p)}  {p.name}\n' for p in entries)
        for p in (src,dest):os.replace(p,D/p.name)
        (D/'SHA256SUMS').write_text(lines)
        # A known-good release survives a later failed recording or interrupted package.
        backup=P('releases')/hashlib.sha256(lines.encode()).hexdigest()[:16]
        backup.mkdir(exist_ok=True,parents=True)
        for p in [D/x.name for x in entries]+[D/'SHA256SUMS']:
            shutil.copyfile(p,backup/p.name)
        print(lines)
if __name__=='__main__':
    if not __debug__:sys.exit('Run Python without optimization to enable all test assertions')
    P('build').mkdir(exist_ok=True);E.mkdir(exist_ok=True)
    try:{'record':record,'verify':verify,'package':package}[sys.argv[1]]()
    except Exception as exc:
        bench.save('build/last-failure.json',dict(status='FAIL',command=sys.argv[1],reason=bench.clean(exc)))
        raise
