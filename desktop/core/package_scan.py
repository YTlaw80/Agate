"""Read only selected, bounded ZIP members. Never load a native mod or extract it."""
import ctypes
import hashlib
import json
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path

MIB = 1024 * 1024
SUFFIX = {'mac-arm': '.dylib', 'mac-intel': '.dylib', 'win': '.dll',
          'ios': '.ios.dylib', 'android32': '.android32.so', 'android64': '.android64.so'}
BINDING_KEY = {'mac-arm': 'm1', 'mac-intel': 'imac'}
MARKER = re.compile(rb'\[GEODE_MODIFY_NAME\] ([^\x00\r\n]{1,300}?) \[GEODE_MODIFY_ADDRESS\] ([^\x00\r\n]{1,1500}?) \[GEODE_MODIFY_END\]')


def zstd_decode(raw, size):
    # Python 3.9–3.13 lack ZIP method 93. Only use a known system installation.
    try:
        import zstandard
    except ImportError:
        locations = {'darwin': ['/opt/homebrew/opt/zstd/lib/libzstd.dylib',
                                '/usr/local/opt/zstd/lib/libzstd.dylib'],
                     'linux': ['/usr/lib/x86_64-linux-gnu/libzstd.so.1',
                               '/usr/lib/aarch64-linux-gnu/libzstd.so.1']}
        path = next((p for p in locations.get(sys.platform, []) if Path(p).is_file()), None)
        if not path:
            raise NotImplementedError('Zstandard 지원 필요 (Python 3.14 또는 zstandard 패키지)')
        decode = ctypes.CDLL(path).ZSTD_decompress
        decode.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
        decode.restype = ctypes.c_size_t
        buf = ctypes.create_string_buffer(size)
        if decode(buf, size, raw, len(raw)) != size:
            raise ValueError('Zstandard 압축 해제 실패')
        return buf.raw
    # Bound output even for frames whose declared size is not trustworthy.
    import io
    # Geode archives can request an 8 MiB window even for small entries.
    # python-zstandard passes this value to libzstd in bytes.
    window = max(8 * MIB, min(size, 128 * MIB))
    with zstandard.ZstdDecompressor(max_window_size=window).stream_reader(io.BytesIO(raw)) as reader:
        return reader.read(size + 1)


def member(z, name, limit):
    info = z.getinfo(name)
    if not 0 < info.file_size <= limit or info.compress_size > limit + MIB:
        raise ValueError(f'{name} 크기 제한 초과 또는 빈 항목')
    if info.flag_bits & 1:
        raise ValueError('암호화된 항목')
    if info.compress_type in (93, 20) and not hasattr(zipfile, 'ZIP_ZSTANDARD'):
        fp = z.fp
        fp.seek(info.header_offset)
        head = fp.read(30)
        if head[:4] != b'PK\x03\x04' or struct.unpack_from('<H', head, 8)[0] != info.compress_type:
            raise ValueError('ZIP 헤더 불일치')
        n, extra = struct.unpack_from('<HH', head, 26)
        if fp.read(n) != name.encode('ascii'):
            raise ValueError('ZIP 항목 이름 불일치')
        fp.seek(extra, 1)
        if fp.tell() + info.compress_size > z.start_dir:
            raise ValueError('ZIP 범위 오류')
        data = zstd_decode(fp.read(info.compress_size), info.file_size)
    elif info.compress_type in (0, 8, 20, 93):
        with z.open(info) as stream:
            data = stream.read(limit + 1)
    else:
        raise NotImplementedError(f'지원하지 않는 압축 방식 {info.compress_type}')
    if len(data) != info.file_size or zlib.crc32(data) != info.CRC:
        raise ValueError('ZIP 크기 또는 CRC 불일치')
    return data


class ArchitectureMismatch(ValueError):
    pass


