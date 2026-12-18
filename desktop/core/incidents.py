"""Opt-in Geode summaries. Text and filenames never enter the outbox."""
import hashlib, json, os, re, secrets, stat, time
from pathlib import Path
from first_run import post, store
from port_session import exclusive

ENDPOINT='https://agate.ytlaw80.com/api/incidents'
ID=r'[a-z0-9_-]{1,32}\.[a-z0-9_-]{1,64}'
V=r'[0-9]{1,5}(?:\.[0-9]{1,5}){1,3}(?:-(?:alpha|beta|rc)(?:\.[0-9]{1,4})?)?'
PREFIX=r'^[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{3})? +(INFO|ERROR) +(?:\[[^\]\n]{1,64}\] +)?\[Geode\]: +'
LIMIT=2*1024*1024
PLATFORM='win' if os.name=='nt' else 'mac'


def parse(text):
    versions, frames, failed, hints = {}, set(), set(), set()
    geode=gd=section=''
    crash=False
    for line in text.splitlines():
        line=line.strip()
        if len(line)>8192: return
        if line.startswith('== ') and line.endswith(' =='):
            section=line
            if section=='== Geode Information ==':
                if geode or crash:return
                crash=True
            continue
        if crash:
            if section=='== Geode Information ==':
                if m:=re.fullmatch(r'Loader Version: v?('+V+')',line): geode=m[1]
                if m:=re.fullmatch(r'(?:GD|Game) Version: v?('+V+')',line): gd=m[1]
            elif section=='== Exception Information ==':
                if m:=re.fullmatch(r'Faulty Mod: (?:.*\()?('+ID+r')\)?',line): hints.add(m[1])
            elif section.startswith('== Stack Trace'):
                if m:=re.match(r'^- (?:lib)?('+ID+r')(?:\.android(?:32|64))?\.(?:dll|dylib|so) \+ 0x[0-9a-fA-F]+',line):
                    # "lib" is also a legal part of a mod ID. Match against the inventory below.
                    frames.add(line[2:].split(' + ')[0])
            elif section=='== Installed Mods ==':
                if m:=re.fullmatch(r'[xo!*~]? *\| \[v?('+V+r')\] ('+ID+')',line):
                    if m[2] in versions and versions[m[2]]!=m[1]:return
                    versions[m[2]]=m[1]
            continue
        prefix=re.match(PREFIX,line)
        if not prefix:continue
        msg=line[prefix.end():]
        if prefix[1]=='INFO':
            if m:=re.match(r'Running Geode v?('+V+r') in Geometry Dash v?('+V+r')(?: |$)',msg):
                if geode:return
                geode,gd=m.groups()
            if m:=re.fullmatch(r'Loading mod ('+ID+r') v?('+V+')',msg):
                if m[1] in versions and versions[m[1]]!=m[2]:return
                versions[m[1]]=m[2]
        elif m:=re.match(r'(?:Failed to load binary for mod ('+ID+r'):|('+ID+r') failed to load(?::| for an unknown reason$))',msg):
            failed.add(m[1] or m[2])
    if not geode:return
    if crash:
        if failed:return
        candidates=set()
        for file in frames:
            name=re.sub(r'(?:\.android(?:32|64))?\.(?:dll|dylib|so)$','',file)
            matches={name,name.removeprefix('lib')}&versions.keys()
            if len(matches)!=1:return
            candidates.update(matches)
        candidates.discard('geode.loader')
        if hints and hints!=candidates:return
    else:candidates=failed
    if len(candidates)!=1:return
    mid=next(iter(candidates))
    if mid=='geode.loader' or mid not in versions:return
    return dict(platform=PLATFORM,mod=mid,version=versions[mid],gd=gd or 'unknown',
                geode=geode,evidence='frame' if crash else 'load')


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def files(root):
    for path in root.iterdir():
        if path.suffix.lower()!='.log' or path.name.startswith('.'):continue
        try:s=path.lstat()
        except OSError:continue
        if stat.S_ISREG(s.st_mode) and s.st_nlink==1 and not path.is_symlink():
            yield path, s


