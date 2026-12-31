"""显式授权后的工作空间盘点。只读本地文件，不运行 Git 或解析外部配置。

清单中的路径均相对授权根，排除项仅计数。路径复核不代表已获得正文带出权限。
"""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
import hashlib
import os
from pathlib import Path
import re
import stat
import struct
import unicodedata
import zlib


_MARKERS = ('.agent-workflow', '.agent-workflow-shared', '.frontier-node.json',
            'AGENTS.md', '.git', 'agent_docs', 'stack-workflow')
_RESERVED = {name.casefold() for name in _MARKERS} | {
    'node_modules', '__pycache__', 'venv', 'tmp', 'temp', 'cache', 'logs',
    'backups', 'locks', 'thumbs.db', 'config_local.py', 'config_prod.py', 'local.settings.json',
}
_SENSITIVE = re.compile(
    r'secret|credential|password|passwd|token|private|confidential|restricted|sensitive|'
    r'api[-_ ]?key|access[-_ ]?key|id_(rsa|dsa|ecdsa|ed25519)|auth[-_ ]?key|'
    r'(^|[. _-])(keys?|auth|cookies?|passwd|env|kubeconfig|netrc|keychain|pem|p12|pfx)([. _-]|$)|'
    r'gh[pousr]_|github_pat_|glpat-|xox[baprs]-|sk-[a-z0-9_-]{12}|akia[a-z0-9]{16}|'
    r'密码|口令|密钥|私钥|凭据|令牌|敏感|受限|机密|保密|隐私|访谈原稿|身份证|手机号')
_SKIP_SUFFIXES = ('.der', '.crt', '.cer', '.jks', '.kdbx', '.p8', '.ppk', '.bak', '.conflict.md',
                  '.db', '.sqlite', '.sqlite3', '.lock', '.tmp', '.log', '.pyc', '.swp', '~', '.')
_LARGE = 10 * 1024 * 1024
_USE_FD = (os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd
           and os.listdir in os.supports_fd)


def _allowed(name):
    folded = unicodedata.normalize('NFKC', name).casefold()
    return (folded and folded == folded.strip() and not folded.startswith(('.', '~'))
            and folded not in _RESERVED and not folded.startswith('agents.md.')
            and not folded.endswith(_SKIP_SUFFIXES) and not _SENSITIVE.search(folded)
            and all(c.isprintable() and c not in '/\\:@?#%="<>|*' for c in folded))


_CHECKED_DIRS = ContextVar('workspace_checked_dirs', default=None)


@contextmanager
def directory_checks():
    """只在一次采集内复用嵌套标记检查。每次仍逐级打开并复核目录身份和变更时间。"""
    token = _CHECKED_DIRS.set(set())
    try:
        yield
    finally:
        _CHECKED_DIRS.reset(token)


class _CheckedFolder(os.PathLike):
    """旧版 macOS 无 dir_fd，每次使用路径时先核对已打开目录的身份。"""

    def __init__(self, path, info):
        self.path = path
        self.info = info

    def __fspath__(self):
        current = self.path.lstat()
        if not os.path.samestat(self.info, current) or current.st_ctime_ns != self.info.st_ctime_ns:
            raise ValueError('访问前目录已变更')
        return os.fspath(self.path)


def _target(parent, name):
    if name in ('', '.', '..') or '/' in name or '\0' in name:
        raise ValueError('路径段无效')
    if isinstance(parent, int):
        return name, {'dir_fd': parent}
    if isinstance(parent, _CheckedFolder):
        os.fspath(parent)  # 强制复核，复用已解析的 Path。
        return parent.path / name, {}
    return Path(parent) / name, {}


def _stat(parent, name):
    path, options = _target(parent, name)
    return os.stat(path, follow_symlinks=False, **options)


def _regular(info):
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1


