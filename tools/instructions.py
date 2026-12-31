"""Compare whole-system instruction dispatches at identical input and load."""
from pathlib import Path
import os,re,sys,subprocess,shlex
import env
from transport import trial
from scenes import pair
from bench import save
from build import digest

CASES={'count_legacy':0,'count_auto':1,'count_sliding':3}
def count(name):
    text=Path('evidence/runs',name,'stderr.log').read_text()
    v=re.findall(r'^DISPATCHES (\d+)$',text,re.M)
    if len(v)!=1 or int(v[0])<1000000:raise ValueError('no QEMU counter')
    return int(v[0])
def report():
    values={name:count(name) for name in CASES}
    return dict(dispatches=values,reduction=1-values['count_auto']/values['count_legacy'],
                frames=40,elf=digest('evidence/build/radarcore.elf'),plugin=digest('tests/count.c'))
def run():
    inc=Path(os.getenv('QEMU_INCLUDE',env.sdk/'hosttools/opt/qemu/include'))
    flags=shlex.split(env.output('pkg-config','--cflags','glib-2.0'))
    if sys.platform=='darwin':flags+=['-undefined','dynamic_lookup']
    subprocess.run(['clang','-shared','-fPIC','-O2','-I'+str(inc),*flags,'tests/count.c','-o','build/count.so'],check=True)
    frames=[pair(k) for k in range(40)]
    for name,mode in CASES.items():
        _,s,_=trial(name,frames,mode=mode,plugin=True)
        assert s['completed']==40 and not s['late']
    result=report()
    print('QEMU dispatches',result)
    save('evidence/instructions.json',result)
    assert result['reduction']>=.25
if __name__=='__main__':run()
