import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import first_run


class ConsentTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.file=self.base/'FirstRun/choice.json'
        self.send=Mock(return_value=True)

    def act(self, action, version='0.13.2'):
        return first_run.update(self.base,version,action,self.send)

    def test_refusal(self):
        with patch('first_run.secrets.token_hex') as token:
            self.assertEqual(self.act('state'),'ask')
            self.assertEqual(self.act('send'),'ask')
            self.assertEqual(self.act('decline'),'off')
            self.assertEqual(self.act('send'),'off')
            token.assert_not_called()
            self.send.assert_not_called()

    def test_retry_then_upgrade(self):
        self.act('decline')
        self.act('accept')
        self.send.side_effect=[OSError(),True]
        self.assertEqual(self.act('send'),'pending')
        self.assertEqual(self.act('send','0.14.0'),'sent')
        self.assertEqual(self.act('accept'),'sent')
        self.assertEqual(self.act('send'),'sent')
        a,b=self.send.call_args_list
        self.assertEqual(a,b)
        payload=a.args[0]
        self.assertEqual(set(payload),{'platform','version','token'})
        self.assertEqual(payload['version'],'0.13.2')
        self.assertRegex(payload['token'],r'^[0-9a-f]{64}$')
        self.assertEqual(json.loads(self.file.read_bytes()),{'state':'sent'})

    def test_cancel(self):
        self.act('accept')
        self.act('decline')
        self.assertEqual(self.act('send'),'expired')
        self.send.assert_not_called()

    def test_expiration(self):
        with patch('first_run.time.time',return_value=100):
            self.act('accept')
        self.assertEqual(self.act('send'),'expired')
        self.assertNotIn('token',self.file.read_text())
        self.send.assert_not_called()

    def test_post(self):
        with patch('first_run.subprocess.run') as run:
            run.return_value.returncode=0
            run.return_value.stdout=b'{"ok":true}200'
            self.assertTrue(first_run.post({'token':'private'}))
            self.assertNotIn('private',str(run.call_args.args))
            run.return_value.stdout=b'{"ok":true}302'
            self.assertFalse(first_run.post({}))
