"""Run the bundled interpreter against synthetic input. No game required."""
import io
from pathlib import Path
import platform
import sys
import zipfile

win=sys.platform=='win32'
target='win' if win else 'mac-arm'
base=Path(__file__).resolve().parent/'out'/('win/Agate' if win else 'mac/Agate.app/Contents')
core=base/('core' if win else 'Resources')
runtime=(base if win else core)/'runtime'
assert all(Path(p).resolve().is_relative_to(runtime) for p in sys.path),sys.path
sys.path.insert(0,str(core))
import desktop
import package_scan

assert desktop.dispatch('discover',target)['items']
assert package_scan.read_bindings(core/'data/2.2091.json',target)
if win:
    import tkinter
    root=tkinter.Tk()
    root.withdraw()
    root.update()
    root.destroy()

buf=io.BytesIO()
with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_ZSTANDARD) as archive:
    archive.writestr('mod.json',b'{}')
with zipfile.ZipFile(buf) as archive:
    assert package_scan.member(archive,'mod.json',1024)==b'{}'
print('Agate bundled runtime OK',platform.machine(),sys.version)
