"""Public Agate manager. Local inspection, verified downloads and reversible changes."""
from pathlib import Path
import sys, os, json, hashlib, subprocess, re, tempfile, io, zipfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import agate, compatibility as compat
from package_scan import member
from port_session import Session, read, write, sha, require, exclusive, stopped, sync_dir
from urllib.parse import urlencode

HOME = Path(os.environ['LOCALAPPDATA']) if os.name == 'nt' else Path.home()/'Library/Application Support'
BASE = HOME/'Agate/Desktop'
DEFAULT, _, PLATFORM = agate.defaults()
SITE = 'https://agate.ytlaw80.com'
LABEL = {'mac-intel':'MacIntel','mac-arm':'MacArm','win':'Win'}
CATALOG = json.loads((ROOT/'catalog.json').read_bytes())
VERSIONS = ('2.2081','2.2074','2.206','2.204')
PAGE = 20
API = 'https://api.geode-sdk.org/v1/mods'
CDN = 'https://cdn.geode-sdk.org/mods'
ID = re.compile(r'[a-z0-9_-]+\.[a-z0-9_-]+')
SHA = re.compile('[a-f0-9]{64}')

def download(url, limit):
    curl = str(Path(os.environ['SystemRoot'])/'System32/curl.exe') if os.name=='nt' else '/usr/bin/curl'
    with tempfile.TemporaryFile() as f:
        result = subprocess.run([curl,'-q','-fsS','--proto','=https','--max-time','45','--max-filesize',str(limit),
            '--',url], stdout=f,stderr=subprocess.PIPE,timeout=50,creationflags=0x08000000 if os.name=='nt' else 0)
        f.seek(0)
        blob=f.read(limit+1)
    require(result.returncode==0 and 0<len(blob)<=limit,'다운로드 실패 · 인터넷 연결 또는 배포 상태를 확인하세요.')
    return blob

def catalog(platform):
    require(platform in LABEL, '지원하지 않는 플랫폼')
    group = {f['id']:(None,f) for f in CATALOG if f['platform']==platform}
    return group, {k:'기능 확인 · '+v['license'] for k,(_,v) in group.items()}

def port_item(mid, row, notes):
    detail = notes.get(mid, '대상 파일 정적 검사 · 동일 파일 실행 미확인')
    if row['dependencies']:
        detail += '\n필수 모드  ' + ', '.join(row['dependencies'])
    return dict(id=mid, name=row['name'], version=row['version'].removeprefix('v'),
                original=row['originalHash'], token=row['sha256'], action='port', detail=detail)


def identity(mid, version, sha):
    return (all(isinstance(x, str) and len(x) <= 128 for x in (mid, version, sha))
            and ID.fullmatch(mid) and re.fullmatch(r'[0-9]+(?:\.[0-9]+){2}(?:-[a-zA-Z0-9.-]+)?', version) and SHA.fullmatch(sha))


def payload(url):
    result = json.loads(download(url, 4 << 20))
    require(not result.get('error') and isinstance(result.get('payload'), dict), 'Geode 응답 오류')
    return result['payload']


def accepted(v, mid):
    return (isinstance(v, dict) and v.get('mod_id') == mid and v.get('status') == 'accepted'
            and identity(mid, v.get('version'), v.get('hash')) and isinstance(v.get('gd'), dict)
            and isinstance(v.get('name'), str) and isinstance(v.get('geode'), str))


def search(platform, gd, page, query):
    require(gd in VERSIONS and 1 <= page <= 1000 and len(query) <= 100, '검색 조건 확인 필요')
    group, notes = catalog(platform)
    params = dict(gd=gd, platforms=platform, per_page=PAGE, page=page)
    if query.strip():
        params['query'] = query.strip()
    data = payload(API + '?' + urlencode(params))
    items = {}
    for mod in data['data']:
        mid = mod['id']
        for v in mod['versions']:
            if not accepted(v, mid) or v['gd'].get(platform) != gd or mid in items:
                continue
            row = group[mid][1] if mid in group else None
            if row and row['originalHash'] == v['hash'] and row['version'].removeprefix('v') == v['version']:
                items[mid] = port_item(mid, row, notes)
            else:
                detail = f"원본 GD {gd} · Geode {v['geode'][:36]} · 이식 및 실행 미검증"
                if row:
                    detail += '\nAgate 이식본과 원본 버전 또는 파일이 다릅니다.'
                items[mid] = dict(id=mid, name=v['name'][:120], version=v['version'],
                                  original=v['hash'], token='', action='candidate', detail=detail)
    return dict(items=list(items.values()), page=page, more=page*PAGE < data['count'])