@contextmanager
def _directory(path, *, root=False, **options):
    """逐级打开，不解析链接。旧版 macOS Python 缺少 dir_fd 时使用已核对的目录路径。"""
    if root:
        path = Path(path).absolute()
        if '..' in path.parts or any(p.is_symlink() for p in reversed(path.parents)):
            raise ValueError('授权根路径不能含链接或回退段')
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, **options)
    try:
        initial = os.fstat(fd)
        folder = fd if _USE_FD else _CheckedFolder(path, initial)
        cache = _CHECKED_DIRS.get()
        key = initial.st_dev, initial.st_ino, initial.st_ctime_ns
        if not root and (cache is None or key not in cache):
            for marker in _MARKERS:
                try:
                    _stat(folder, marker)
                except FileNotFoundError:
                    continue
                raise ValueError('嵌套空间不可访问')
            if cache is not None:
                cache.add(key)
        yield folder
        final = os.stat(path, follow_symlinks=False, **options)
        if not os.path.samestat(initial, final) or initial.st_ctime_ns != final.st_ctime_ns:
            raise ValueError('盘点期间目录已变更')
    finally:
        os.close(fd)


def _child(parent, name):
    path, options = _target(parent, name)
    return _directory(path, **options)


@contextmanager
def _file(parent, name, info):
    if not _regular(info):
        raise ValueError('仅允许无链接的普通文件')
    path, options = _target(parent, name)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, **options)
    with os.fdopen(fd, 'rb') as stream:
        current = os.fstat(fd)
        if (not _regular(current) or not os.path.samestat(info, current)
                or current.st_ctime_ns != info.st_ctime_ns):
            raise ValueError('打开前文件已变更')
        yield stream
        if (os.fstat(fd).st_ctime_ns != info.st_ctime_ns
                or not os.path.samestat(info, _stat(parent, name))):
            raise ValueError('读取期间文件已变更')


def check_external_name(relative):
    if (not isinstance(relative, str) or relative.count('/') >= 64
            or not all(_allowed(p) for p in relative.split('/'))):
        raise ValueError('外部成果路径无效、受限或属于受管资料')


def external_parent(root, relative):
    check_external_name(relative)
    return _external_directory(root, relative.split('/')[:-1])


@contextmanager
def _external_directory(root, parents):
    """逐级核对目录。绑定目录实例，允许同一目录内原子替换文件。"""
    chain = []
    with ExitStack() as stack:
        folder = stack.enter_context(_directory(root, root=True))
        for part in [None, *parents]:
            if part is not None:
                folder = stack.enter_context(_child(folder, part))
            info = os.fstat(folder) if isinstance(folder, int) else os.lstat(folder)
            chain.append((info.st_dev, info.st_ino, getattr(info, 'st_birthtime', None)))
        yield folder, hashlib.sha256(repr(chain).encode('ascii')).hexdigest()


def candidate_directory(root, relative):
    check_external_name(relative)
    return _external_directory(root, relative.split('/'))


def candidate_stamp(info):
    return (info.st_size, info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns)


def direct_candidates(folder, directory, types):
    """只看已打开目录的直接成员和元数据，不读取正文、Git 或下级目录。"""
    from workspace_archive import MAX_FILES, MAX_FILE_BYTES, validate_path
    seen, rows = set(), {}
    count = 0
    with os.scandir(folder) as entries:
        for entry in entries:
            count += 1
            if count > MAX_FILES:
                raise ValueError(f'目录条目超过 {MAX_FILES} 项，请改用 --file 逐件选择')
            name = entry.name
            # 异名同键时全部排除，不能以遍历顺序选中其中一件。
            key = unicodedata.normalize('NFKC', name).casefold()
            if key in seen:
                rows.pop(key, None)
                continue
            seen.add(key)
            if not _allowed(name) or Path(name).suffix.lower()[1:] not in types:
                continue
            try:
                path = validate_path(directory + '/' + name)
            except ValueError:
                continue
            info = _stat(folder, name)
            if _regular(info) and info.st_size <= MAX_FILE_BYTES:
                rows[key] = (path, candidate_stamp(info))
    return sorted(rows.values()), count - len(rows)


def safe_external(root: Path, relative: str) -> Path:
    """复核一个当前存在的外部文件，返回 root 下的 Path。封装时仍须核对正文和源变化。"""
    check_external_name(relative)
    *parents, name = relative.split('/')
    try:
        with ExitStack() as stack:
            folder = stack.enter_context(_directory(root, root=True))
            for part in parents:
                folder = stack.enter_context(_child(folder, part))
            if not _regular(_stat(folder, name)):
                raise ValueError('外部成果必须是无链接的普通文件')
    except OSError:
        raise OSError('外部成果路径无法安全访问') from None
    return root / relative


