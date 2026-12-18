#!/usr/bin/env python3
"""Agate: read-only static diagnostics for installed Geometry Dash mods."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime
import json
import os
from pathlib import Path
import platform
import re
import sys
import subprocess
import tempfile
import webbrowser

from compatibility import inspect, resolve, version
from package_scan import SUFFIX, read_bindings, read_supplement

ROOT = Path(__file__).resolve().parent
VERSION = '0.13.1'
LABELS = {'match': '조건 충족', 'review': '확인 필요', 'blocked': '조건 불일치', 'error': '분석 오류'}


def defaults():
    if sys.platform == 'darwin':
        support = Path.home() / 'Library/Application Support'
        game = support / 'Steam/steamapps/common/Geometry Dash/Geometry Dash.app/Contents'
        save = support / 'GeometryDash'
        target = 'mac-arm' if platform.machine() == 'arm64' else 'mac-intel'
    elif sys.platform == 'win32':
        game = Path(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)')) / 'Steam/steamapps/common/Geometry Dash'
        save = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'GeometryDash'
        target = 'win'
    else:
        return None, None, None
    return game/'geode/mods', save/'geode/mods/geode.loader/saved.json', target


def recent_log(root):
    logs = root / 'logs'
    if not logs.is_dir():
        return None
    for p in sorted(logs.glob('*.log'), key=lambda p: p.stat().st_mtime, reverse=True)[:10]:
        if p.is_symlink() or not p.is_file():
            continue
        with p.open('rb') as stream:
            header = stream.read(8192).decode('utf-8', 'replace')
        m = re.search(r'Running Geode v([0-9a-z.\-]+) in Geometry Dash v([0-9.]+) on (\w+)', header)
        if m:
            return {'geode': m[1], 'gd': m[2], 'system': m[3], 'source': p.name}
    return None


def save_state(path):
    if not path or not path.is_file():
        return None
    try:
        if path.stat().st_size > 4*1024*1024:
            return None
        saved = json.loads(path.read_bytes())
        return {k[12:] for k,v in saved.items() if k.startswith('should-load-') and v is False}
    except (OSError, ValueError, AttributeError):
        return None


def compare_previews(rows, directory, env, table, disabled, supplement):
    """Keep the installed verdict and dependency graph independent of local trials."""
    if not table or not directory.is_dir():
        return
    ids = Counter(row['id'] for row in rows)
    for row in rows:
        if row['status'] not in ('review','blocked') or ids[row['id']] != 1:
            continue
        path = directory / (row['id'] + '.geode')
        if not path.is_file():
            continue
        trial = inspect(path, env, table, disabled, supplement)
        result = {'file': path.name, 'status': 'review', 'warnings': []}
        row['preview'] = result
        if trial['error']:
            result.update(status='error', warnings=[trial['error']])
            continue
        if trial['id'] != row['id'] or version(trial['version']) != version(row['version']):
            result['warnings'].append('설치본의 ID 또는 버전과 다른 임시본')
            continue
        # Resolve against copies with a fresh set of direct findings. Comparisons
        # must not apply a trial to any other installed mod or another trial.
        others = deepcopy([m for m in rows if m is not row])
        resolve([trial, *others])
        before, after = row['hooks'], trial['hooks']
        result.update(geode=trial['geode'], total=len(after),
                      matched=sum(h['comparison'] == 'same' for h in after),
                      warnings=trial['issues'] + trial['warnings'])
        if not before or Counter(h['name'] for h in before) != Counter(h['name'] for h in after):
            result['warnings'].append('후킹 표식이 누락되었거나 구성이 달라 직접 비교할 수 없습니다')
        else:
            failures = Counter(h['name'] for h in after if h['comparison'] != 'same')
            result['resolved'] = sorted({h['name'] for h in before
                                         if h['comparison'] != 'same' and not failures[h['name']]})
            if trial['status'] == 'match' and result['resolved'] and result['matched'] == len(after):
                result['status'] = 'match'
            elif not result['warnings']:
                result['warnings'].append('해결된 후킹 표식 없음')


def report(args):
    standalone=getattr(args,'standalone',False)
    if standalone and (not all((args.mods,args.platform,args.gd,args.geode)) or args.saved):
        raise ValueError('독립 분석에는 --mods, --platform, --gd, --geode가 필요합니다. --saved는 사용할 수 없습니다.')
    default_mods, default_save, default_target = (None,None,None) if standalone else defaults()
    folder = (args.mods or default_mods)
    if not folder or not folder.is_dir():
        raise ValueError('모드 폴더를 찾을 수 없습니다. --mods 로 경로를 지정하세요.')
    folder = folder.resolve()
    if not args.platform and not default_target:
        raise ValueError('--platform 으로 검사할 운영체제를 지정하세요.')
    target = args.platform or default_target
    native = default_mods and folder == default_mods.resolve() and target == default_target
    log = recent_log(folder.parent) if not standalone and folder.name == 'mods' else None
    env = {'platform': target, 'gd': args.gd, 'geode': args.geode, 'sources': {},
           'bindings': None, 'notes': []}
    for key in ['gd', 'geode']:
        if env[key]:
            env['sources'][key] = '직접 지정'
        elif log:
            env[key] = log[key]
            env['sources'][key] = log['source']
        else:
            env['sources'][key] = '미확인'
    if standalone:
        env['notes'].append('독립 분석 · 설치 경로, 실행 로그, 세이브를 자동으로 조회하지 않습니다.')
    if not env['geode']:
        loader = folder.parent/'resources/geode.loader/mod.json'
        if loader.is_file():
            env['geode'] = json.loads(loader.read_bytes()).get('version')
            env['sources']['geode'] = 'geode.loader/mod.json'
    if env['gd'] and not re.fullmatch(r'\d+\.\d+', env['gd']):
        raise ValueError('GD 버전 예시 2.2091')
    if env['geode']:
        version(env['geode'])
    if log and log['source'] in env['sources'].values():
        env['notes'].append('마지막 실행 기록 기준입니다. 업데이트 후 게임을 실행하지 않았다면 --gd 및 --geode로 비교할 버전을 지정하세요.')
    if not env['gd'] or not env['geode']:
        env['notes'].append('비교 대상이 누락됐습니다. --gd 및 --geode 옵션을 확인하세요.')
    disabled = save_state(args.saved if args.saved else default_save if native else None)
    if disabled is None:
        env['notes'].append('활성 설정 미확인 · 설치된 패키지 전체를 기준으로 비교합니다.')
    table = None
    reference = args.bindings
    if reference and args.bindings_gd != env['gd']:
        raise ValueError('참조 데이터의 --bindings-gd와 분석할 GD 버전이 일치해야 합니다.')
    if not reference and env['gd']:
        reference = ROOT/'data'/f"{env['gd']}.json"
        if not reference.is_file():
            reference = None
    if reference:
        try:
            table = read_bindings(reference, target)
            env['bindings'] = reference.name
        except (ValueError, KeyError, TypeError, OSError) as exc:
            if args.bindings:
                raise
            env['notes'].append('참조 데이터 사용 불가 · ' + str(exc))
    supplement = None
    extra_path = ROOT/'references'/f"{env['gd']}.{target}.json"
    if table and not args.bindings and extra_path.is_file():
        try:
            supplement = read_supplement(extra_path, reference, env['gd'], target)
            env['supplement'] = supplement['revision']
            env['notes'].append('누락된 참조만 보충 · geode-sdk/bindings ' + supplement['revision'][:8])
        except (ValueError, TypeError, KeyError, OSError) as exc:
            env['notes'].append('보충 자료 미적용 · ' + str(exc))
    if not table:
        env['notes'].append('해당 버전의 참조 바인딩이 없어 후킹 표식의 이름만 수집했습니다.')
    files = sorted((f for f in folder.iterdir() if f.suffix.lower() == '.geode'), key=lambda p:p.name.lower())
    if not files:
        raise ValueError('선택한 폴더에 .geode 패키지가 없습니다.')
    rows = resolve([inspect(f, env, table, disabled, supplement) for f in files])
    preview_dir = args.previews or (ROOT/'previews' if native else None)
    if preview_dir:
        compare_previews(rows, preview_dir, env, table, disabled, supplement)
    order = ['error', 'review', 'blocked', 'match']
    rows.sort(key=lambda row: (order.index(row['status']), row['name'].casefold()))
    counts = Counter(row['status'] for row in rows)
    return {'agate': VERSION, 'generated': datetime.now().astimezone().isoformat(timespec='seconds'),
            'target': env, 'counts': {k:counts[k] for k in LABELS}, 'mods': rows}


def write_reports(data, output, name='agate'):
    output.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, indent=2)
    # JSON is embedded in a non-executable script element. Never allow a closing tag.
    safe = raw.replace('<', r'\u003c').replace('>', r'\u003e').replace('&', r'\u0026')
    template = ROOT/'sandbox'/'report.html' if name in ('sandbox', 'app-sandbox') else ROOT/'report.html'
    html = template.read_text(encoding='utf-8').replace('<!--AGATE_DATA-->', safe)
    for filename, text in [(name+'.json', raw), (name+'.html', html)]:
        with tempfile.NamedTemporaryFile(dir=output, mode='w', encoding='utf-8', delete=False) as tmp:
            tmp.write(text)
        os.replace(tmp.name, output/filename)
