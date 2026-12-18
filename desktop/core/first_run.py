"""One opt-in receipt per app data directory. No game or account data."""
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from port_session import exclusive, sync_dir

URL = 'https://agate.ytlaw80.com/api/installs'
WEEK = 7 * 86400


def post(payload, url=URL):
    # Use OS trust roots. No redirects, cookie jar, curl config or token in argv.
    exe = str(Path(os.environ['SystemRoot'])/'System32/curl.exe') if os.name == 'nt' else '/usr/bin/curl'
    result = subprocess.run([
        exe, '-q', '--silent', '--fail', '--proto', '=https', '--max-time', '7',
        '--max-filesize', '512', '--header', 'Content-Type: application/json',
        '--header', 'X-Agate: 1', '--user-agent', 'Agate', '--data-binary', '@-',
        '--write-out', '%{http_code}', url
    ], input=json.dumps(payload).encode(), capture_output=True, timeout=9,
        creationflags=0x08000000 if os.name == 'nt' else 0)
    return (result.returncode == 0 and result.stdout[-3:] == b'200' and
            json.loads(result.stdout[:-3]) == {'ok': True})


def store(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(json.dumps(data).encode())
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        os.replace(tmp.name, path)
        sync_dir(path.parent)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def load(path):
    if not path.exists():
        return {'state': 'ask'}
    record = json.loads(path.read_bytes())
    if not isinstance(record, dict):
        raise ValueError('Invalid choice')
    if record.get('state') in ('off', 'sent', 'expired'):
        return record
    if (record.get('state') != 'pending' or not isinstance(record.get('start'), int)
            or not re.fullmatch('[0-9a-f]{64}', record.get('token', ''))
            or not re.fullmatch(r'\d+\.\d+\.\d+', record.get('version', ''))):
        raise ValueError('Invalid receipt')
    if not 0 <= time.time() - record['start'] <= WEEK:
        record = {'state': 'expired'}
        store(path, record)
    return record


def update(base, version, action, sender=post):
    folder = base.resolve()/'FirstRun'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder/'choice.json'
    if folder.is_symlink() or path.is_symlink():
        return 'unavailable'
    with exclusive(folder):
        record = load(path)
        state = record['state']
        if action == 'accept' and state in ('ask', 'off'):
            record = dict(state='pending', token=secrets.token_hex(32),
                          version=version, start=int(time.time()))
            store(path, record)
        elif action == 'decline' and state in ('ask','pending'):
            # A pending request might have reached the server even if the reply was lost.
            record = {'state': 'off' if state == 'ask' else 'expired'}
            store(path, record)
        if action != 'send' or record['state'] != 'pending':
            return record['state']
    # Never block a settings change on the network.
    try:
        ok = sender(dict(platform='win' if os.name == 'nt' else 'mac',
                         version=record['version'], token=record['token']))
    except (OSError, ValueError, subprocess.SubprocessError):
        ok = False
    with exclusive(folder):
        latest = load(path)
        if ok and latest == record:
            latest = {'state': 'sent'}
            store(path, latest)
        return latest['state']
