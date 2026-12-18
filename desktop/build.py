"""Build the native package for this machine without a game installation."""
import hashlib
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import zipfile

from bundle import bundle
from fetch import prepare

ROOT = Path(__file__).resolve().parent
VERSION = (ROOT/'version.txt').read_text().strip()
WIN = sys.platform == 'win32'
PLATFORM = 'win' if WIN else 'mac'
OUTPUT = ROOT/'out'/PLATFORM


def run(*args):
    subprocess.run(args, check=True)


def render(source, target):
    target.write_text(source.read_text(encoding='utf-8').replace('@VERSION@', VERSION),
                      encoding='utf-8')


def compile_mac(contents):
    (contents/'MacOS').mkdir(parents=True)
    src = ROOT/'out/main.swift'
    render(ROOT/'main.swift', src)
    bins = []
    for arch in ['arm64', 'x86_64']:
        binary = ROOT/'out'/arch
        run('swiftc', '-O', '-target', arch+'-apple-macos14.0', '-module-cache-path',
            ROOT/'out/swift-cache', src, '-o', binary)
        bins.append(binary)
    run('lipo', '-create', *bins, '-output', contents/'MacOS/Agate')
    (contents/'Info.plist').write_bytes(plistlib.dumps(dict(
        CFBundleIdentifier='com.ytlaw80.agate', CFBundleName='Agate',
        CFBundleExecutable='Agate', CFBundlePackageType='APPL',
        CFBundleShortVersionString=VERSION, CFBundleVersion='1',
        LSMinimumSystemVersion='14.0', NSHighResolutionCapable=True)))


def compile_win(app):
    run('cl.exe', '/nologo', '/O2', '/GS-', '/c', 'launcher.c', '/Foout/launcher.obj')
    run('link.exe', '/nologo', '/entry:entry', '/nodefaultlib', '/subsystem:windows',
        '/machine:x64', '/dynamicbase', '/nxcompat', '/out:'+str(app/'Agate.exe'),
        'out/launcher.obj', 'kernel32.lib', 'user32.lib', 'advapi32.lib')


def main():
    os.chdir(ROOT)
    if sys.platform not in ('win32','darwin') or not re.fullmatch(r'\d+\.\d+\.\d+', VERSION):
        raise SystemExit('Use Windows x64 or macOS and a numeric version.txt')
    if "VERSION = '"+VERSION+"'" not in Path('core/agate.py').read_text(encoding='utf-8'):
        raise SystemExit('Update core/agate.py and version.txt together')
    prepare(WIN)
    if OUTPUT.exists():
        if OUTPUT.resolve() != OUTPUT:
            raise ValueError('Unexpected output path')
        shutil.rmtree(OUTPUT)
    app = OUTPUT/('Agate' if WIN else 'Agate.app/Contents')
    core = app/('core' if WIN else 'Resources')
    (core/'data').mkdir(parents=True)
    for f in ('agate.py','desktop.py','port_session.py','package_scan.py',
              'compatibility.py','first_run.py','incidents.py','report.html','catalog.json'):
        shutil.copyfile(Path('core')/f, core/f)
    shutil.copyfile(Path('core/data')/(PLATFORM+'.json'), core/'data/2.2091.json')
    render(ROOT/(PLATFORM+'-readme.txt'), OUTPUT/'README.txt')
    for f in ('LICENSE','THIRD_PARTY.md','PRIVACY.md'):
        shutil.copyfile(ROOT.parent/f, OUTPUT/f)
    if WIN:
        render(ROOT/'core/windows.py', core/'windows.py')
        compile_win(app)
    else:
        compile_mac(app)
    bundle((app if WIN else core)/'runtime', WIN)
    if not WIN:
        run('codesign','--force','--sign','-','--timestamp=none',app.parent)
        run('codesign','--verify','--strict',app.parent)
    tag = 'Windows-x64' if WIN else 'macOS-Universal'
    archive = ROOT/'dist'/f'Agate-{VERSION}-{tag}.zip'
    archive.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for path in sorted(OUTPUT.rglob('*')):
            if path.is_symlink() or path.suffix in {'.geode','.log','.pdb','.pyc','.keystore'}:
                raise ValueError(path)
            if path.is_file() and not path.name.startswith(('._','.DS_Store')):
                out.write(path, path.relative_to(OUTPUT))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError('Bad ZIP')
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name
    archive.with_suffix('.zip.sha256').write_text(checksum+'\n',encoding='ascii')
    print(checksum)


if __name__ == '__main__':
    main()