def original(mid, version, sha, platform, gd):
    url = f'{API}/{mid}/versions/{version}'
    v = payload(url)
    require(v.get('status') != 'unlisted',
            '이 원본은 Geode 공개 목록에서 내려갔습니다. 다른 버전은 Geode 구버전 검색에서 확인하세요.')
    require(accepted(v, mid) and v['version'] == version and v['hash'] == sha
            and v.get('download_link') == url + '/download', 'Geode 배포 정보 변경 · 다시 검색하세요.')
    if gd:
        require(gd in VERSIONS and v['gd'].get(platform) == gd, '원본 GD 또는 플랫폼 불일치')
    # Never follow redirects or use an arbitrary URL from an index entry.
    blob = download(f'{CDN}/{mid}/{version}/{mid}.geode', 64 << 20)
    require(hashlib.sha256(blob).hexdigest() == sha, '원본 SHA-256 불일치')
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        require(len(names) <= 20000 and len(names) == len(set(names)), '압축 항목 중복 또는 개수 초과')
        meta = json.loads(member(z, 'mod.json', 1 << 20).decode('utf-8-sig'))
        require(meta['id'] == mid and meta['version'].removeprefix('v') == version,
                '원본 패키지 ID 또는 버전 불일치')
        if gd:
            key = 'android' if platform.startswith('android') else platform.split('-')[0]
            declared = meta['gd']
            require((declared.get(key) if isinstance(declared, dict) else declared) == gd, '원본 GD 불일치')
    return blob



def command(args):
    action, platform, *rest = args
    if action == 'discover' and not rest:
        group, notes = catalog(platform)
        items = [port_item(mid, row, notes) for mid, (_, row) in group.items()]
        return dict(items=sorted(items, key=lambda r:r['name'].casefold()))
    if action == 'search' and len(rest) == 3:
        return search(platform, rest[0], int(rest[1]), rest[2])
    if action == 'download' and len(rest) in (4, 5):
        return save(platform, *rest)
    raise ValueError('구버전 모드 검색 명령 확인 필요')


def fetch_port(row):
    digest=row['sha256']
    blob=download(f"{SITE}/ports/{digest[:16]}/{row['id']}.geode",row['size'])
    require(len(blob)==row['size'] and sha(blob)==digest,'이식본 SHA-256 불일치')
    return blob

def save(platform,kind,mid,version,digest,gd=''):
    require(identity(mid,version,digest),'잘못된 파일 정보')
    group,_=catalog(platform)
    if kind=='candidate':
        require(gd in VERSIONS,'원본 GD 확인 필요')
        blob=original(mid,version,digest,platform,gd)
    else:
        row=group[mid][1]
        require(row['version']==version and kind in ('port','original'),'목록 변경')
        require(digest==row['sha256' if kind=='port' else 'originalHash'],'목록 지문 변경')
        blob=fetch_port(row) if kind=='port' else original(mid,version,digest,platform,'')
    dest=BASE/('Unverified' if kind=='candidate' else 'Downloads')/platform/digest
    require(dest.resolve()==dest,'링크된 경로에 저장할 수 없습니다.')
    dest.mkdir(parents=True,exist_ok=True,mode=0o700)
    file=dest/(mid+'.geode')
    if not file.exists(): write(file,blob)
    require(sha(read(file))==digest,'저장 파일이 다릅니다.')
    return dict(items=[],archive=str(file),message='저장 완료 · 게임에는 설치하지 않았습니다.')

def folder():
    pref=BASE/'mods.json'
    return Path(json.loads(pref.read_bytes())) if pref.is_file() else DEFAULT

def vault(mods,mid):
    return BASE/'Backups'/sha(str(mods).encode())[:20]/mid

def scan(mods):
    log=agate.recent_log(mods.parent)
    target=next((key for key,label in LABEL.items() if log and label==log['system'] and
        key.split('-')[0]==PLATFORM.split('-')[0]),PLATFORM)
    args=SimpleNamespace(mods=mods,platform=target,gd=None,geode=None,bindings=None,saved=None,previews=None)
    return agate.report(args)

def status(mods):
    rows=[]
    if not mods.is_dir():
        return dict(items=[],platform=PLATFORM,message='Geode의 mods 폴더를 선택하세요.')
    log=agate.recent_log(mods.parent)
    platform=next((k for k,v in LABEL.items() if log and v==log['system'] and k.split('-')[0]==PLATFORM.split('-')[0]),PLATFORM)
    for f in CATALOG:
        if f['platform'].split('-')[0]!=PLATFORM.split('-')[0]:continue
        mid=f['id']
        pending=vault(mods,mid)/'pending.json'
        restore=pending.exists()
        if not restore and platform!=f['platform']:continue
        rows.append(dict(id=mid,version=f['version'],name=f['name'],token=f['sha256'],
            action='restore' if restore else 'apply',detail='백업 있음 · 원본 복구 가능' if restore else
            '설치된 원본과 일치할 때만 적용 · '+(', '.join(f['dependencies']) or '필수 모드 없음')))
    return dict(items=rows,platform=platform,message='' if rows else '이 환경에 공개된 이식본이 없습니다. 호환성 분석과 검색은 사용할 수 있습니다.')