# Git 元数据只允许读取这些调用点指定的根内文件。忽略 gitdir、include、hooks、
# alternates、过滤器和环境变量，工作树中的路径也绝不从索引拼接后直接打开。
def _read(git, relative, limit):
    *parents, name = relative.split('/')
    with ExitStack() as stack:
        folder = git
        for part in parents:
            folder = stack.enter_context(_child(folder, part))
        info = _stat(folder, name)
        if info.st_size > limit:
            raise ValueError('Git 元数据过大')
        with _file(folder, name, info) as stream:
            data = stream.read(limit + 1)
            if len(data) != info.st_size:
                raise ValueError('Git 元数据长度异常')
            return data


def _head(git):
    value = _read(git, 'HEAD', 4096).strip()
    if value.startswith(b'ref: '):
        ref = value[5:].decode('utf-8')
        if not ref.startswith('refs/heads/') or not all(_allowed(p) for p in ref.split('/')):
            return None
        try:
            value = _read(git, ref, 128).strip()
        except FileNotFoundError:
            refs = _read(git, 'packed-refs', 8 << 20).splitlines()
            target = value[5:]
            value = next((line.partition(b' ')[0] for line in refs
                          if line.partition(b' ')[2] == target), b'')
    if re.fullmatch(rb'[0-9a-f]{40}([0-9a-f]{24})?', value):
        return value.decode('ascii')
    return None


def _remote(git):
    """仅重建可识别的网络地址，不回显本机路径、用户名、口令、查询或片段。"""
    origin = False
    for line in _read(git, 'config', 256 << 10).decode('utf-8').splitlines():
        line = line.strip()
        if line.startswith('['):
            origin = bool(re.fullmatch(r'\[remote\s+"origin"\]', line, re.I))
        elif origin and re.match(r'url\s*=', line, re.I):
            url = line.split('=', 1)[1].strip().strip('"')
            url = re.split('[?#]', url, 1)[0]
            match = re.fullmatch(r'((?:https?|ssh|git)://)(?:[^/\s]*@)?'
                                 r'([a-zA-Z0-9.-]+(?::[0-9]{1,5})?)/(.+)', url, re.I)
            if match:
                scheme, host, path = match.groups()
                prefix = scheme.lower() + host + '/'
            else:
                match = re.fullmatch(r'(?:[\w.-]+@)?([a-zA-Z0-9.-]+):(.+)', url)
                if not match or ('@' not in url and '.' not in match[1]) or match[1].lower() == 'file':
                    return None
                host, path = match.groups()
                prefix = host + ':'
            parts = path.rstrip('/').split('/')
            if (not _allowed(host.split(':')[0])
                    or not re.fullmatch(r'[a-zA-Z0-9._/-]+', path)
                    or parts[0].lower() in {'home', 'users', 'private', 'tmp'}
                    or not all(_allowed(p) for p in parts)):
                return None
            return prefix + path
    return None


def _index(git, digest):
    """按目录归组普通 v2/v3 索引项。只将路径用作比对键，损坏或未知格式整体降级。"""
    raw = _read(git, 'index', 32 << 20)
    width = digest().digest_size
    data = raw[:-width]
    if len(data) < 12 or digest(data).digest() != raw[-width:]:
        raise ValueError('索引校验失败')
    magic, version, count = struct.unpack_from('>4sII', data)
    if magic != b'DIRC' or version not in (2, 3):
        raise ValueError('索引格式不支持')
    result = {}
    start = 12
    for _ in range(count):
        flags_at = start + 40 + width
        if flags_at + 2 > len(data):
            raise ValueError('索引截断')
        flags = int.from_bytes(data[flags_at:flags_at + 2], 'big')
        name_at = flags_at + (4 if flags & 0x4000 else 2)
        end = data.index(b'\0', name_at)
        name = os.fsdecode(data[name_at:end])
        if (not name or name.startswith('/') or min(end - name_at, 4095) != flags & 4095):
            raise ValueError('索引路径异常')
        parent, _, leaf = name.rpartition('/')
        mode = int.from_bytes(data[start + 24:start + 28], 'big')
        oid = data[start + 40:flags_at].hex()
        result.setdefault(parent, {})[leaf] = (mode, oid) if not flags & 0x3000 else (0, '')
        start += (end - start + 8) & ~7
    # 大写为可选扩展，必需扩展（如分拆索引 link）不能直接忽略。
    while start < len(data):
        if start + 8 > len(data) or not data[start:start + 1].isupper():
            raise ValueError('索引扩展不支持')
        start += 8 + int.from_bytes(data[start + 4:start + 8], 'big')
    if start != len(data):
        raise ValueError('索引长度异常')
    return result


