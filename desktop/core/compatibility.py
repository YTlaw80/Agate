"""Conservative, offline compatibility checks for a set of Geode packages."""
from collections import defaultdict, Counter
import operator
import re
from package_scan import read_package

OPS = {'>=': operator.ge, '<=': operator.le, '=': operator.eq, '<': operator.lt, '>': operator.gt}
TAGS = ('alpha', 'beta', 'prerelease', None)


def version(raw):
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|prerelease)(?:\.(\d+))?)?', raw)
    if not m:
        raise ValueError(f'버전 형식 오류 {raw[:70]}')
    return int(m[1]), int(m[2]), int(m[3]), TAGS.index(m[4]), int(m[5] or -1)


def satisfies(installed, constraint):
    if constraint == '*':
        return True
    op = next((o for o in OPS if constraint.startswith(o)), '')
    required = version(constraint[len(op):])
    current = version(installed)
    return current[0] == required[0] and OPS[op or '>='](current, required)


def rules(meta, target, field):
    entries = meta.get(field, {})
    if isinstance(entries, list):  # pre-5.0 format
        entries = [(entry['id'], entry) for entry in entries]
    elif isinstance(entries, dict):
        entries = entries.items()
    else:
        raise ValueError(f'{field} 형식 오류')
    platforms = {target, 'desktop' if target in ('mac-arm','mac-intel','win') else 'mobile'}
    if target.startswith('mac'):
        platforms.update({'mac', 'mac-arm' if target == 'mac-arm' else 'mac-intel'})
    if target.startswith('android'):
        platforms.add('android')
    dependency = field == 'dependencies'
    for name, entry in entries:
        if isinstance(entry, str):
            entry = {'version': entry}
        if not isinstance(entry, dict) or not isinstance(name, str):
            raise ValueError('의존성 형식 오류')
        if 'platforms' in entry and not platforms.intersection(entry['platforms']):
            continue
        constraint = entry['version']
        if not isinstance(constraint, str) or len(constraint) > 80:
            raise ValueError('의존성 버전 형식 오류')
        if dependency and constraint.startswith(('=', '<', '>')) and not constraint.startswith('>='):
            raise ValueError('지원하지 않는 의존성 버전 조건')
        satisfies('1.0.0', constraint)
        strong = entry.get('required' if dependency else 'breaking', True)
        if isinstance(meta[field], list):
            strong = entry.get('importance', 'required' if dependency else 'breaking') in ('required','breaking')
        if not isinstance(strong, bool):
            raise ValueError('의존성 필수 여부 오류')
        yield {'id': name, 'version': constraint, 'required' if dependency else 'breaking': strong}


def inspect(path, env, table, disabled, supplement=None):
    row = dict(file=path.name, id='', name=path.name, version='', gd=None, geode='',
               binary='', hooks=[], issues=[], warnings=[], dependencies=[], conflicts=[],
               enabled=None, error='')
    try:
        meta = read_package(path, env['platform'], table, row, supplement)
        if disabled is not None:
            row['enabled'] = row['id'] not in disabled
        version(row['version'])
        sdk = version(row['geode'])
        req = row['gd']
        if not req:
            row['issues'].append('대상 플랫폼 미지원')
        elif req == '*':
            row['warnings'].append('GD 버전을 *로 선언함 · 런타임 지원 범위 미확인')
        elif not env['gd']:
            row['warnings'].append('비교할 GD 버전 미확인')
        elif req != env['gd']:
            row['issues'].append(f"GD {req} 대상 · 분석 기준 {env['gd']}")
        if env['geode']:
            loader = version(env['geode'])
            if loader[0] != sdk[0] or loader[1] < sdk[1]:
                row['issues'].append(f"Geode {row['geode']} 대상 · 분석 기준 {env['geode']}")
            elif loader[3] != 3 or sdk[3] == 0 or loader[0] != 6:
                row['warnings'].append('해당 로더의 세부 버전 정책 확인 필요')
        else:
            row['warnings'].append('비교할 Geode 버전 미확인')
        row['dependencies'] = list(rules(meta, env['platform'], 'dependencies'))
        row['conflicts'] = list(rules(meta, env['platform'], 'incompatibilities'))
        counts = Counter(h['comparison'] for h in row['hooks'])
        for state, label in [('different', '참조 바인딩과 다른 후킹 표식'),
                             ('unknown', '해당 플랫폼의 참조 주소 없음'),
                             ('ambiguous', '이름과 주소가 모두 중복된 후킹 표식'),
                             ('dynamic', '고정 주소로 비교할 수 없는 표식')]:
            if counts[state]:
                row['warnings'].append(f'{label} {counts[state]}개')
    except Exception as exc:
        # A malformed ZIP or unrecognised manifest must not stop the other scans.
        row['error'] = f'{type(exc).__name__} · {str(exc)[:200]}'
    return row


def resolve(rows):
    by_id = defaultdict(list)
    for row in rows:
        if row['id']:
            by_id[row['id']].append(row)
    for row in rows:
        if len(by_id[row['id']]) > 1:
            row['warnings'].append('동일 ID 패키지가 여러 개 있음')
        for dep in row['dependencies']:
            options = by_id[dep['id']]
            target = options[0] if len(options) == 1 else None
            reason = ''
            if not options:
                reason = '분석 폴더에 없음'
            elif not target:
                reason = 'ID 중복'
            elif target['error']:
                reason = '분석 오류'
            elif target['enabled'] is False:
                reason = '비활성'
            elif not satisfies(target['version'], dep['version']):
                reason = '버전 불일치'
            dep['state'] = reason or '발견'
            if reason and dep['required']:
                category = 'warnings' if reason in ('분석 오류', 'ID 중복') else 'issues'
                row[category].append(f"필수 모드 {dep['id']} ({dep['version']}) · {reason}")
    # Conflicts are directional. An already unsupported target will not load.
    eligible = {r['id'] for r in rows if not r['issues'] and not r['error'] and r['enabled'] is not False}
    for row in rows:
        for rule in row['conflicts']:
            other = rule['id']
            if other in eligible and any(not x['error'] and satisfies(x['version'], rule['version']) for x in by_id[other]):
                category = 'issues' if rule['breaking'] and all(x['enabled'] is True for x in by_id[other]) else 'warnings'
                row[category].append(f"충돌 선언 · {other} ({rule['version']})")
    # Propagate only dependency failures, not uncertainty about individual markers.
    changed = True
    while changed:
        changed = False
        for row in rows:
            for dep in row['dependencies']:
                if not dep['required'] or dep['state'] != '발견':
                    continue
                other = by_id[dep['id']][0]
                if other['issues']:
                    dep['state'] = '조건 불일치'
                    row['issues'].append(f"필수 모드 조건 불일치 · {dep['id']}")
                    changed = True
    for row in rows:
        row['status'] = ('error' if row['error'] else 'blocked' if row['issues']
                         else 'review' if row['warnings'] else 'match')
    return rows