def check_install(mods, f, data):
    p=f['platform']
    game=mods.parent.parent
    require(mods.name=='mods' and mods.parent.name=='geode' and
            (game/('GeometryDash.exe' if p=='win' else 'MacOS/Geometry Dash')).is_file(),'게임의 geode/mods 폴더를 선택하세요.')
    logs=mods.parent/'logs'
    log=max(logs.glob('*.log'),key=lambda path:path.stat().st_mtime_ns,default=None)
    require(log and ('Running Geode v6.1.0 in Geometry Dash v2.2091 on '+LABEL[p]).encode() in read(log)[:8192],
            'GD 2.2091 · Geode 6.1.0 및 CPU가 일치하는 최근 실행 로그가 필요합니다.')
    paths=list(mods.glob('*.geode')) if os.name=='nt' else [x for x in mods.iterdir() if x.suffix.lower()=='.geode']
    found=[x for x in paths if x.stat().st_size<=96<<20 and sha(read(x))==f['originalHash']]
    require(len(found)==1,'이 버전의 정확한 원본 파일 한 개가 설치되어 있어야 합니다.')
    path=found[0]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        meta=json.loads(member(z,'mod.json',1<<20))
    require(meta['id']==f['id'] and meta['version'].removeprefix('v')==f['version']
            and meta['gd']=={p.split('-')[0]:'2.2091'} and meta['geode'].removeprefix('v')=='6.1.0','이식 대상 불일치')
    with tempfile.TemporaryDirectory() as tmp:
        staged=Path(tmp)/path.name
        staged.write_bytes(data)
        env=dict(platform=p,gd='2.2091',geode='6.1.0')
        disabled=agate.save_state(agate.defaults()[1])
        rows=compat.resolve([compat.inspect(staged if item==path else item,env,None,disabled) for item in paths])
        row=rows[paths.index(path)]
        require(not any(x['error'] for x in rows) and row['status']=='match' and row['enabled'] is not False,
                '적용 보류 · '+(' / '.join(row['issues']+row['warnings']) or '모드 분석 결과나 활성 상태를 확인하세요.'))
        require(not any(any(c['id']==row['id'] and c['breaking'] for c in x['conflicts']) for x in rows),
                '충돌 선언이 있어 적용할 수 없습니다.')
    return path

def change(action,mods,mid,token):
    f=next((r for r in CATALOG if r['id']==mid and r['sha256']==token and
            r['platform'].split('-')[0]==PLATFORM.split('-')[0]),None)
    require(f and action in ('apply','restore'),'공개된 이식본만 지원합니다.')
    stopped()
    directory=vault(mods,mid)
    plan=dict(id=mid,original=f['originalHash'],candidate=token)
    session=Session(mods,directory,plan)
    with exclusive(directory):
        if action=='restore':
            require(session.recover(),'복구할 백업 기록이 없습니다.')
            return dict(items=[],message='원본 복구 완료')
        require(not session.pending.exists(),'기존 복구 기록을 먼저 확인하세요.')
        data=fetch_port(f)
        path=check_install(mods,f,data)
        before=read(path)
        require(sha(before)==plan['original'],'원본 변경 감지')
        if not session.backup.exists():write(session.backup,before)
        def guard():
            require(sha(read(session.backup))==plan['original'],'백업 파일 검증 실패')
            require(check_install(mods,f,data)==path,'설치 변경 감지')
        guard()
        write(session.pending,json.dumps(dict(mods=str(mods),name=path.name,id=mid,before=plan['original'],after=token)).encode())
        session.replace(path,plan['original'],data,token,guard)
    return dict(items=[],message='이식본 적용 완료 · 원본 복구 가능')

def dispatch(action,*args):
    if action=='incidents':
        from incidents import run
        return run(BASE,*args)
    if action=='first-run':
        from first_run import update
        return dict(items=[],message=update(BASE,agate.VERSION,*args))
    if action in ('search','discover','download'):
        return command([action,*args])
    mods=folder()
    if action=='folder':
        mods=Path(args[0]).resolve(strict=True)
        require(mods.is_dir(),'올바른 폴더를 선택하세요.')
        BASE.mkdir(mode=0o700,exist_ok=True,parents=True)
        with tempfile.NamedTemporaryFile(dir=BASE,delete=False) as h:
            h.write(json.dumps(str(mods)).encode())
        os.replace(h.name,BASE/'mods.json')
    if action in ('status','folder'): return status(mods)
    if action=='scan':
        data=scan(mods)
        reports=BASE/'Reports'
        agate.write_reports(data,reports)
        return dict(items=[],archive=str(reports/'agate.html'),message='호환성 분석 완료')
    return change(action,mods,*args)

if __name__=='__main__':
    try: output=dispatch(*sys.argv[1:])
    except Exception as e: output=dict(items=[],error=str(e) or '요청을 처리할 수 없습니다.')
    print(json.dumps(output))