def native_image(data, target):
    """Select the active architecture before reading embedded SDK labels."""
    if target == 'win':
        offset = struct.unpack_from('<I', data, 60)[0]
        if data[:2] != b'MZ' or data[offset:offset+6] != b'PE\0\0\x64\x86':
            raise ValueError('Windows x64 PE 헤더 불일치')
    elif target.startswith('android'):
        bits, cpu = (2, 183) if target == 'android64' else (1, 40)
        if data[:6] != b'\x7fELF' + bytes([bits, 1]) or struct.unpack_from('<H', data, 18)[0] != cpu:
            raise ValueError('Android ELF 아키텍처 불일치')
    else:
        cpu = 0x01000007 if target == 'mac-intel' else 0x0100000C
        if data[:4] in (b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'):
            count = struct.unpack_from('>I', data, 4)[0]
            stride = 20 if data[3] == 190 else 32
            if count > 64:
                raise ValueError('Mach-O 아키텍처 수 오류')
            for i in range(count):
                arch, _, off, length = struct.unpack_from('>IIII' if stride == 20 else '>IIQQ', data, 8+i*stride)
                if arch == cpu and off + length <= len(data):
                    data = data[off:off+length]
                    break
            else:
                raise ArchitectureMismatch('대상 CPU용 Mach-O 슬라이스 없음')
        if len(data) < 32 or data[:4] != struct.pack('<I', 0xFEEDFACF):
            raise ValueError('Mach-O 헤더 오류')
        if struct.unpack_from('<I', data, 4)[0] != cpu:
            raise ArchitectureMismatch('대상 CPU와 Mach-O 아키텍처 불일치')
    return data


class Signatures(dict):
    def get(self,name,default=None):
        return super().get(hashlib.sha256(name.encode()).hexdigest(),default)

def read_bindings(path, target):
    raw = json.loads(path.read_bytes())
    if 'signatures' in raw:
        return Signatures(raw['signatures'][target])
    key = BINDING_KEY.get(target, target)
    table = {}
    for cls in raw['classes']:
        for fun in cls['functions']:
            value = fun.get('bindings', {}).get(key)
            if isinstance(value, int) and value > 0:
                # Keep repeated addresses. Two signatures may share one implementation.
                table.setdefault(cls['name'] + '::' + fun['name'], []).append(value)
    if not table:
        raise ValueError('대상 플랫폼에 비교할 고정 주소가 없습니다')
    return table


def read_supplement(path, base, gd, target):
    """Only fill absent bindings for this exact local SDK snapshot."""
    extra = json.loads(path.read_bytes())
    if (extra['gd'] != gd or extra['platform'] != target or
            extra['base_sha256'] != hashlib.sha256(base.read_bytes()).hexdigest()):
        raise ValueError('보충 자료의 대상 버전, 플랫폼 또는 기본 참조 파일이 다릅니다')
    if not re.fullmatch('[0-9a-f]{40}', extra['revision']) or not isinstance(extra['missing'], dict):
        raise ValueError('보충 자료 형식 오류')
    if any(type(v) is not int or v <= 0 for v in extra['missing'].values()):
        raise ValueError('보충 자료의 주소 형식 오류')
    return extra


def hooks(data, table, supplement=None):
    found = set()
    for i, match in enumerate(MARKER.finditer(data)):
        if i >= 10000:
            raise ValueError('후킹 표식 수 초과')
        found.add(tuple(g.decode('utf-8', 'replace') for g in match.groups()))
    results = []
    for name, expression in sorted(found):
        fixed = re.fullmatch(r'(?:geode::)?base::get\(\)\s*\+\s*(0x[0-9a-fA-F]+)', expression)
        record = {'name': name, 'comparison': 'unchecked'}
        if table is not None:
            candidates = table.get(name, [])
            if not candidates and supplement and name in supplement['missing']:
                candidates = [supplement['missing'][name]]
                record['reference'] = supplement['revision']
            if not fixed:
                state = 'dynamic'
            elif not candidates:
                state = 'unknown'
            else:
                offset = int(fixed[1], 16)
                if isinstance(table,Signatures):
                    offset=hashlib.sha256(f'{name}:{offset}'.encode()).hexdigest()
                matches = sum(v == offset for v in candidates)
                state = 'same' if matches == 1 else 'ambiguous' if matches else 'different'
                if len(candidates) > 1:
                    record['candidates'] = len(candidates)
            record['comparison'] = state
        results.append(record)
    return results


def read_package(path, target, table, row, supplement=None):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 512 * MIB:
        raise ValueError('일반 파일이 아니거나 크기 제한 초과')
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if len(names) > 20000 or len(set(names)) != len(names):
            raise ValueError('ZIP 항목 중복 또는 개수 제한 초과')
        manifest = json.loads(member(z, 'mod.json', MIB).decode('utf-8-sig'))
        if not isinstance(manifest, dict):
            raise ValueError('mod.json 형식 오류')
        for key in ('id', 'name', 'version', 'geode'):
            value = manifest.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > 180:
                raise ValueError(f'mod.json의 {key} 오류')
        if not re.fullmatch(r'[a-z0-9_-]+\.[a-z0-9_-]+', manifest['id']):
            raise ValueError('모드 ID 형식 오류')
        row.update({k: manifest[k] for k in ('id', 'name', 'version', 'geode')})
        gd = manifest['gd']
        key = 'android' if target.startswith('android') else target.split('-')[0]
        row['gd'] = gd.get(key) if isinstance(gd, dict) else gd
        if row['gd'] is not None and (not isinstance(row['gd'], str) or not re.fullmatch(r'\*|\d+\.\d+', row['gd'])):
            raise ValueError('GD 버전 형식 오류')
        row['binary'] = row['id'] + SUFFIX[target]
        if row['binary'] not in names:
            row['issues'].append(f"{target}용 실행 파일 없음")
        else:
            try:
                image = native_image(member(z, row['binary'], 128*MIB), target)
                extra = supplement if supplement and row['gd'] == supplement['gd'] and target == supplement['platform'] else None
                row['hooks'] = hooks(image, table, extra)
            except ArchitectureMismatch as e:
                row['issues'].append(str(e))
            except NotImplementedError as e:
                row['warnings'].append(str(e))
        return manifest