def collect(state):
    root=Path(state['folder'])
    if root.resolve(strict=True)!=root or not root.is_dir():raise OSError()
    candidates=[]
    for p,s in files(root):
        key=digest(p.name)
        if (key not in state['seen'] and state['since']<s.st_mtime_ns<=time.time_ns()
                and 0<s.st_size<=LIMIT):
            candidates.append((p,s,key))
    if candidates: time.sleep(.4)
    for p,s,key in sorted(candidates,key=lambda x:x[1].st_mtime_ns)[:32]:
        if len(state['queue'])>=40:break
        def same(t):
            return os.path.samestat(s,t) and (s.st_size,s.st_mtime_ns)==(t.st_size,t.st_mtime_ns)
        try:
            if not same(p.lstat()) or p.resolve()!=p:continue
            with p.open('rb') as stream:
                if not same(os.fstat(stream.fileno())):continue
                data=stream.read(LIMIT+1)
                if len(data)!=s.st_size or not same(os.fstat(stream.fileno())):continue
            summary=parse(data.decode('utf-8-sig',errors='replace'))
        except OSError:continue
        state['seen'].append(key)
        if not summary:continue
        day=int(time.time()//86400)
        fingerprint=digest(json.dumps(summary,sort_keys=True))
        if state['daily'].get(fingerprint)==day or any(q['summary']==summary for q in state['queue']):continue
        state['daily'][fingerprint]=day
        state['queue'].append(dict(summary=summary,event=secrets.token_hex(32),
            approved=state['mode']=='auto' and summary['evidence']=='load',day=day))


def run(base,cmd,*args,sender=post):
    folder=base.resolve()/'Incidents'
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=folder/'settings.json'
    if folder.is_symlink() or path.is_symlink():raise ValueError()
    def load():
        return json.loads(path.read_bytes()) if path.exists() else {'mode':'off','queue':[]}
    def result(s):
        items=[]
        for q in s['queue']:
            if q['approved']:continue
            r=q['summary']
            label='크래시 관련 가능성 · 스택에 등장' if r['evidence']=='frame' else '로드 실패 · 로더 명시'
            items.append(dict(id=q['event'],name=r['mod'],action='review',token='',
                detail=f"{label}\n{r['mod']} v{r['version']}\n{r['platform']} · GD {r['gd']} · Geode {r['geode']}"))
        return dict(items=items,message=s['mode'],archive=s.get('folder'),page=len(s['queue']))
    with exclusive(folder):
        state=load()
        if cmd=='off':
            path.unlink(missing_ok=True)
            return result(load())
        if cmd in ('review','auto'):
            root=Path(args[0]).resolve(strict=True)
            if not root.is_dir():raise ValueError()
            state=dict(mode=cmd,folder=str(root),since=time.time_ns(),seen=[digest(p.name) for p,_ in files(root)],
                       queue=[],daily=state.get('daily',{}))
            store(path,state)
            return result(state)
        if state['mode'] not in ('review','auto') or cmd=='state':return result(state)
        if cmd not in ('scan','accept','skip'):raise ValueError()
        day=int(time.time()//86400)
        state['daily']={k:v for k,v in state['daily'].items() if v==day}
        state['queue']=[q for q in state['queue'] if 0<=day-q['day']<7]
        try:
            if cmd=='scan':collect(state)
            else:
                for q in list(state['queue']):
                    if q['event']==args[0] and not q['approved']:
                        if cmd=='accept':q['approved']=True
                        else:state['queue'].remove(q)
        except OSError:
            path.unlink(missing_ok=True)
            return result(load())
        store(path,state)
        todo=[q for q in state['queue'] if q['approved'] and (cmd=='scan' or q['event']==args[0])][:8]
    for q in todo:
        with exclusive(folder):
            current=load()
            if q not in current['queue']:break
            root=Path(current['folder'])
            if not root.is_dir() or not os.access(root,os.R_OK):
                path.unlink(missing_ok=True)
                break
        try:
            summary=q['summary']
            fields={'platform':PLATFORM,'gd':V+'|unknown','geode':V,'mod':ID,'version':V,'evidence':'load|frame'}
            if not all(re.fullmatch(rule,summary[k]) for k,rule in fields.items()):continue
            if not re.fullmatch('[a-f0-9]{64}',q['event']):continue
            if not sender(dict({k:summary[k] for k in fields},event=q['event']),ENDPOINT):break
        except Exception:break
        with exclusive(folder):
            current=load()
            if q in current['queue']:
                current['queue'].remove(q)
                store(path,current)
    return result(load())
