"""阶段 4 归档层隔离验收。样包全部在临时目录合成，不读取工作空间资产。"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import threading
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import workspace_archive as archive


@pytest.fixture
def target(tmp_path):
    # macOS 的系统临时目录可能由 /var 链接进入。合成样本从真实目录开始。
    return tmp_path.resolve() / '合成样本.aw'


# 独立组装 v1 字节，篡改内部声明时重新计算外层摘要，避免只测到整包校验。
def row(path='a', data=b'x', **fields):
    return dict({'path': path, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}, **fields)


def header(*rows):
    return {'manifest': {'format_version': 1, 'min_reader_version': 1, 'files': list(rows)}, 'meta': {}}


def frame(packed):
    return len(packed).to_bytes(4, 'big') + packed


def package(document, *contents):
    if not isinstance(document, bytes):
        document = json.dumps(document).encode()
    frames = [frame(zlib.compress(document))] + [frame(zlib.compress(data)) for data in contents]
    return seal(*frames)


def seal(*frames):
    body = b'AWARCH\x00' + b''.join(frames)
    return body + hashlib.sha256(body).digest()


def reject(target, blob, match=None):
    target.write_bytes(blob)
    with pytest.raises(ValueError, match=match):
        archive.read_archive(target)
    assert target.read_bytes() == blob
    assert list(target.parent.iterdir()) == [target]


def test_independent_v1_sample(target):
    document = header(row('中文', b'xyz'), row('.state.json', b'{}'))
    document['meta'] = {'format_version': 77, 'files': ['独立字段']}
    target.write_bytes(package(document, b'xyz', b'{}'))
    assert archive.read_archive(target) == ({'中文': b'xyz', '.state.json': b'{}'}, document['meta'])


def test_private_compressed_full_snapshot_preserves_bytes_and_metadata(target):
    files = {
        'AGENTS.md': '历史路径 /home/old/资料\r\n'.encode(),
        '.agent-workflow/工作项/.state.json': b'{"events":[]}\n',
        '.agent-workflow/工作项/验证 1.md': b'data' * 65536,
        'manifest.json': b'', 'meta': bytes(range(256)), '图表/①.png': b'\x00\xff',
    }
    meta = {'manifest': None, 'min_reader_version': -1, 'files': {'a': [True, 12.5, 4]},
            '范围': '完整', '限制': ['仅查阅', '保留原期限'], '缺失': []}
    before = json.dumps(meta, ensure_ascii=False)
    assert archive.write_archive(target, files, meta) is None
    assert target.stat().st_size < len(files['.agent-workflow/工作项/验证 1.md']) // 10
    assert stat.S_IMODE(target.stat().st_mode) == 0o600 and target.stat().st_nlink == 1
    assert archive.read_archive(target) == (files, meta)
    assert json.dumps(archive.read_archive(target)[1], ensure_ascii=False) == before
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize('files', [{}, {'empty': b''}, {'a/b': b'1', 'a/c': b'2'}])
def test_empty_and_sibling_files(target, files):
    archive.write_archive(target, files, {})
    assert archive.read_archive(target) == (files, {})


@pytest.mark.parametrize('name', [
    None, 1, '', '.', '..', './a', 'a/./b', '../a', 'a/../b', 'a/..', '/a', '//host/share',
    'a//b', 'a/', 'C:/x', 'C:relative', 'root/X:/a', 'a:b', r'..\x', r'\\host\share', 'a\0b',
    'a\nb', 'abc\x7f', 'a\u202eb', 'x.', 'x /y', 'NUL.txt', 'aux /a', 'ConIN$', 'LPT².txt',
    'com1', 'a*', 'a？b', '．', '．．/out', 'a／b', 'a＼b', 'cafe\u0301', '\ud800',
    'a' * 256, '深' * 86, 'a/' * 64 + 'x', ('a' * 200 + '/') * 6 + 'b',
])
def test_invalid_paths_rejected_on_both_sides(target, name):
    with pytest.raises(ValueError):
        archive.validate_path(name)
    with pytest.raises(ValueError):
        archive.write_archive(target, {name: b'x'}, {})
    assert not list(target.parent.iterdir())
    reject(target, package(header(row(name)), b'x'))


@pytest.mark.parametrize('left,right', [
    ('a', 'A'), ('A/f', 'a/g'), ('a', 'a/b'), ('a/b', 'a'), ('X', 'x/file'),
    ('Straße', 'STRASSE'), ('report/①', 'report/1'), ('Ａ/b', 'a/c'), ('café', 'cafe\u0301'),
])
def test_file_and_directory_aliases(target, left, right):
    with pytest.raises(ValueError):
        archive.write_archive(target, {left: b'x', right: b'x'}, {})
    assert not target.exists()
    reject(target, package(header(row(left), row(right)), b'x', b'x'))


def test_duplicate_members_never_overwrite(target):
    reject(target, package(header(row(), row('a', b'y')), b'x', b'y'), '重复')


@pytest.mark.parametrize('field', ['format_version', 'min_reader_version'])
@pytest.mark.parametrize('bad', [True, 1.0, '1', 0, -1, 2, None])
def test_version_must_be_supported_integer(target, field, bad):
    document = header(row())
    document['manifest'][field] = bad
    reject(target, package(document, b'x'), '版本')


@pytest.mark.parametrize('fields', [
    {'type': 'symlink', 'target': '../source'}, {'linkname': 'a'}, {'type': 'hardlink'},
    {'mode': stat.S_IFLNK}, {'type': 'directory'}, {'type': 'fifo'}, {'unknown': True},
    {'size': True}, {'size': -1}, {'size': 1.0}, {'size': '1'}, {'size': 0}, {'size': 2},
    {'sha256': 42}, {'sha256': 'abcd'}, {'sha256': '0' * 64}, {'sha256': 'A' * 64},
])
def test_refuse_link_and_invalid_member_descriptions(target, fields):
    reject(target, package(header(row(**fields)), b'x'))


@pytest.mark.parametrize('document', [
    [], {}, {'meta': {}, 'manifest': []}, dict(header(), meta=[]), dict(header(), links=[]),
    header(None), header({'path': 'x'}), header(row(['x'])),
    b'\xff', b'{}{}', b'[' * 2000 + b']' * 2000,
])
def test_bad_headers_raise_value_error(target, document):
    reject(target, package(document, b'x'))


@pytest.mark.parametrize('meta_json', [
    b'{"a":1,"\\u0061":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":1e9999}',
    b'{"x":"\\udfff"}', b'{"x":' + b'9' * 10000 + b'}',
])
def test_ambiguous_or_nonportable_json(target, meta_json):
    document = json.dumps(header()).encode().replace(b'"meta": {}', b'"meta": ' + meta_json)
    reject(target, package(document), 'JSON')


@pytest.mark.parametrize('files,meta', [
    ([], {}), ({'a': bytearray(b'x')}, {}), ({'a': 'x'}, {}), ({}, None), ({}, {'x': b'x'}),
    ({}, {'x': (1,)}), ({}, {1: 'x'}), ({}, {'x': float('inf')}), ({}, {'x': float('nan')}),
])
def test_invalid_input_never_creates_output(target, files, meta):
    with pytest.raises(ValueError):
        archive.write_archive(target, files, meta)
    assert not list(target.parent.iterdir())


@pytest.mark.parametrize('bodies', [(), (b'y',), (b'x', b'y'), (b'x', b'')])
def test_members_must_match_manifest_exactly(target, bodies):
    reject(target, package(header(row()), *bodies))


@pytest.mark.parametrize('packed', [
    b'', b'invalid zlib', zlib.compress(b'x')[:-1], zlib.compress(b'x') + b'z',
    zlib.compress(b'x') + zlib.compress(b''), zlib.compress(b'x' * (2 * 1024 * 1024)),
])
def test_forged_or_oversized_deflate_member(target, packed):
    first = frame(zlib.compress(json.dumps(header(row())).encode()))
    reject(target, seal(first, frame(packed)))


def test_oversized_declared_frame(target):
    reject(target, seal(b'\xff' * 4), '长度')


@pytest.mark.parametrize('position', [0, 9, 18, -33, -1])
def test_bit_corruption(target, position):
    blob = bytearray(package(header(row()), b'x'))
    blob[position] ^= 1
    reject(target, bytes(blob))


def test_truncation_trailer_and_spliced_metadata(target):
    blob = package(header(row()), b'x')
    for count in (0, 6, 9, len(blob) // 2, len(blob) - 32, len(blob) - 1):
        reject(target, blob[:count])
    reject(target, blob + b'\0')
    reject(target, blob + blob)
    other = package(dict(header(row()), meta={'note': '改动'}), b'x')
    reject(target, other[:-32] + blob[-32:], '摘要')


@pytest.mark.parametrize('field,limit,files', [
    ('MAX_FILES', 1, {'a': b'x', 'b': b''}),
    ('MAX_FILE_BYTES', 2, {'a': b'xxx'}),
    ('MAX_TOTAL_BYTES', 3, {'a': b'xx', 'b': b'xx'}),
    ('MAX_HEADER_BYTES', 80, {'a': b''}),
    ('MAX_ARCHIVE_BYTES', 100, {'a': b''}),
])
def test_limits_apply_to_import_and_export(target, monkeypatch, field, limit, files):
    monkeypatch.setattr(archive, field, limit)
    with pytest.raises(ValueError, match='超限'):
        archive.write_archive(target, files, {})
    assert not list(target.parent.iterdir())
    document = header(*(row(name, data) for name, data in files.items()))
    reject(target, package(document, *files.values()), '超限')


def test_limits_are_inclusive_and_relative_target_supported(target, monkeypatch):
    monkeypatch.chdir(target.parent)
    monkeypatch.setattr(archive, 'MAX_FILES', 2)
    monkeypatch.setattr(archive, 'MAX_FILE_BYTES', 3)
    monkeypatch.setattr(archive, 'MAX_TOTAL_BYTES', 6)
    files = {'a': b'123', 'b': b'456'}
    archive.write_archive(Path('one'), files, {})
    blob = Path('one').read_bytes()
    header_size = len(zlib.decompress(blob[11:]))
    monkeypatch.setattr(archive, 'MAX_HEADER_BYTES', header_size)
    monkeypatch.setattr(archive, 'MAX_ARCHIVE_BYTES', len(blob))
    archive.write_archive(target, files, {})
    assert archive.read_archive(Path(target.name)) == (files, {})
    assert target.read_bytes() == blob


def test_real_size_cap_on_highly_compressible_header(target):
    document = header()
    document['meta']['payload'] = 'a' * archive.MAX_HEADER_BYTES
    reject(target, package(document), '解压超限')


def test_real_file_count_cap(target):
    files = {str(i): b'' for i in range(archive.MAX_FILES + 1)}
    with pytest.raises(ValueError, match='数量'):
        archive.write_archive(target, files, {})
    reject(target, package(header(*(row(k, b'') for k in files)), *files.values()), '数量')


def test_preexisting_file_is_unchanged(target):
    archive.write_archive(target, {'old': b'old'}, {})
    before = target.read_bytes()
    with pytest.raises(FileExistsError):
        archive.write_archive(target, {'new': b'new'}, {})
    assert target.read_bytes() == before
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize('kind', ['symlink', 'dangling', 'hardlink', 'directory', 'fifo'])
def test_non_regular_or_linked_target_refused(target, kind):
    source = target.with_name('original')
    blob = package(header())
    source.write_bytes(blob)
    if kind == 'symlink':
        target.symlink_to(source)
    elif kind == 'dangling':
        target.symlink_to(target.with_name('missing'))
    elif kind == 'hardlink':
        os.link(source, target)
    elif kind == 'directory':
        target.mkdir()
    else:
        os.mkfifo(target)
    before = target.lstat()
    with pytest.raises((OSError, ValueError)):
        archive.read_archive(target)
    with pytest.raises((OSError, ValueError)):
        archive.write_archive(target, {'new': b'x'}, {})
    assert os.path.samestat(before, target.lstat())
    assert source.read_bytes() == blob
    assert set(target.parent.iterdir()) == {source, target}


def test_link_in_ancestor_is_rejected_on_read_and_create(target):
    area = target.parent / 'real' / 'inner'
    area.mkdir(parents=True)
    alias = target.parent / 'alias'
    alias.symlink_to(area.parent, target_is_directory=True)
    (area / 'one').write_bytes(package(header()))
    with pytest.raises((OSError, ValueError)):
        archive.read_archive(alias / 'inner' / 'one')
    with pytest.raises((OSError, ValueError)):
        archive.write_archive(alias / 'inner' / 'two', {}, {})
    assert list(area.iterdir()) == [area / 'one']


def test_missing_parent_is_not_created(target):
    with pytest.raises(OSError):
        archive.write_archive(target / 'missing' / 'one', {}, {})
    assert not target.exists()


def test_fsync_failure_never_publishes_partial_archive(target, monkeypatch):
    def fail(fd):
        assert not target.exists()
        assert stat.S_IMODE(os.fstat(fd).st_mode) == 0o600
        assert os.fstat(fd).st_size > 0
        raise OSError('模拟写入失败')

    monkeypatch.setattr(os, 'fsync', fail)
    with pytest.raises(OSError, match='模拟写入失败'):
        archive.write_archive(target, {'a': b'x'}, {})
    assert not list(target.parent.iterdir())


def test_concurrent_writers_publish_one_complete_snapshot(target, monkeypatch):
    barrier = threading.Barrier(2, timeout=10)
    publish = archive._publish

    def race(*args):
        barrier.wait()
        return publish(*args)

    def save(name):
        try:
            archive.write_archive(target, {name: name.encode()}, {'id': name})
        except FileExistsError:
            return None
        return name

    monkeypatch.setattr(archive, '_publish', race)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, ['A', 'B']))
    assert results.count(None) == 1
    winner, = filter(None, results)
    assert archive.read_archive(target) == ({winner: winner.encode()}, {'id': winner})
    assert list(target.parent.iterdir()) == [target]


def test_parent_replaced_with_symlink_during_write(target, monkeypatch):
    root = target.parent / 'root'
    other = target.parent / 'other'
    moved = target.parent / 'old'
    root.mkdir()
    other.mkdir()
    fsync = os.fsync

    def swap(fd):
        fsync(fd)
        root.rename(moved)
        root.symlink_to(other, target_is_directory=True)

    monkeypatch.setattr(os, 'fsync', swap)
    with pytest.raises((OSError, ValueError)):
        archive.write_archive(root / 'snapshot', {'a': b'x'}, {})
    assert not list(other.iterdir()) and not list(moved.iterdir())


def test_changed_file_is_rejected_during_read(target, monkeypatch):
    target.write_bytes(package(header(row()), b'x'))
    decode = archive._decode
    replacement = target.with_name('replacement')
    replacement.write_bytes(package(header()))

    def swap(data):
        replacement.replace(target)
        return decode(data)

    monkeypatch.setattr(archive, '_decode', swap)
    with pytest.raises(ValueError, match='变更'):
        archive.read_archive(target)
    assert target.read_bytes() == package(header())


@pytest.mark.parametrize('damage', ['truncate', 'flip', 'link', 'replace'])
def test_damaged_or_replaced_staging_file_never_published(target, monkeypatch, damage):
    fsync = os.fsync
    other = target.with_name('other')

    def change(fd):
        fsync(fd)
        staged, = target.parent.iterdir()
        if damage == 'truncate':
            os.truncate(staged, 8)
        elif damage == 'flip':
            with staged.open('r+b') as f:
                f.write(b'X')
        elif damage == 'link':
            os.link(staged, other)
        else:
            staged.rename(other)
            staged.write_bytes(b'preserve')

    monkeypatch.setattr(os, 'fsync', change)
    with pytest.raises((OSError, ValueError)):
        archive.write_archive(target, {'a': b'x'}, {})
    assert not target.exists()
    if damage == 'replace':
        preserved, = set(target.parent.iterdir()) - {other}
        assert preserved.read_bytes() == b'preserve'
    elif damage == 'link':
        assert list(target.parent.iterdir()) == [other]
    else:
        assert not list(target.parent.iterdir())


def test_multiblock_incompressible_payload_and_long_valid_name(target):
    name = '成果/图表 ①/' + '界' * 85
    assert archive.validate_path(name) == name
    files = {name: hashlib.shake_256(b'archive-test').digest(1024 * 1024 + 123)}
    archive.write_archive(target, files, {})
    assert target.stat().st_size > 1024 * 1024
    assert archive.read_archive(target) == (files, {})
