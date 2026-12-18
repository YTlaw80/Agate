import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch
import incidents as i

LOG="""12:00:00 INFO  [Main] [Geode]: Running Geode v6.1.0 in Geometry Dash v2.2091 on Win
12:00:01 INFO  [Main] [Geode]: Loading mod test.demo v1.2.3
12:00:02 ERROR [Main] [Geode]: test.demo failed to load: /Users/SECRET/levels SECRET@example.org"""
CRASH="""== Geode Information ==
Loader Version: v6.1.0
== Exception Information ==
Faulty Mod: test.demo
== Stack Trace (the most important part) ==
- test.demo.dll + 0x1234 (SECRET)
== Installed Mods ==
x | [v1.2.3] test.demo
x | [v1.2.4] test.other"""

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.root=self.base/'logs'
        self.root.mkdir()
        self.send=Mock(return_value=True)

    def go(self,*args):
        return i.run(self.base,*args,sender=self.send)

    def enable(self,mode='auto'):
        self.go(mode,self.root)
        time.sleep(.05)

    def test_off(self):
        with patch.object(i,'files',side_effect=AssertionError):
            self.assertEqual(self.go('scan')['message'],'off')
        self.send.assert_not_called()

    def test_allowlist(self):
        self.assertEqual(i.parse(LOG),dict(platform=i.PLATFORM,mod='test.demo',version='1.2.3',
            gd='2.2091',geode='6.1.0',evidence='load'))
        self.assertEqual(i.parse(LOG.replace('test.demo failed to load','Failed to load binary for mod test.demo')),i.parse(LOG))
        for suffix in ('.dylib','.android64.so','.dll'):
            self.assertEqual(i.parse(CRASH.replace('.dll',suffix))['evidence'],'frame')
        for bad in ('unknown',LOG.replace('[Geode]', '[Chat]'),LOG.replace('Loading mod','No mod'),
                    LOG+'\n12:00:03 ERROR [Geode]: test.other failed to load: !',
                    CRASH.replace('== Installed Mods','- test.other.dll + 0x01\n== Installed Mods'),
                    CRASH.replace('test.demo','geode.loader'),CRASH.replace('test.demo.dll','unknown.dll')):
            self.assertIsNone(i.parse(bad))

    def test_dedupe_and_retry(self):
        self.enable()
        self.send.return_value=False
        for n in range(2):(self.root/f'{n}.log').write_text(LOG)
        self.assertEqual(self.go('scan')['page'],1)
        self.send.assert_called_once()
        payload,url=self.send.call_args.args
        self.assertEqual(set(payload),set(i.parse(LOG))|{'event'})
        self.assertEqual(url,i.ENDPOINT)
        self.assertNotIn('SECRET',(self.base/'Incidents/settings.json').read_text())
        self.send.return_value=True
        self.assertEqual(self.go('scan')['page'],0)
        self.assertEqual(self.send.call_args.args[0],payload)
        (self.root/'again.log').write_text(LOG)
        self.go('scan')
        self.assertEqual(self.send.call_count,2)

    def test_old_and_ambiguous(self):
        old=self.root/'old.log'
        old.write_text(LOG)
        self.enable()
        old.write_text(LOG)
        (self.root/'unknown.log').write_text('SECRET')
        (self.root/'note.txt').write_text(LOG)
        self.assertEqual(self.go('scan')['page'],0)
        self.send.assert_not_called()

    def test_confirmation(self):
        self.enable()
        (self.root/'new.log').write_text(CRASH)
        row=self.go('scan')['items'][0]
        self.send.assert_not_called()
        self.go('accept',row['id'])
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[0]['evidence'],'frame')

    def test_decline(self):
        self.enable('review')
        (self.root/'new.log').write_text(LOG)
        row=self.go('scan')['items'][0]
        self.go('skip',row['id'])
        self.assertEqual(self.go('scan')['page'],0)
        self.send.assert_not_called()

    def test_revoke(self):
        self.enable()
        self.send.return_value=False
        (self.root/'new.log').write_text(LOG)
        self.go('scan')
        self.root.rename(self.base/'moved')
        self.assertEqual(self.go('scan')['message'],'off')
        self.assertEqual(self.go('off')['page'],0)
        self.send.assert_called_once()
