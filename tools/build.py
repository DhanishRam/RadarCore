from env import *
import hashlib
def digest(path): return hashlib.sha256(P(path).read_bytes()).hexdigest()
def sources():
    files=[P('CMakeLists.txt'),P('cmake/arm.cmake'),P('deps.lock'),P('tools/build.py')]
    files+=sorted(x for x in P('firmware').rglob('*') if x.is_file())
    return {str(f):digest(f) for f in files}
def make(variant=''):
    b=P('build')/variant
    env=dict(os.environ,RC_ARM=arm,RC_KERNEL=kernel,RC_CORE=core,RC_DSP=dsp)
    subprocess.run(['cmake','-S','.','-B',b,'-G','Ninja','-DCMAKE_TOOLCHAIN_FILE='+str(P('cmake/arm.cmake').absolute()),'-DNO_ASSERT='+str(int(variant=='noassert')),'-DWRAP_TICK='+str(int(variant=='wrap')),'-DTRACE='+str(int(variant=='trace')),'-DBROKEN='+str(int(variant=='broken')),'-DFLIP='+str(int(variant=='flip'))],check=True,env=env)
    subprocess.run(['cmake','--build',b,'-j','4'],check=True,env=env)
    elf=b/'radarcore.elf'
    assert not output(arm+'nm','-u',elf)
    sections=output(arm+'size','-A',elf)
    sizes={a:int(n) for a,n,*_ in [l.split() for l in sections.splitlines() if l.startswith('.')]}
    ram=next(int(l.split()[0],16) for l in output(arm+'nm',elf).splitlines() if l.endswith(' _stack'))-0x20000000
    assert 0<ram<=131072 and sizes['.msp']==4096
    if variant:
        out=P('evidence/build')/variant
        out.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(elf,out/elf.name)
        (out/'manifest.json').write_text(json.dumps(dict(ram=ram,elf=digest(elf),sources=sources()),indent=2)+'\n')
        return
    e=P('evidence/build');e.mkdir(parents=True,exist_ok=True)
    for ext in ('elf','map'):
        src=b/('radarcore.'+ext)
        if ext=='elf':
            # Prefix-mapped debug info keeps the measured ELF byte identical.
            shutil.copyfile(src,e/src.name)
        else:(e/src.name).write_text(clean(src.read_text()))
    (e/'size.txt').write_text(sections+'\n'+clean(output(arm+'nm','-S','--size-sort',elf))+'\n')
    info=dict(elf=digest(elf),shipped=digest(e/elf.name),sources=sources(),ram=ram,sections=sizes,compiler=output(arm+'gcc','--version').splitlines()[0])
    (e/'manifest.json').write_text(json.dumps(info,indent=2)+'\n')
    print('Working RAM',ram,'ELF',info['elf'])
if __name__=='__main__':make()
