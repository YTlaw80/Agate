import hashlib
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from agate import compare_previews, recent_log, save_state, write_reports
from compatibility import inspect, resolve, satisfies
from package_scan import hooks, native_image, read_bindings, read_supplement


def image(cpu=0x0100000C):
    return struct.pack('<II', 0xFEEDFACF, cpu)+bytes(24)


def marker(n):
    return f'[GEODE_MODIFY_NAME] Menu::init [GEODE_MODIFY_ADDRESS] base::get() + {hex(n)} [GEODE_MODIFY_END]'.encode()


class ScannerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(gd='2.2091', geode='6.1.0', platform='mac-arm')

    def mod(self, k='a', binary=image(), disabled=None, **opts):
        path = self.root / f'{k}.geode'
        meta = dict(id='test.'+k, name=k, version='1.0.0', geode='6.0.0-beta.1', gd={'mac':'2.2091'})
        meta.update(opts)
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('mod.json',json.dumps(meta))
            if binary is not None:
                z.writestr(meta['id']+'.dylib',binary)
        snapshot = path.read_bytes()
        row = inspect(path,self.env,None,disabled or set())
        self.assertEqual(snapshot,path.read_bytes())
        return row

    def test_zstd_stream_window_and_output_limit(self):
        if hasattr(zipfile, 'ZIP_ZSTANDARD'):
            from package_scan import member
            body = b'abc' * 100000
            with zipfile.ZipFile(self.root/'sample.zip','w',compression=zipfile.ZIP_ZSTANDARD) as z:
                z.writestr('chunk',body)
            with zipfile.ZipFile(self.root/'sample.zip') as z:
                self.assertEqual(member(z,'chunk',len(body)),body)
                with self.assertRaises(ValueError):
                    member(z,'chunk',40)
            return
        try:
            import zstandard as zstd
        except ImportError:
            self.skipTest('python-zstandard unavailable')
        from package_scan import zstd_decode
        encoder = zstd.ZstdCompressor(level=10).compressobj()
        body = b'abc' * 100000
        frame = encoder.compress(body) + encoder.flush()
        self.assertGreater(zstd.get_frame_parameters(frame).window_size, 131072)
        self.assertEqual(zstd_decode(frame, len(body)), body)
        self.assertEqual(zstd_decode(frame, 40), body[:41])

    def test_version_conditions(self):
        self.assertFalse(satisfies('2.0.0','>=1.1.0'))
        self.assertTrue(satisfies('1.1.0','1.1.0-beta.1'))
        self.assertTrue(satisfies('1.0.0','*'))
        self.assertFalse(satisfies('1.0.0-beta.1','1.0.0'))

    def test_loader_and_gd(self):
        rows=resolve([self.mod(), self.mod('b',geode='6.2.0'), self.mod('c',gd={'mac':'2.2081'}),
                      self.mod('d',gd={'mac':'*'}), self.mod('e',geode='5.0.0')])
        self.assertEqual([r['status'] for r in rows],['match','blocked','blocked','review','blocked'])

    def test_unreadable(self):
        p=self.root/'broken.geode'
        p.write_bytes(b'bad')
        rows=resolve([inspect(p,self.env,None,None),self.mod(),self.mod('b',version='x')])
        self.assertEqual([r['status'] for r in rows],['error','match','error'])

    def test_binary(self):
        rows=resolve([self.mod(binary=image(0x01000007)),self.mod('b',binary=None),self.mod('c',binary=b'bad')])
        self.assertEqual([r['status'] for r in rows],['blocked','blocked','error'])

    def test_fat_slice(self):
        a=image()+marker(1)
        b=image(0x01000007)+marker(2)
        fat=struct.pack('>II',0xcafebabe,2)+struct.pack('>IIIII',0x0100000c,0,48,len(a),0)+struct.pack('>IIIII',0x01000007,0,48+len(a),len(b),0)+a+b
        self.assertEqual(native_image(fat,'mac-arm'),a)
        self.assertEqual(native_image(fat,'mac-intel'),b)

    def test_reference(self):
        p=self.root/'ref.json'
        p.write_text(json.dumps(dict(classes=[dict(name='Menu',functions=[dict(name='init',bindings={'m1':1})])])))
        t=read_bindings(p,'mac-arm')
        self.assertEqual(hooks(marker(1),t)[0]['comparison'],'same')
        self.assertEqual(hooks(marker(2),t)[0]['comparison'],'different')
        self.assertEqual(hooks(marker(2),{'Menu::init':{1,3}})[0]['comparison'],'different')
        self.assertEqual(hooks(marker(1),None)[0]['comparison'],'unchecked')

    def test_overload_requires_unique_offset(self):
        name = 'Menu::init'
        h = hooks(marker(2), {name: [1,2,3]})[0]
        self.assertEqual((h['comparison'],h['candidates']),('same',3))
        self.assertEqual(hooks(marker(2), {name:[2,2]})[0]['comparison'],'ambiguous')
        self.assertEqual(hooks(marker(2), {'Other::init':[2]})[0]['comparison'],'unknown')

    def test_supplement_never_overwrites(self):
        base = self.root/'base.json'
        base.write_bytes(b'{}')
        path = self.root/'extra.json'
        path.write_text(json.dumps(dict(gd='2.2091',platform='mac-arm',revision='a'*40,
            base_sha256=hashlib.sha256(base.read_bytes()).hexdigest(),missing={'Menu::init':2})))
        extra = read_supplement(path,base,'2.2091','mac-arm')
        self.assertEqual(hooks(marker(2),{},extra)[0]['comparison'],'same')
        self.assertEqual(hooks(marker(1),{},extra)[0]['comparison'],'different')
        self.assertEqual(hooks(marker(2),{'Menu::init':[1]},extra)[0]['comparison'],'different')
        for gd,target in [('2.2091','mac-intel'),('2.21','mac-arm')]:
            with self.assertRaises(ValueError):
                read_supplement(path,base,gd,target)
        base.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            read_supplement(path,base,'2.2091','mac-arm')

    def trial(self, binary, **opts):
        table={'Menu::init':[1]}
        self.mod('old',id='test.a',binary=image()+marker(2))
        rows=resolve([inspect(self.root/'old.geode',self.env,table,set())])
        self.mod('new',binary=binary,**opts)
        (self.root/'new.geode').replace(self.root/'test.a.geode')
        before=json.dumps(rows,sort_keys=True)
        compare_previews(rows,self.root,self.env,table,set(),None)
        outcome=rows[0].pop('preview')
        self.assertEqual(before,json.dumps(rows,sort_keys=True))
        return outcome

    def test_preview_is_separate(self):
        trial=self.trial(image()+marker(1),id='test.a')
        self.assertEqual(trial['status'],'match')
        self.assertEqual(trial['resolved'],['Menu::init'])

    def test_preview_cannot_hide_missing_hook_or_dependency(self):
        self.assertEqual(self.trial(image(),id='test.a')['status'],'review')
        self.assertEqual(self.trial(image()+marker(1),id='test.a',dependencies={'test.b':'*'})['status'],'review')

    def test_preview_wrong_id_or_version(self):
        self.assertEqual(self.trial(image()+marker(1),id='test.b')['status'],'review')
        self.assertEqual(self.trial(image()+marker(1),id='test.a',version='2.0.0')['status'],'review')

    def test_dependency_chain(self):
        a=self.mod(dependencies={'test.b':'1.0.0'})
        b=self.mod('b',dependencies={'test.c':'*'})
        c=self.mod('c',disabled={'test.c'})
        self.assertEqual([r['status'] for r in resolve([a,b,c])],['blocked','blocked','match'])

    def test_optional_platform(self):
        a=self.mod(dependencies={'test.b':dict(required=False,version='*'),
                                 'test.c':dict(platforms=['android'],version='*')})
        self.assertEqual(resolve([a])[0]['status'],'match')
        self.assertEqual(len(a['dependencies']),1)

    def test_conflict_duplicate(self):
        a=self.mod(incompatibilities={'test.b':'>=1.0.0'})
        self.assertEqual(resolve([a,self.mod('b')])[0]['status'],'blocked')
        self.assertEqual(resolve([self.mod(),self.mod()])[0]['status'],'review')

    def test_log_and_save(self):
        (self.root/'logs').mkdir()
        (self.root/'logs'/'a.log').write_text('Running Geode v6.1.0 in Geometry Dash v2.2091 on MacArm')
        self.assertEqual(recent_log(self.root)['gd'],'2.2091')
        p=self.root/'saved.json'
        p.write_text('{"should-load-test.a":false,"private":"ignored"}')
        self.assertEqual(save_state(p),{'test.a'})

    def test_report_escaping(self):
        value='</script><script>alert(1)</script>'
        write_reports({'name':value},self.root)
        self.assertNotIn(value,(self.root/'agate.html').read_text(encoding='utf-8'))
        self.assertEqual(json.loads((self.root/'agate.json').read_bytes())['name'],value)


if __name__ == '__main__':
    unittest.main()
