"""工作空间压缩全量包。只在内存中返回普通文件，不解包、不执行内容。

v1 以 AWARCH 和一个零字节开头，依次写入清单帧、按清单排列的文件帧、
此前全部字节的 SHA-256。每帧为四字节大端压缩长度和一个独立 zlib 流。
首帧是 UTF-8 JSON，manifest 与调用方的 meta 分开。摘要用于检查损坏，
来源可信性需另行核实。
"""
from __future__ import annotations

import ctypes
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import unicodedata
import zlib
from contextlib import contextmanager


FORMAT_VERSION = 1
MIN_READER_VERSION = 1
MAX_FILES = 8192
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_TOTAL_BYTES = 128 * 1024 * 1024
MAX_HEADER_BYTES = 4 * 1024 * 1024  # 含调用方元数据，按解压后计
MAX_ARCHIVE_BYTES = 136 * 1024 * 1024
_MAGIC = b'AWARCH\x00'
_DEVICE = re.compile(r'(?:con|prn|aux|nul|clock\$|conin\$|conout\$|com[0-9]|lpt[0-9])')


class ArchiveLimit(ValueError):
    """不能仅靠重试解决的容量限制，消息不包含原始路径。"""
    code = 'archive_limit'


def check_capacity(count, total):
    if count > MAX_FILES:
        raise ArchiveLimit(f'归档文件数量超限，已达 {count}，上限 {MAX_FILES}')
    if total > MAX_TOTAL_BYTES:
        raise ArchiveLimit(f'归档文件总大小超限，已达 {total} 字节，上限 {MAX_TOTAL_BYTES} 字节')


def validate_path(name: str) -> str:
    """只接受已规范的根相对 POSIX 文件名，拒绝歧义，绝不改写原名。"""
    if not isinstance(name, str) or not name or len(name) > 1024 or len(name.encode()) > 1024:
        raise ValueError('归档路径无效或超过长度上限')
    return _normalized_path(name)


@lru_cache(maxsize=MAX_FILES)
def _normalized_path(name):
    # 只缓存不可变字符串的规范检查，目录身份和文件属性每次重查。
    if name.count('/') >= 64 or unicodedata.normalize('NFC', name) != name:
        raise ValueError('归档路径层级过深或不是 NFC 规范形式')
    for part in name.split('/'):
        folded = unicodedata.normalize('NFKC', part).casefold()
        if (not folded or len(part.encode()) > 255 or folded.endswith((' ', '.'))
                or any(c in '/\\:<>"|?*' or unicodedata.category(c) in ('Cc', 'Cf') for c in folded)
                or _DEVICE.fullmatch(folded.split('.')[0].rstrip(' '))):
            raise ValueError('归档路径包含空段、越界段、非法字符或保留名')
    return name


def _check_members(members):
    # 每层记录原拼写。即使叶名不同，也不能把两个目录悄悄合并。
    tree = {}
    total = 0
    for name, size in members:
        if type(size) is not int or not 0 <= size <= MAX_FILE_BYTES:
            raise ValueError('归档单文件大小无效或超限')
        total += size
        if total > MAX_TOTAL_BYTES:
            raise ValueError('归档文件总大小超限')
        node = tree
        parts = validate_path(name).split('/')
        for i, part in enumerate(parts):
            key = unicodedata.normalize('NFKC', part).casefold()
            leaf = i == len(parts) - 1
            if key in node:
                spelling, children = node[key]
                if leaf or children is None or spelling != part:
                    raise ValueError('归档路径重复、归一化冲突或文件与目录冲突')
            else:
                children = None if leaf else {}
                node[key] = (part, children)
            node = children


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('归档 JSON 字段重复')
        obj[key] = value
    return obj


def _integer(text):
    # Python 3.8 未默认限制十进制整数的解析成本。
    if len(text) > 1024:
        raise ValueError('归档 JSON 整数过长')
    return int(text)


