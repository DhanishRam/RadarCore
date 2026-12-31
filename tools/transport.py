"""No model output crosses the emulator boundary. Pack fixed-size acquisition banks."""
import json,struct,zlib,hashlib,math
from pathlib import Path as P
from bench import run,save
from fixtures import BYTES,PROFILE,sha
EVENTS=['','Released','Completed','Rejected','Dropped','Watchdog','Stale suppressed','Recovered']
KEYS=('seq type id gen tick end slot depth busy reason valid rails latency_us filter_us '
      'rejected dropped cancelled watchdogs raw grouped count copy_us ready_us map_us cfar_us '
      'jitter_us mitigation detector_mode planned_tick scheduled_us gain_shift degraded').split()
EVENT_BYTES=2+11*(len(KEYS)+16*2+4*6)  # E and LF, plus space and up to 10 digits per uint32
STATS=('releases completed rejected dropped cancelled watchdogs late stale max_depth peak_busy '
       'max_ms latency_sum_us max_us max_filter_us free_acquire free_worker free_supervisor '
       'free_uart free_idle max_copy_us max_ready_us max_map_us max_cfar_us max_jitter_us '
       'irq_missed irq_recovered telemetry_lost telemetry_peak events_sent uart_timeouts '
       'scheduled_late max_scheduled_us scheduled_sum_us noncompletions events_attempted').split()

def checksum(raw):
    h=2166136261
    for x in raw:h=((h^x)*16777619)&0xffffffff
    return h

def bank(name,frames,flags=0,delay=0,n=None,fault='',first=1,clock=0,delay_at=0,mode=1):
    if mode not in range(5) or flags&0x70 or not 0<=flags<4096:raise ValueError('mode flags')
    flags|=mode<<4
    if n is None:n=len(frames)
    size=32+n*20+len(frames)*BYTES
    if not 0<len(frames)<=n<=10000 or size>2**21 or any(len(raw)!=BYTES for raw,_ in frames):
        raise ValueError('invalid sample bank')
    run_id=zlib.crc32(name.encode())
    h=bytearray(struct.pack('<8I',0x52434431,run_id,n,size,flags,delay,1,delay_at))
    rows=[]; hashes=[(sha(x),checksum(x)) for x,_ in frames]
    for i in range(n):
        j=i%len(frames)
        ident=(i+first)&0xffffffff
        timestamp=(clock+i*50000)&0xffffffff
        digest,check=hashes[j]
        length=BYTES;offset=32+20*n+j*BYTES
        injected=fault if i==2 else ''
        if fault=='repeat_wrap':
            ident=[1,0x70000001,0xe0000001,1][i]
            injected=fault
        if injected=='truncated':length-=4
        if injected=='duplicate':ident=(ident-1)&0xffffffff
        if injected=='offset':offset=0xfffffffc
        if injected=='checksum':check^=1
        if injected=='timestamp_duplicate':timestamp=(timestamp-50000)&0xffffffff
        if injected=='timestamp_reverse':timestamp=(timestamp-50001)&0xffffffff
        if injected=='timestamp_half':timestamp=(clock+50000+2**31)&0xffffffff
        if injected=='checksum_poison':
            check^=1
            ident=(first+100000)&0xffffffff
            timestamp=(clock+1000000000)&0xffffffff
        h+=struct.pack('<5I',ident,timestamp,offset,length,check)
        rows.append(dict(id=ident,timestamp_us=timestamp,length=length,offset=offset,
                         sha256=digest,injected=injected,**frames[j][1]))
    packet=h+b''.join(raw for raw,_ in frames)
    f=P('build/banks')/(name+'.bin');f.parent.mkdir(exist_ok=True,parents=True)
    f.write_bytes(packet)
    recorded='source_profile' in frames[0][1]
    save(P('evidence/runs')/name/'inputs.json',dict(schema=2,generator=1,rng=None if recorded else 'PCG64',
         profile=dict(transform=PROFILE,adc='examples/receiver.json',units='bins only') if recorded else PROFILE,
         scenario=name,delay_ms=delay,delay_at=delay_at,run=run_id,flags=flags,bank_bytes=size,bank_sha256=sha(packet),frames=rows))
    return f

def reconcile(s):
    unfinished=s['rejected']+s['dropped']+s['cancelled']
    if s['releases']!=s['completed']+unfinished or s['noncompletions']!=unfinished:
        raise ValueError('release accounting')
    if s['events_attempted']!=s['events_sent']+s['telemetry_lost']:
        raise ValueError('event accounting')
    if not s['late']<=s['scheduled_late']<=s['completed']:
        raise ValueError('deadline accounting')
    if s['max_us']>s['max_scheduled_us'] or s['latency_sum_us']>s['scheduled_sum_us']:
        raise ValueError('scheduled latency below actual latency')
    for total,peak,late in (('latency_sum_us','max_us','late'),
                            ('scheduled_sum_us','max_scheduled_us','scheduled_late')):
        if not s[peak]<=s[total]<=s[peak]*s['completed'] or (s[peak]>50000)!=bool(s[late]):
            raise ValueError('inconsistent timing counters')

