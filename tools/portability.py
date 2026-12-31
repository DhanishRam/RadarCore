"""Exercise an actual ZIP with the prepared tools, then isolated tool paths if staged."""
import sys,subprocess,os,zipfile,hashlib,shutil
from pathlib import Path as P
from bench import save
from build import digest
import json

def test(archive,stage):
    results={'source_sha256':digest(archive),'hosted_ci':'NOT RUN','independent_arm_gnu_distribution':'NOT RUN',
             'isolated':'NOT RUN','alternate':'NOT RUN','navigation':'NOT RUN'}
    def extract(name):
        root=(stage/name/'RadarCore').absolute()
        with zipfile.ZipFile(archive) as z:z.extractall(root.parent)
        return root
    def call(root,cmd,env):
        p=subprocess.run(cmd,cwd=root,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
        if p.returncode:raise RuntimeError(p.stdout[-1800:])
        return p.stdout
    root=extract('clean extraction')
    env=dict(os.environ)
    for k in ('MAKEFLAGS','MFLAGS','MAKELEVEL','MAKEOVERRIDES'):env.pop(k,None)
    out=call(root,['make','doctor','smoke','replay'],env)
    assert '100 ordered IRQ handoffs' in out
    results['same_mac']='PASS'
    results['extracted_elf']=digest(root/'build/radarcore.elf')
    assert digest(root/'dist/RadarCore_Replay.html')==digest('dist/RadarCore_Replay.html')
    if sys.platform=='darwin' and shutil.which('swift'):
        out=call(root,['swift','-module-cache-path',str(P('build/swift-cache').absolute()),'tools/capture.swift','dist/RadarCore_Replay.html'],env)
        assert 'JavaScriptCore checks passed' in out
        results['navigation']='PASS'
    # Exercise the real verifier in a disposable extraction after deleting one log.
    shutil.copytree('evidence',root/'evidence',dirs_exist_ok=True)
    call(root,['make','verify'],env)
    (root/'evidence/runs/smoke/uart.log').unlink()
    negative=subprocess.run(['make','verify'],cwd=root,env=env,text=True,capture_output=True,timeout=60)
    assert negative.returncode and 'missing evidence/runs/smoke/uart.log' in negative.stderr,negative.stderr
    results['deleted_smoke_log']='rejected'
    stage_tools=P(os.getenv('RC_ISOLATED','build/standalone')).resolve()
    if stage_tools.is_dir():
        alt=extract('standalone')
        py=os.getenv('RC_ALT_PYTHON',str(P.home()/'.pyenv/versions/3.13.5/bin/python3'))
        prefix=str(stage_tools/'arm/bin/arm-zephyr-eabi-')
        env=dict(env,PYTHON=py,ARM_PREFIX=prefix,ARM_GDB=prefix+'gdb',
                 QEMU_ARM=str(stage_tools/'qemu-system-arm'),CMSIS_CORE_PATH=str(stage_tools/'core'),
                 CMSIS_DSP_PATH=str(stage_tools/'dsp'),FREERTOS_KERNEL_PATH=str(stage_tools/'kernel'))
        out=call(alt,['make','doctor','test','smoke','vectors'],env)
        assert '100 ordered IRQ handoffs' in out and 'AutoCore/' not in out
        assert 'AutoCore/' not in (alt/'build/build.ninja').read_text()
        results['isolated']='PASS'
        results['isolated_elf']=digest(alt/'build/radarcore.elf')
        results['isolated_notes']='Offline copy of same GNU cross compiler and QEMU. Separate Python, pinned Git clones and no AutoCore build paths.'
        results['isolated_numpy']=json.loads((alt/'evidence/environment.json').read_text())['numpy']
        output=call(alt,[py,'-B','tools/alternate.py'],env)
        assert 'Alternate Clang build smoke passed' in output
        results['agreement']=json.loads((alt/'build/alternate/agreement.json').read_text())
        assert sum(d['frames'] for d in results['agreement'].values())==122
        results['alternate']='PASS'
        results['alternate_notes']='All translation units compiled with Clang. GNU linker and runtime reused.'
        results['alternate_elf']=digest(alt/'build/alternate/radarcore.elf')
    save('evidence/portability.json',results)
    print('Extraction checks',results)