def _object(git, digest, oid, kind):
    """仅核对有大小上限的松散提交和目录树，不展开包文件或读取历史正文。"""
    limit = 8 << 20
    packed = _read(git, 'objects/{}/{}'.format(oid[:2], oid[2:]), limit)
    decoder = zlib.decompressobj()
    raw = decoder.decompress(packed, limit + 1)
    header, _, body = raw.partition(b'\0')
    if (not decoder.eof or len(raw) > limit or digest(raw).hexdigest() != oid
            or header != kind + b' ' + str(len(body)).encode()):
        raise ValueError('Git 对象无效')
    return body


def _tree(git, digest, oid):
    data = _object(git, digest, oid, b'tree')
    width = digest().digest_size
    entries = {}
    start = 0
    while start < len(data):
        end = data.index(b'\0', start)
        mode, name = data[start:end].split(b' ', 1)
        start = end + 1 + width
        if start > len(data) or b'/' in name or not name:
            raise ValueError('Git 目录树异常')
        entries[os.fsdecode(name)] = (int(mode, 8), data[end + 1:start].hex())
    return entries


def _compare(folder, name, info, digest, entry):
    """比较原始字节，不触发 Git 过滤器。空串表示相同，None 表示无法核实。"""
    mode, oid = entry
    if not mode:
        return '索引冲突'
    if not stat.S_ISREG(mode) or (mode ^ info.st_mode) & stat.S_IXUSR:
        return '本地类型或执行权限差异'
    if info.st_size >= _LARGE:
        return None
    checksum = digest('blob {}\0'.format(info.st_size).encode())
    try:
        with _file(folder, name, info) as stream:
            remaining = info.st_size
            while remaining:
                block = stream.read(min(65536, remaining))
                if not block:
                    return None
                checksum.update(block)
                remaining -= len(block)
    except (OSError, ValueError):
        return None
    return '本地内容差异' if checksum.hexdigest() != oid else ''


def _asset(path, size, status, local):
    suffix = Path(path).suffix.lower()
    if suffix in {'.csv', '.tsv', '.json', '.jsonl', '.parquet', '.npy', '.sql'}:
        kind, impact = '数据集', '缺少输入时，相关分析暂不可复做'
    elif suffix in {'.md', '.txt', '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.pptx', '.ods'}:
        kind, impact = '报告或表格', '缺失将影响成果查阅与复核'
    elif suffix in {'.py', '.js', '.ts', '.go', '.java', '.rs', '.php', '.sh', '.c', '.cpp'}:
        kind, impact = '源码', '缺失可能影响开发、构建和验证'
    else:
        kind, impact = '附件或其他文件', '缺失可能影响相关资料使用或复核'
    suggestion = '按授权另行携带，不能依赖远端恢复本地内容' if local else '核实远端包含此版本后按授权重新取得'
    if size >= _LARGE or kind == '数据集':
        suggestion += '，请确认容量、数据版本及取回方式'
    return dict(path=path, size=size, large=size >= _LARGE, kind=kind,
                status=status, impact=impact, suggestion=suggestion)


def inventory(root: Path) -> dict:
    """盘点显式授权根。size 和 total_bytes 单位为字节，local_only 为候选，未自动选入。"""
    git = dict(head=None, remote=None, changes=[], pending=[], gaps=[],
               unpushed='未推送提交待核实，离线盘点无法确认远端可恢复性')
    report = dict(git=git, files=[], total_bytes=0, local_only=[], excluded=0,
                  scope='仅含授权根内通过路径复核的外部成果，跳过受管资料、敏感项、链接及其他空间',
                  impact='未选入或受限资料可能影响复工及来源复核，带出前另行确认权限')
    try:
        with ExitStack() as stack:
            folder = stack.enter_context(_directory(root, root=True))
            try:
                metadata = stack.enter_context(_child(folder, '.git'))
            except (OSError, ValueError):
                metadata = None
                git['gaps'].append('授权根无可用 Git 目录，未向上查找或跟随外部引用')
            _scan(folder, metadata, report)
    except OSError:
        raise OSError('授权根或 Git 元数据无法安全访问') from None
    return report


