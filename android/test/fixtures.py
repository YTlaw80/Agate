"""Create a pair of inert test archives, never include any real mod code."""
import json, sys, zipfile
from pathlib import Path
for name,mid,label in [('one.geode','test.alpha','Alpha'),('second.GEODE','test.beta','Beta')]:
    meta=dict(id=mid, name=label, version='1.0.0',geode='6.1.0',gd={'android':'2.2091'})
    if mid=='test.beta':meta['dependencies']={'geode.node-ids':'>=1.17.0'}
    header=bytearray(64)
    header[:7]=b'\x7fELF\x02\x01\x01'
    header[16:20]=b'\x03\x00\xb7\x00'
    with zipfile.ZipFile(Path(sys.argv[1])/name,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('mod.json',json.dumps(meta))
        z.writestr(mid+'.android64.so',header)