def _encode(header):
    try:
        data = json.dumps(header, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    except (TypeError, ValueError, OverflowError, RecursionError) as error:
        raise ValueError('归档清单及元数据必须是有效的 UTF-8 JSON') from error
    if len(data) > MAX_HEADER_BYTES:
        raise ArchiveLimit(f'归档清单及元数据超限，已达 {len(data)} 字节，上限 {MAX_HEADER_BYTES} 字节')
    return data


def _decode(data):
    try:
        header = json.loads(data.decode(), object_pairs_hook=_unique_object, parse_int=_integer)
        # 拒绝转义的孤立代理码、NaN、Infinity 及浮点溢出。
        _encode(header)
    except (ValueError, OverflowError, RecursionError) as error:
        raise ValueError('归档清单 JSON 无效') from error
    if (not isinstance(header, dict) or header.keys() != {'manifest', 'meta'}
            or not isinstance(header['meta'], dict)):
        raise ValueError('归档清单或元数据结构无效')
    manifest = header['manifest']
    if not isinstance(manifest, dict) or manifest.keys() != {'format_version', 'min_reader_version', 'files'}:
        raise ValueError('归档清单字段无效')
    for key, expected in [('format_version', FORMAT_VERSION), ('min_reader_version', MIN_READER_VERSION)]:
        if type(manifest[key]) is not int or manifest[key] != expected:
            raise ValueError('不支持的归档格式或最低读取版本')
    rows = manifest['files']
    if not isinstance(rows, list) or len(rows) > MAX_FILES:
        raise ValueError('归档文件列表无效或数量超限')
    for row in rows:
        if (not isinstance(row, dict) or row.keys() != {'path', 'size', 'sha256'}
                or not isinstance(row['sha256'], str) or not re.fullmatch('[0-9a-f]{64}', row['sha256'])):
            raise ValueError('归档仅支持带大小与 SHA-256 摘要的普通文件')
    _check_members((row['path'], row['size']) for row in rows)
    return rows, header['meta']


def archive_header(files, meta):
    if not isinstance(meta, dict) or any(not isinstance(data, bytes) for data in files.values()):
        raise ValueError('元数据应为字典，文件内容应为字节串')
    _check_members((name, len(data)) for name, data in files.items())
    manifest = {
        'format_version': FORMAT_VERSION,
        'min_reader_version': MIN_READER_VERSION,
        'files': [{'path': name, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
                  for name, data in files.items()],
    }
    header = _encode({'manifest': manifest, 'meta': meta})
    if _decode(header)[1] != meta:
        raise ValueError('元数据不能无损往返 JSON')
    return header


def _write_frame(stream, digest, data):
    try:
        packed = zlib.compress(data)
    except zlib.error as error:
        raise ValueError('归档压缩失败') from error
    if stream.tell() + 4 + len(packed) + digest.digest_size > MAX_ARCHIVE_BYTES:
        raise ValueError('压缩归档大小超限')
    for block in (len(packed).to_bytes(4, 'big'), packed):
        stream.write(block)
        digest.update(block)


def _read_frame(stream, digest, limit):
    prefix = stream.read(4)
    length = int.from_bytes(prefix, 'big')
    # 为不可压缩的输入留出 zlib 开销，绝不直接按不可信的长度分配内存。
    if (len(prefix) != 4 or not 0 < length <= limit + 65536
            or stream.tell() + length + digest.digest_size > MAX_ARCHIVE_BYTES):
        raise ValueError('归档压缩帧长度无效')
    packed = stream.read(length)
    if len(packed) != length:
        raise ValueError('归档压缩帧不完整')
    digest.update(prefix)
    digest.update(packed)
    decoder = zlib.decompressobj()
    try:
        data = decoder.decompress(packed, limit + 1)
    except zlib.error as error:
        raise ValueError('归档压缩帧损坏') from error
    if len(data) > limit or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError('归档解压超限、截断或含多余数据')
    return data


# 逐段锚定目录，读写均不跟随父链上的链接。旧版 macOS Python 3.8
# 缺少 dir_fd 时，仍用同一目录描述符调用系统的 *at 接口。
def _system_call(name, types, *args):
    function = getattr(ctypes.CDLL(None, use_errno=True), name, None)
    if function is None:
        raise ValueError('当前系统不支持安全归档文件操作')
    function.argtypes = types
    result = function(*args)
    if result < 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    return result


def _open_at(directory, name, flags):
    flags |= os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    if os.open in os.supports_dir_fd:
        return os.open(name, flags, 0o600, dir_fd=directory)
    return _system_call('openat', [ctypes.c_int, ctypes.c_char_p, ctypes.c_int],
                        directory, os.fsencode(name), flags, 0o600)


@contextmanager
def _parent(path):
    if not isinstance(path, Path) or not path.name or '..' in path.parts or '\x00' in str(path):
        raise ValueError('归档文件位置无效')
    if sys.platform not in ('darwin', 'linux'):
        raise ValueError('安全归档目前支持 macOS 和 Linux')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(path.anchor or '.', flags)
    try:
        parts = path.parent.parts
        for part in (parts[1:] if path.anchor else parts):
            child = _open_at(directory, part, flags)
            os.close(directory)
            directory = child
        yield directory
    finally:
        os.close(directory)


def _publish(directory, temporary, name):
    # RENAME_EXCL / RENAME_NOREPLACE，发布时目标即使是悬空链接也必须失败。
    function, flag = ('renameatx_np', 4) if sys.platform == 'darwin' else ('renameat2', 1)
    _system_call(function, [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint],
                 directory, os.fsencode(temporary), directory, os.fsencode(name), flag)


def rename_new(source, destination):
    # 使用与归档发布相同的排他原语。目录描述符逐层打开，拒绝路径被替换为链接。
    function, flag = ('renameatx_np', 4) if sys.platform == 'darwin' else ('renameat2', 1)
    with _parent(source) as left, _parent(destination) as right:
        _system_call(function, [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint],
                     left, os.fsencode(source.name), right, os.fsencode(destination.name), flag)
        os.fsync(right)


def _named_stat(directory, name):
    fd = _open_at(directory, name, os.O_RDONLY)
    try:
        return os.fstat(fd)
    finally:
        os.close(fd)


def _check_snapshot(path, directory, name, before):
    with _parent(path) as current:
        if not os.path.samestat(os.fstat(directory), os.fstat(current)):
            raise ValueError('归档所在目录已变更')
        after = _named_stat(current, name)
    if (not os.path.samestat(before, after) or after.st_nlink != 1
            or after.st_size != before.st_size or after.st_mode != before.st_mode
            or after.st_ctime_ns != before.st_ctime_ns or after.st_mtime_ns != before.st_mtime_ns):
        raise ValueError('归档文件在读写期间已变更')


def _verify_staged(stream, expected):
    # 发布前按拟写长度回读，限制异常增长的文件，避免发布截断或被改写的包。
    remaining = stream.tell() - len(expected)
    stream.seek(0)
    actual = hashlib.sha256()
    while remaining > 0:
        block = stream.read(min(remaining, 1024 * 1024))
        if not block:
            raise ValueError('归档临时文件不完整')
        actual.update(block)
        remaining -= len(block)
    if actual.digest() != expected or stream.read(len(expected) + 1) != expected:
        raise ValueError('归档临时文件校验失败')


@contextmanager
def _new_archive(path, digest):
    with _parent(path) as directory:
        temporary = '.aw-' + secrets.token_hex(16) + '.tmp'
        fd = _open_at(directory, temporary, os.O_CREAT | os.O_EXCL | os.O_RDWR)
        original = os.fstat(fd)
        try:
            with os.fdopen(fd, 'w+b') as stream:
                os.fchmod(fd, 0o600)
                yield stream
                stream.flush()
                os.fsync(fd)
                staged = os.fstat(fd)
                if staged.st_nlink != 1 or stat.S_IMODE(staged.st_mode) != 0o600:
                    raise ValueError('归档临时文件存在链接或权限异常')
                _verify_staged(stream, digest.digest())
                _check_snapshot(path, directory, temporary, staged)
            _publish(directory, temporary, path.name)
        except BaseException:
            try:
                if os.path.samestat(original, _named_stat(directory, temporary)):
                    _system_call('unlinkat', [ctypes.c_int, ctypes.c_char_p, ctypes.c_int],
                                 directory, os.fsencode(temporary), 0)
            except OSError:
                pass  # 保留首个错误，不能按名称删除被换入的对象。
            raise


def write_archive(path: Path, files: dict[str, bytes], meta: dict) -> None:
    """在已存在的目录中排他发布 0600 私有包。meta 必须能无损往返 JSON。"""
    if not isinstance(files, dict) or len(files) > MAX_FILES:
        raise ValueError('归档文件字典无效或数量超限')
    files = files.copy()
    header = archive_header(files, meta)
    digest = hashlib.sha256(_MAGIC)
    with _new_archive(path, digest) as stream:
        stream.write(_MAGIC)
        _write_frame(stream, digest, header)
        for content in files.values():
            _write_frame(stream, digest, content)
        stream.write(digest.digest())


def read_archive(path: Path) -> tuple[dict[str, bytes], dict]:
    """完整校验后才返回内容和调用方元数据，不在文件系统还原任何成员。"""
    with _parent(path) as directory:
        fd = _open_at(directory, path.name, os.O_RDONLY)
        with os.fdopen(fd, 'rb') as stream:
            original = os.fstat(fd)
            if not stat.S_ISREG(original.st_mode) or original.st_nlink != 1:
                raise ValueError('归档必须是无链接的普通文件')
            if original.st_size > MAX_ARCHIVE_BYTES or stream.read(len(_MAGIC)) != _MAGIC:
                raise ValueError('归档超限或格式不受支持')
            digest = hashlib.sha256(_MAGIC)
            rows, meta = _decode(_read_frame(stream, digest, MAX_HEADER_BYTES))
            files = {}
            for row in rows:
                data = _read_frame(stream, digest, row['size'])
                if len(data) != row['size'] or hashlib.sha256(data).hexdigest() != row['sha256']:
                    raise ValueError('归档文件大小或摘要不匹配')
                files[row['path']] = data
            if stream.read(digest.digest_size + 1) != digest.digest():
                raise ValueError('归档摘要不匹配或含多余内容')
            _check_snapshot(path, directory, path.name, original)
            return files, meta
