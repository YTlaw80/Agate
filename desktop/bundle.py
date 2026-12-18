"""Build a relocatable runtime from verified python-build-standalone archives."""
import tarfile, hashlib, json, shutil, subprocess, tempfile, zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

here=Path(__file__).resolve().parent
cache=here/'runtime-cache'

def stage(root,key):
    # Re-extract a clean set of inputs, never copy from the developer's Python prefix.
    meta=json.loads((here/'runtime-lock.json').read_text())[key]
    full=key.endswith('-notices')
    archive=cache/key/('python.tar.zst' if full else 'python.tar.gz')
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=meta['sha256']:
        raise ValueError('unexpected archive hash '+key)
    out=root/key
    out.mkdir()
    if full and not hasattr(tarfile, 'ZstandardError') and not hasattr(tarfile.TarFile, 'zstopen'):
        subprocess.run(['tar','-xf',archive,'-C',out,'python/licenses'],check=True)
    else:
        with tarfile.open(archive, 'r:*') as src:
            selected = (m for m in src if m.name.startswith('python/licenses/')) if full else None
            src.extractall(out, members=selected, filter='data')
    return out/'python'

def include(path):
    omit={'__pycache__','test','tests','idlelib','site-packages','ensurepip','turtledemo','tkinter','lib-dynload','pydoc_data'}
    return path.suffix=='.py' and omit.isdisjoint(path.parts) and not path.name.startswith(('test_','_test'))

def combine(args):
    left,right,dest=args
    dest.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(['lipo','-create',left,right,'-output',dest],check=True)
    subprocess.run(['codesign','-f','-s','-','--timestamp=none',dest],check=True,stderr=subprocess.PIPE)

def bundle(dest,win):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        stage_dir=root/'runtime'
        stage_dir.mkdir()
        notices=stage(root,'win-notices' if win else 'mac-notices')/'licenses'
        shutil.copytree(notices,stage_dir/'licenses')
        (stage_dir/'NOTICE.txt').write_text('CPython 3.14.11 · python-build-standalone 20261215\nhttps://github.com/astral-sh/python-build-standalone/releases/tag/20261215\nAgate bundles a subset of the standard library and extension modules for offline use. The macOS executables combine native arm64 and x86_64 slices. See LICENSE.txt and licenses/ for applicable notices.\n')
        primary=stage(root,'win' if win else 'arm64')
        std=primary/('Lib' if win else 'lib/python3.14')
        shutil.copyfile((primary if win else std)/'LICENSE.txt',stage_dir/'LICENSE.txt')
        if win:
            # _pth confines imports to bundled paths even if the registry contains another Python.
            (stage_dir/'python314._pth').write_bytes(b'python314.zip\r\nDLLs\r\n.\r\n')
            for name in ['pythonw.exe','python.exe','python314.dll','python3.dll','vcruntime140.dll','vcruntime140_1.dll']:
                shutil.copyfile(primary/name,stage_dir/name)
            dlls=stage_dir/'DLLs'
            dlls.mkdir()
            for p in (primary/'DLLs').iterdir():
                if p.is_file() and not p.name.startswith(('_test','xxlimited','_ctypes_test','_remote_debugging','_sqlite3','sqlite3')):
                    shutil.copyfile(p,dlls/p.name)
            shutil.copytree(primary/'tcl',stage_dir/'tcl',ignore=shutil.ignore_patterns('demos'))
        else:
            other=stage(root,'x86_64')
            paths=[Path('bin/python3.14')]
            for p in sorted((std/'lib-dynload').glob('*.so')):
                if not p.name.startswith(('_tkinter','_xx','xx','_remote_debugging','_sqlite3','_dbm','_curses','readline')):
                    paths.append(p.relative_to(primary))
            with ThreadPoolExecutor(5) as pool:
                list(pool.map(combine,[(primary/p,other/p,stage_dir/p) for p in paths]))
        lib=stage_dir if win else stage_dir/'lib'
        # Store the library uncompressed inside the ZIP so bootstrapping needs no zlib extension.
        with zipfile.ZipFile(lib/'python314.zip','w') as archive:
            for f in sorted(std.rglob('*.py')):
                rel=f.relative_to(std)
                if include(rel) or (win and rel.parts[0]=='tkinter' and 'test' not in rel.parts):
                    archive.write(f,rel)
        if dest.exists():
            if dest.name!='runtime' or here/'out' not in dest.resolve().parents: raise ValueError(dest)
            shutil.rmtree(dest)
        shutil.copytree(stage_dir,dest)
    return sorted(p for p in dest.rglob('*') if p.is_file())
