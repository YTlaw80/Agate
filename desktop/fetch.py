"""Fetch pinned release archives, verify the SHA-256 before unpacking."""
import sys, json, subprocess, hashlib, concurrent.futures
from pathlib import Path
def fetch(item):
    key, meta = item
    assert meta['url'].startswith('https://github.com/astral-sh/python-build-standalone/releases/download/')
    dst = Path('runtime-cache') / key
    dst.mkdir(parents=True,exist_ok=True)
    archive = dst/('python.tar.zst' if key.endswith('-notices') else 'python.tar.gz')
    if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest()!=meta['sha256']:
        subprocess.run(['curl','-q','-fsSL','--proto','=https','--retry','2','-o',str(archive),meta['url']],check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=meta['sha256']:
        raise ValueError(key)
    print(key,'verified')
def prepare(win):
    lock=json.loads(Path('runtime-lock.json').read_bytes())
    keys=['win','win-notices'] if win else ['arm64','x86_64','mac-notices']
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch,[(key,lock[key]) for key in keys]))
if __name__=='__main__':
    prepare(sys.platform=='win32')
