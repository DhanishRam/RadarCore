"""Branch coverage, differential tests and sanitizer gates on the portable code."""
from pathlib import Path
import os,sys,subprocess,json,shutil,tempfile
sys.path.insert(0,'tools')
from bench import save
MODULES=('firmware/dsp/cfar.c','firmware/tracking/kalman.c','firmware/dsp/mitigation.h')
CONTROL='firmware/rt/guard.h'

def score(report,modules=MODULES):
    files={}
    for v in report['data'][0]['files']:
        for name in modules:
            if Path(v['filename']).resolve()!=Path(name).resolve():continue
            b=v['summary']['branches']
            c,n=b['covered'],b['count']
            if name in files or not 0<.90*n<=c<=n:raise ValueError((name,c,n))
            files[name]=dict(covered=c,count=n,percent=100*c/n)
    if set(files)!=set(modules):raise ValueError('missing coverage')
    return dict(files=files,branch_percent=100*sum(x['covered'] for x in files.values())/sum(x['count'] for x in files.values()))

def main():
    def run(args,env=None):
        p=subprocess.run(args,stdout=subprocess.PIPE,text=True,env=env)
        if p.returncode:print(p.stdout[-3000:])
        p.check_returncode()
        return p.stdout
    def llvm(tool):
        return [tool] if shutil.which(tool) else ['xcrun',tool]
    flags=['-std=c11','-DRC_TRACE=0','-Ifirmware','-Wall','-Wextra','-Werror']
    modules=MODULES+(CONTROL,)
    units=['tests/portable.c','tests/fuzz_dsp.c','tests/fuzz_bank.c','tests/motion.c']
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        objects=[]
        stats={}
        for j,src in enumerate(units):
            out=tmp/str(j)
            run(['clang',*flags,'-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                 '-fprofile-instr-generate','-fcoverage-mapping',src,*MODULES[:2],'-lm','-o',out])
            data=run([out],dict(os.environ,LLVM_PROFILE_FILE=str(tmp/f'{j}.profraw')))
            if j:stats.update(json.loads(data))
            else:assert 'PASS portable' in data
            objects.extend(['-object',out])
        run([*llvm('llvm-profdata'),'merge','-sparse',*tmp.glob('*.profraw'),'-o',tmp/'merged'])
        report=json.loads(run([*llvm('llvm-cov'),'export','-instr-profile',tmp/'merged',*objects]))
        for v in report['data'][0]['files']:
            if '/firmware/' in v['filename']:print(Path(v['filename']).name,v['summary']['branches'])
        result=score(report,modules)
        result.update(fuzz=stats,sanitizers='ASan + UBSan',compiler=run(['clang','--version']).splitlines()[0])
        for unit in (*MODULES[:2],*units):
            run(['clang',*flags,'--analyze','-Xanalyzer','-analyzer-werror','-o',tmp/'analysis.plist',unit])
        result['clang_analyzer']='PASS'
        tidy_flags=['--checks=-*,clang-analyzer-core.*,clang-analyzer-unix.*,bugprone-sizeof-expression,bugprone-branch-clone,bugprone-integer-division']
        sdk=['-isysroot',run(['xcrun','--show-sdk-path']).strip(),'-resource-dir='+run(['clang','-print-resource-dir']).strip()] if sys.platform=='darwin' else []
        for tool,args in [('cppcheck',['--error-exitcode=1','--std=c11','-Ifirmware','-DRC_TRACE=0',*MODULES[:2],*units]),
                         ('clang-tidy',['--quiet',*tidy_flags,'--warnings-as-errors=*',*MODULES[:2],*units,'--',*flags,*sdk])]:
            exe=shutil.which(tool)
            if exe:
                if tool=='cppcheck' and '--check-level=' in run([exe,'--help']):
                    args.insert(0,'--check-level=exhaustive')
                    result['cppcheck_level']='exhaustive'
                result[tool+'_version']=run([exe,'--version']).strip().splitlines()
                run([exe,*args])
                result[tool]='PASS'
            elif os.getenv('REQUIRE_LINT')=='1':raise RuntimeError('missing '+tool)
            else:result[tool]='unavailable'
        print(result)
        save('evidence/quality.json',result)
if __name__=='__main__':main()