def _scan(root, metadata, report):
    git = report['git']
    gaps = git['gaps']
    index = tree = None
    digest = hashlib.sha1
    if metadata is not None:
        for key, read in (('head', _head), ('remote', _remote)):
            try:
                git[key] = read(metadata)
            except (OSError, ValueError):
                pass
        if not git['remote']:
            gaps.append('未取得可带出的 origin 地址，重新获取方式待核实')
        head = git['head']
        if head and len(head) == 64:
            digest = hashlib.sha256
        try:
            index = _index(metadata, digest)
        except (OSError, ValueError):
            gaps.append('索引不可用，本地独有文件及暂存状态待核实')
        if head:
            try:
                commit = _object(metadata, digest, head, b'commit')
                first = commit.partition(b'\n')[0]
                if len(first) == len(head) + 5 and re.fullmatch(b'tree [0-9a-f]+', first):
                    tree = first[5:].decode('ascii')
            except (OSError, ValueError, zlib.error):
                pass
        if not tree:
            gaps.append('HEAD 版本或提交树不可用，暂存改动待核实')

    def walk(folder, parent, tree_id):
        # None 表示基线未知，空串表示基线确定没有这个目录。
        committed = None
        if tree_id is not None:
            try:
                committed = _tree(metadata, digest, tree_id) if tree_id else {}
            except (OSError, ValueError, zlib.error):
                gap = '部分提交树不可读，暂存改动待核实'
                if gap not in gaps:
                    gaps.append(gap)
        tracked = index.get(parent, {}) if index is not None else {}
        names = set(os.listdir(folder))
        for name in sorted(names | tracked.keys() | (committed or {}).keys()):
            if not _allowed(name) or parent.count('/') >= 63:
                report['excluded'] += 1
                continue
            path = parent + '/' + name if parent else name
            before = (committed or {}).get(name)
            staged = tracked.get(name)
            if any(entry and entry[0] == 0o160000 for entry in (staged, before)):
                # 子模块即使缺少自己的 .git 标记，也不是本工作空间的资料。
                report['excluded'] += 1
                continue
            try:
                info = _stat(folder, name) if name in names else None
            except OSError:
                report['excluded'] += 1
                continue
            was_dir = before and stat.S_ISDIR(before[0])
            if info and stat.S_ISDIR(info.st_mode):
                subtree = before[1] if was_dir else (None if committed is None else '')
                with ExitStack() as stack:
                    try:
                        child = stack.enter_context(_child(folder, name))
                    except (OSError, ValueError):
                        report['excluded'] += 1
                        continue
                    # 进入后目录被替换时，整份清单失效，不能留下一半结果。
                    walk(child, path, subtree)
                continue
            if info and not _regular(info):
                report['excluded'] += 1
                continue
            changes = []
            pending = ''
            if not was_dir and committed is not None and index is not None and staged != before:
                changes.append('已暂存' + ('新增' if not before else '修改' if staged else '删除'))
            if not info:
                changes.append('本地缺失，删除或稀疏检出待核实')
            else:
                baseline = staged if index is not None else before
                if baseline:
                    difference = _compare(folder, name, info, digest, baseline)
                    if difference is None:
                        pending = '大型文件内容待核实' if info.st_size >= _LARGE else '本地内容待核实'
                        git['pending'].append(dict(path=path, status=pending))
                    elif difference:
                        changes.append(difference)
                else:
                    report['local_only'].append(path)
                status = '，'.join(filter(None, changes + [pending]))
                if not status:
                    status = '已跟踪，原始内容与本地基线一致' if baseline else '本地独有候选'
                local = bool(changes or pending or not baseline or committed is None or index is None)
                report['files'].append(_asset(path, info.st_size, status, local))
                report['total_bytes'] += info.st_size
            if changes:
                git['changes'].append(dict(path=path, status='，'.join(changes)))

    walk(root, '', tree)
