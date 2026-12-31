"""Additional compiler check. Use Clang for every translation unit and GNU for link/runtime."""
import sys,shlex,subprocess,json
from pathlib import Path as P
import env,bench
sys.path.insert(0,'tests')
from test_boot import check

def compile_all():
    # Obtain the exact Ninja inputs of the just-built cross target.
    cmds=subprocess.check_output(['ninja','-C','build','-t','commands','radarcore.elf'],text=True).splitlines()
    out=P('build/alternate')
    out.mkdir(exist_ok=True,parents=True)
    inc=P(env.arm+'gcc').resolve().parents[1]/'arm-zephyr-eabi/include'
    if not (inc/'string.h').is_file():raise SystemExit('alternate.py expects a staged GNU Arm Zephyr distribution')
    objs=[]
    for cmd in cmds:
        parts=shlex.split(cmd)
        if '-c' not in parts:continue
        flags=[s for s in parts if s.startswith(('-D','-I','-O','-f','-m','-std='))]
        path=out/(str(len(objs))+'.o')
        subprocess.run(['clang','--target=arm-none-eabi','-fshort-enums','-isystem',str(inc),*flags,'-c',parts[-1],'-o',path],check=True)
        objs.append(path)
    assert len(objs)>=19
    elf=out/'radarcore.elf'
    subprocess.run([env.arm+'gcc','-mcpu=cortex-m4','-mthumb','-mfloat-abi=soft','-nostdlib','-Tfirmware/board/board.ld',
                    '-Wl,--gc-sections,-z,noexecstack',*objs,'-lc','-lgcc','-o',elf],check=True)
    # Keep this optional, differently linked image out of the reference evidence.
    run=subprocess.run(bench.command(elf)+['-serial','stdio'],capture_output=True,text=True,timeout=30,check=True)
    (out/'uart.log').write_text(run.stdout)
    check(run.stdout)
    print('Alternate Clang build smoke passed for',len(objs),'objects')
    import regression,transport,hashlib
    # Same bank bytes, same emulated CPU. Only the compiler changes.
    results={}
    for case in ('wide17','step4','faint','hold'):
        label='tone0' if case=='hold' else case
        bank=regression.bank('paired',label,1)
        if case=='hold':bank=bank[:2]
        path=transport.bank('portable_'+case,bank,flags=9 if case=='hold' else 1,delay=120 if case=='hold' else 0)
        records=[]
        for image in [P('build/radarcore.elf'),elf]:
            cmd=bench.command(image)+['-serial','stdio','-device',f'loader,file={path},addr=0x00200000,force-raw=on']
            result=subprocess.run(cmd,capture_output=True,text=True,timeout=60,check=True)
            ev,stats,maps=transport.decode(result.stdout)
            done=[e for e in ev if e['type']==2]
            assert stats['completed']==len(bank) and not stats['telemetry_lost']
            if case=='hold':assert (stats['late'],stats['scheduled_late'])==(1,2)
            records.append(dict(frames=len(done),scheduled=stats['scheduled_late'],
                          maps=hashlib.sha256(b''.join(maps['M'])).hexdigest(),
                          outputs=[(e['peaks'],e['tracks'],e['gain_shift'],e['degraded']) for e in done]))
        assert records[0]==records[1],case
        row=records[0]
        row['output_sha256']=hashlib.sha256(json.dumps(row.pop('outputs'),sort_keys=True).encode()).hexdigest()
        results[case]=row
    bench.save(out/'agreement.json',results)
    print('Cross-compiler map and track agreement',results)

if __name__=='__main__':compile_all()
