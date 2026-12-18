"""Only inert ELF headers. No real game or mod files."""
import json
import sys
import zipfile
from pathlib import Path

for abi, bits, cpu in [('android64', 2, 183), ('android32', 1, 40)]:
    dest = Path(sys.argv[1]) / abi
    dest.mkdir()
    meta = dict(id='test.fixture', name='Example', version='1.0.0',
                geode='6.1.0', gd={'android': '2.2091'})
    header = bytearray(64)
    header[:7] = b'\x7fELF' + bytes([bits, 1, 1])
    header[16:20] = bytes([3, 0, cpu, 0])
    with zipfile.ZipFile(dest/'test.fixture.geode', 'w') as archive:
        archive.writestr('mod.json', json.dumps(meta))
        archive.writestr(f'test.fixture.{abi}.so', header)