def check_events(events,s,flags):
    if len(events)!=s['events_sent']:raise ValueError('lost records')
    if flags&4:
        if s['events_attempted']:raise ValueError('quiet stream')
        return
    lost=s['telemetry_lost']
    # Catch-up after a delayed transfer can produce two releases, a drop
    # and two results before the four-slot logger gets any CPU time.
    delayed=flags&8 and s['max_copy_us']>=100000
    if s['uart_timeouts']>lost or (s['uart_timeouts'] and not flags&2048):
        raise ValueError('unexpected UART timeout')
    if lost>s['uart_timeouts'] and (s['telemetry_peak']!=4 or not (flags&128 or delayed)):
        raise ValueError('unexpected FIFO loss')
    missing=0
    for t,k in [(2,'completed'),(3,'rejected'),(4,'dropped'),(5,'watchdogs'),(6,'stale')]:
        absent=s[k]-sum(r['type']==t for r in events)
        if absent<0:raise ValueError(k)
        missing+=absent
    # Every commit needs a READY record. A transfer cancelled while still
    # FILLING may have none. A restart emits at most one recovery event.
    ready=sum(r['type']==1 for r in events)
    recovered=sum(r['type']==7 for r in events)
    extra_ready=s['completed']+s['cancelled']-ready
    extra_recovery=s['watchdogs']-recovered
    if min(extra_ready,extra_recovery)<0:
        raise ValueError('unexpected event')
    if not missing+max(0,s['completed']-ready)<=lost<=missing+extra_ready+extra_recovery:
        raise ValueError('unaccounted records')
    done=[r for r in events if r['type']==2]
    for field,total,peak,late in [('latency_us','latency_sum_us','max_us','late'),
                                  ('scheduled_us','scheduled_sum_us','max_scheduled_us','scheduled_late')]:
        values=[r[field] for r in done]
        unseen=s['completed']-len(done)
        observed=sum(values)
        maximum=max(values,default=0)
        if not observed<=s[total]<=observed+unseen*s[peak]:
            raise ValueError(total)
        if maximum>s[peak] or not unseen and maximum!=s[peak]:
            raise ValueError(peak)
        misses=sum(v>50000 for v in values)
        if not misses<=s[late]<=misses+unseen:raise ValueError(late)

def fp(bits):
    x=struct.unpack('<f',struct.pack('<I',bits))[0]
    if not math.isfinite(x):raise ValueError('nonfinite track')
    return x

def decode(log):
    data=log.splitlines()
    if len(data)<4 or data[0]!='BOOT RC1 M4' or data[-1]!='DONE RC1' or not data[1].startswith('BANK 1 ') or not data[-2].startswith('S '):
        raise ValueError('invalid envelope')
    run_id,n,flags=map(int,data[1].split()[2:])
    stats=dict(zip(STATS,map(int,data[-2].split()[1:]),strict=True))
    if min(stats.values())<0 or not 1<=n<=10000 or not 0<=flags<4096 or flags>>4&7>4: raise ValueError('invalid stats')
    reconcile(stats)
    if stats['releases']!=n:raise ValueError('missing release')
    events=[];maps={'M':[],'R':[],'D':[]}
    for line in data[2:-2]:
        if line[:1] in maps and len(line)==16386:
            maps[line[0]].append(bytes.fromhex(line[2:]));continue
        if not line.startswith('E '):raise ValueError('unknown event')
        if len(line)+1>EVENT_BYTES:raise ValueError('oversized event')
        nums=list(map(int,line.split()[1:]))
        if not nums or min(nums)<0 or max(nums)>0xffffffff:raise ValueError('event field')
        row=dict(zip(KEYS,nums[:len(KEYS)],strict=True));nums=nums[len(KEYS):]
        if not 1<=row['type']<=7 or row['seq']!=len(events)+1 or not 0<=row['count']<=16 or row['busy']>2:
            raise ValueError('invalid event')
        if row['valid']>1 or row['detector_mode']>1 or row['mitigation']>4096 or row['type']!=2 and row['valid']: raise ValueError('invalid publication')
        if row['gain_shift']>12 or row['degraded']>1: raise ValueError('invalid conditioning')
        if row['type']==2:
            delay=((row['tick']-row['planned_tick'])&0xffffffff)*1000
            if row['scheduled_us']!=delay+row['latency_us']:
                raise ValueError('scheduled latency')
        elif any(row[k] for k in ('planned_tick','scheduled_us','gain_shift','degraded')):
            raise ValueError('unexpected completion fields')
        peaks=[];tracks=[]
        for _ in range(row['count']):
            cell,power=nums[:2];nums=nums[2:]
            if not 128<=cell<1920 or not 0<=power<=2**31:raise ValueError('peak range')
            peaks.append([cell,power])
        while nums:
            ident,r,v,miss,cell,confidence=nums[:6];nums=nums[6:]
            if not ident or confidence>255 or (cell!=65535 if miss else not 128<=cell<1920): raise ValueError('track data')
            tracks.append(dict(id=ident,r=fp(r),v=fp(v),miss=miss,cell=cell,confidence=confidence))
        if len(tracks)>4 or (tracks and not row['valid']):raise ValueError('invalid tracker')
        row.update(event=EVENTS[row['type']],peaks=peaks,tracks=tracks,line=line,run=run_id)
        events.append(row)
    check_events(events,stats,flags)
    for k,bit in [('M',1),('R',2),('D',2)]:
        if len(maps[k])!=(stats['completed'] if flags&bit else 0):raise ValueError('diagnostic count')
    return events,stats,maps

def trial(name,frames,variant='',plugin=False,**options):
    log=run(name,bank(name,frames,**options),variant=variant,timeout=360,plugin=plugin)
    events,stats,maps=decode(log)
    d=P('evidence/runs')/name
    if int(log.splitlines()[1].split()[2])!=zlib.crc32(name.encode()): raise ValueError('run identity')
    (d/'events.jsonl').write_text(''.join(json.dumps(e,separators=(',',':'))+'\n' for e in events))
    save(d/'stats.json',stats)
    return events,stats,maps
