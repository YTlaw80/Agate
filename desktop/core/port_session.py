"""Portable, reversible Agate sessions. Standard library only. No commands from manifests."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

LIMIT = 96 << 20


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, limit=LIMIT):
    info = path.lstat()
    require(path.absolute() == path.resolve() and stat.S_ISREG(info.st_mode)
            and info.st_nlink == 1 and 0 < info.st_size <= limit, 'unsafe file: '+path.name)
    with path.open('rb') as stream:
        data = stream.read(limit+1)
        require(os.path.samestat(info,os.fstat(stream.fileno())) and len(data)==info.st_size
                and os.path.samestat(info,path.lstat()),'file changed: '+path.name)
    return data


def metadata(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        require(z.namelist().count('mod.json')==1 and z.getinfo('mod.json').file_size <= 1<<20,
                'invalid manifest')
        return json.loads(z.read('mod.json').decode('utf-8-sig'))


def load_plan(data, trusted_digest, platform):
    require(sha(data)==trusted_digest,'unapproved plan')
    plan=json.loads(data)
    require(plan['target']==dict(gd='2.2091',geode='6.1.0',platform=platform)
            and platform in ('win','mac-intel','mac-arm'),'incorrect target')
    require(all(re.fullmatch(r'[a-z0-9_-]+\.[a-z0-9_.-]+',mid)
                for mid in [plan['id'],*plan['dependencies']]),'invalid mod ID')
    require(plan['candidate']!=plan['original'] and all(re.fullmatch('[a-f0-9]{64}',v)
            for v in [plan['original'],plan['candidate'],*plan['dependencies'].values()]),'invalid hashes')
    return plan


def stopped():
    if sys.platform=='darwin':
        rc=subprocess.run(['/usr/bin/pgrep','-ix','Geometry Dash'],stdout=subprocess.DEVNULL,timeout=8).returncode
        require(rc==1,'game busy or process check failed')
    elif sys.platform=='win32':
        tasks=subprocess.check_output([str(Path(os.environ['SystemRoot'])/'System32/tasklist.exe'),
                                       '/FO','CSV','/NH'],timeout=15,creationflags=0x08000000).lower()
        require(b'tasklist.exe' in tasks and b'geometrydash.exe' not in tasks,'game busy or process check failed')
    else:
        raise ValueError('unsupported OS')


def sync_dir(path):
    if os.name=='posix':
        fd=os.open(path,os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def write(path, data, mode=0o600):
    with path.open('xb') as stream:
        if os.name=='posix':
            os.fchmod(stream.fileno(), mode & 0o644)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(path.parent)


def identify(mods, plan):
    rows={}
    for path in mods.iterdir():
        if path.suffix.lower()!='.geode':
            continue
        data=read(path)
        mid=metadata(data)['id']
        require(mid not in rows,'duplicate mod ID')
        rows[mid]=(path,sha(data))
    for mid,expected in plan['dependencies'].items():
        require(mid in rows and rows[mid][1]==expected,'missing or changed dependency: '+mid)
    require(plan['id'] in rows and rows[plan['id']][1]==plan['original'],'exact original not found')
    return rows[plan['id']][0], rows


class Session:
    def __init__(self, mods, vault, plan, quiet=stopped):
        self.mods, self.vault, self.plan, self.quiet=mods, vault, plan, quiet
        require(mods.resolve()==mods and mods.is_dir() and vault.resolve()==vault
                and not vault.is_relative_to(mods),'unsafe folder')
        vault.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.pending=vault/'pending.json'
        self.backup=vault/(plan['original']+'.backup')

    def replace(self, path, before, data, expected, guard):
        require(sha(data)==expected,'staged hash mismatch')
        # A temporary .tmp is invisible to Geode's package scanner.
        fd,name=tempfile.mkstemp(dir=self.mods,prefix='.agate-',suffix='.tmp')
        tmp=Path(name)
        try:
            with os.fdopen(fd,'wb') as stream:
                stream.write(data)
                if os.name=='posix':
                    os.fchmod(stream.fileno(),path.stat().st_mode & 0o644)
                stream.flush()
                os.fsync(stream.fileno())
            require(sha(read(tmp))==expected,'temporary copy changed')
            guard()
            self.quiet()
            require(self.mods.resolve()==self.mods and sha(read(path))==before,'target changed')
            os.replace(tmp,path)
            sync_dir(self.mods)
            require(sha(read(path))==expected,'replacement not verified')
        finally:
            if tmp.exists():
                tmp.unlink()

    def recover(self):
        self.quiet()
        if not os.path.lexists(self.pending):
            return False
        rec=json.loads(read(self.pending,16384))
        plan=self.plan
        require(rec['mods']==str(self.mods) and rec['id']==plan['id']
                and rec['before']==plan['original'] and rec['after']==plan['candidate']
                and Path(rec['name']).name==rec['name'] and rec['name'].lower().endswith('.geode'),
                'wrong recovery record')
        target=self.mods/rec['name']
        data=read(self.backup)
        require(sha(data)==rec['before'],'backup changed')
        now=sha(read(target))
        if now!=rec['before']:
            require(now==rec['after'],'unknown change, preserving files and journal')
            self.replace(target,now,data,rec['before'],lambda:None)
        require(sha(read(target))==rec['before'],'restore failed')
        self.pending.unlink()
        sync_dir(self.vault)
        return True

@contextmanager
def exclusive(vault):
    """Keep another CLI invocation from restoring between replacement and launch."""
    path=vault/'session.lock'
    require(path.resolve()==path,'unsafe lock path')
    with path.open('a+b') as stream:
        info=os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and
                os.path.samestat(info,path.lstat()),'unsafe session lock')
        try:
            if os.name=='nt':
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError('another session is running or lock unavailable') from exc
        yield  # OS releases the lock even on process termination.
