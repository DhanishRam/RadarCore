"""Dependency discovery. Never switch a checkout or install a package."""
import os, sys, subprocess, json, shutil, platform
from pathlib import Path as P

os.environ['GIT_OPTIONAL_LOCKS']='0'
home=P.home()
base=home/'AutoCore/.deps'
sdk=base/'zephyr-sdk'
modules=base/'zephyrproject/modules'
def resolve(var,candidate,fallback):
    return os.getenv(var) or str(candidate if candidate.exists() else fallback)
kernel=resolve('FREERTOS_KERNEL_PATH',home/'RadarCore/.deps/FreeRTOS-Kernel',P('.deps/FreeRTOS-Kernel').absolute())
core=resolve('CMSIS_CORE_PATH',modules/'hal/cmsis_6',P('.deps/CMSIS_6').absolute())
dsp=resolve('CMSIS_DSP_PATH',modules/'lib/cmsis-dsp',P('.deps/cmsis-dsp').absolute())
gcc=sdk/'gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc'
arm=os.getenv('ARM_PREFIX') or (str(gcc)[:-3] if gcc.exists() else 'arm-none-eabi-')
qemu=resolve('QEMU_ARM',sdk/'hosttools/usr/bin/qemu-system-arm','qemu-system-arm')
gdb=os.getenv('ARM_GDB') or shutil.which(arm+'gdb') or 'gdb-multiarch'
def output(*args):
    return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT).strip()
def clean(x):
    return str(x).replace(str(P.cwd()),'$PROJECT').replace(str(home),'$HOME')
def doctor():
    deps=json.loads(P('deps.lock').read_text())
    report={'arch':platform.machine(),'dependencies':{},'tools':{}}
    for k,root,file in [('kernel',kernel,'portable/GCC/ARM_CM3/port.c'),('core',core,'CMSIS/Core/Include/core_cm4.h'),('dsp',dsp,'Source/TransformFunctions/arm_cfft_q15.c')]:
        try:
            rev=output('git','-C',root,'rev-parse','HEAD')
            if not (P(root)/file).is_file() or rev!=deps[k] or rev!=os.getenv(k.upper()+'_REV',rev):
                raise ValueError('invalid source or revision '+rev)
            if output('git','-C',root,'status','--porcelain','-uno'): raise ValueError('modified tracked sources')
            if k=='kernel' and (output('git','-C',root,'rev-parse','refs/tags/V11.3.4^{commit}')!=rev or not (P(root)/'include/FreeRTOS.h').exists()): raise ValueError('tag/header')
            report['dependencies'][k]=dict(path=clean(root),revision=rev)
        except Exception as e: raise SystemExit(f'{k}: {e}')
    import numpy as np
    assert np.argmax(abs(np.fft.fft(np.exp(2j*np.pi*13*np.arange(128)/128))))==13
    report['numpy']=np.__version__
    for key,exe in [('gcc',arm+'gcc'),('gdb',gdb),('qemu',qemu),('python',sys.executable),*[(x,x) for x in ('clang','cmake','ninja','git','make')]]:
        if not shutil.which(exe): raise SystemExit('missing '+key)
        report['tools'][key]=dict(path=clean(shutil.which(exe)),version=output(exe,'--version').splitlines()[0])
    assert 'mps2-an386' in output(qemu,'-machine','help')
    report['abi']=output(arm+'gcc','-mthumb','-mcpu=cortex-m4','-mfloat-abi=soft','-print-multi-directory')
    report['matlab']={'desktop_installed':P(os.getenv('MATLAB','/Applications/MATLAB_R2026b.app/bin/matlab')).is_file(),'batch':'see M2 receipt'}
    P('evidence').mkdir(exist_ok=True)
    blob=json.dumps(report,indent=2,sort_keys=True)
    P('evidence/environment.json').write_text(blob+'\n')
    print(blob)
if __name__=='__main__': doctor()
