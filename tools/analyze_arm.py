"""Use the cross compiler's analyzer on the real firmware configuration."""
import shlex,subprocess,tempfile
from pathlib import Path
from bench import save
import env

def analyze():
    lines=env.output('ninja','-C','build','-t','commands','radarcore.elf').splitlines()
    sources=[]
    with tempfile.TemporaryDirectory() as temp:
        for line in lines:
            argv=shlex.split(line)
            if '-c' not in argv:continue
            src=Path(argv[-1]).resolve()
            if not src.is_relative_to(Path('firmware').resolve()):continue
            compile_cmd=argv[:argv.index('-MD')]
            # Analyze after preprocessing for the actual soft-float Cortex-M ABI.
            subprocess.run([*compile_cmd,'-O0','-fanalyzer','-Werror','-c',src,'-o',Path(temp)/'unit.o'],check=True)
            sources.append(str(src.relative_to(Path.cwd())))
        assert set(sources)=={str(p) for p in Path('firmware').rglob('*.c')}
        control=Path(temp)/'control.c'
        control.write_text('int negative(void) { int *p=0; return *p; }')
        probe=subprocess.run([env.arm+'gcc','-fanalyzer','-Werror','-c',control,'-o',Path(temp)/'bad.o'],
                             capture_output=True,text=True)
        assert probe.returncode!=0 and 'analyzer-null-dereference' in probe.stderr
    result=dict(sources=sorted(sources),compiler=env.output(env.arm+'gcc','--version').splitlines()[0],
                gcc_analyzer='PASS',negative_control='null dereference rejected')
    save('evidence/arm_analysis.json',result)
    print(result)
if __name__=='__main__':analyze()
