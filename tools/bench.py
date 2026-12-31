"""One bounded emulator at a time. UART output is kept separate from diagnostics."""
import hashlib,json,subprocess,shlex,time,os,signal
from pathlib import Path as P
from env import qemu,gdb,clean
from build import digest
def save(file,value):
    file=P(file); file.parent.mkdir(parents=True,exist_ok=True)
    file.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
def command(elf):
    return [qemu,'-M','mps2-an386','-accel','tcg,thread=single','-icount','shift=0,align=off,sleep=off','-display','none','-monitor','none','-semihosting-config','enable=on,target=native','-kernel',str(elf)]
def run(name,bank=None,variant='',timeout=40,negative=False,plugin=False):
    elf=P('build')/variant/'radarcore.elf'
    cmd=command(elf)+['-serial','stdio']
    if plugin:cmd+=['-plugin','build/count.so']
    if bank:cmd+=['-device',f'loader,file={bank},addr=0x00200000,force-raw=on']
    d=P('evidence/runs')/name;d.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    try:
        result=subprocess.run(cmd,timeout=timeout,capture_output=True)
        out,err,code=result.stdout,result.stderr,result.returncode
    except subprocess.TimeoutExpired as ex:
        out,err,code=ex.stdout or b'',ex.stderr or b'',None
    wall=time.monotonic()-start
    (d/'uart.log').write_bytes(out)
    (d/'stderr.log').write_text(clean(err.decode(errors='replace')))
    log=out.decode(errors='replace')
    done=log.endswith('DONE RC1\n')
    save(d/'run.json',dict(command=[clean(x) for x in cmd],timeout_s=timeout,wall_s=wall,exit=code,elf=digest(elf),marker=done,bank=digest(bank) if bank else None,expected_timeout=negative))
    if negative:
        assert code is None and not done and 'STATIC 2' in log and 'IRQ ' not in log,log[-350:]
    elif code!=0 or not done:
        raise RuntimeError(f'{name} status {code}: {err[-400:]} {log[-500:]}')
    return log

def debug():
    elf='build/radarcore.elf'
    # Private GDB pipe also works when sandboxed loopback bind() is denied.
    remote=command(elf)+['-serial','file:build/debug.uart','-S','-chardev','stdio,id=dbg','-gdb','chardev:dbg']
    cmd=[gdb,'-nx','-batch',elf]
    for arg in ['set pagination off','target remote | '+shlex.join(remote),'break first_receive','continue','bt 2','x/wx 0xe000e014','x/bx 0xe000e400','detach']:
        cmd+=['-ex',arg]
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
    try: raw=p.communicate(timeout=15)[0]
    except subprocess.TimeoutExpired:
        os.killpg(p.pid,signal.SIGKILL);raw=p.communicate()[0];raise
    finally:
        P('evidence/build/gdb.txt').write_text(clean('ELF '+digest(elf)+'\n'+shlex.join(cmd)+'\n'+raw.decode(errors='replace')))
    assert p.returncode==0 and b'#0' in raw and b'first_receive' in raw and b'worker' in raw,raw[-800:]
