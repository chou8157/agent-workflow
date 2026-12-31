"""只读采集获准的工作空间原件。范围、复制许可和活动证据完整性分别判定。"""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from datetime import date
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat

import artifact_policy
import delivery_context
import document_baseline
import task_context
import workspace_inventory as source
from workspace_archive import ArchiveLimit, check_capacity, MAX_FILE_BYTES, MAX_TOTAL_BYTES, validate_path
from workspace_incremental import validate_records
from workspace_store import verification_grants

FLOW = task_context.WORKFLOW_DIR
RECORDS = FLOW + '/30-records'
ITEMS = RECORDS + '/work-items'
PUBLISHED = RECORDS + '/delivery/published'
STAGING = RECORDS + '/delivery/staging'
BASELINE = document_baseline.BASELINE_FILE
CORE = ('README.md', 'work-item.md', 'current-status.md', task_context.STATE_FILENAME)
PUBLIC = ('00-core', '10-project', '15-modules', '20-gates')
IGNORE = {'cache', '__pycache__', 'tmp', 'temp', 'node_modules', 'backups', 'locks'}
SECRET_NAME = re.compile(r'(?i)(?:^|[._-])(?:credentials?|secrets?|passwords?|id_rsa|id_ed25519|pem|key|p12|pfx)(?:[._-]|$)')
SECRET = re.compile(
    r'(?i)\b[a-z][a-z0-9+.-]*://[^\s/@]+@|-----BEGIN [\w ]*PRIVATE KEY-----|'
    r'\bbearer\s+\S+|\b(?:gh[pousr]_|github_pat_|sk-[a-z]*-?)[\w-]{12,}|'
    r'(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|authorization|密码|密钥|口令)'
    r'''["'`]?\s*[:=：]\s*["'`]?[^\s"'`,}]+''')
ABSOLUTE = re.compile(
    r'''(?i)(?:(?<![a-z])[a-z]:[\\/]|\\\\[^\\\s]+\\|file:/+|(?<![\w./:])/(?!/)[^/\s`<>"']+/|'''
    r'(?<![a-z0-9_./-])/(?:Users|home|root|private|tmp|var|etc|mnt|Volumes|opt|srv|data)/)')
DEADLINE = re.compile(
    r'(?i)(?:保留至|保存至|保留期限|销毁(?:日期|期限|时间)?|到期(?:日|时间)?|截止日期|'
    r'expir(?:es?|y)(?:[_-]?(?:at|on|date))?|ret(?:ain|ention)[_-]?until|delete[_-]?(?:by|at|after)|'
    r'hard[_-]?deadline)[^\d]{0,12}\d{4}[-年/.]\d{1,2}[-月/.]\d{1,2}|'
    r'\d{4}[-年/.]\d{1,2}[-月/.]\d{1,2}(?:日|[ T]\d{1,2}:\d{2}(?::\d{2})?)?.{0,6}(?:销毁|删除|到期)|\|\s*`?\d{4}-\d{2}-\d{2}`?\s*\|[^|\n]+\|\s*`?[\da-f]{64}')


RETENTION_UNVERIFIED = '无法核实原件保留期限，暂停复制。请核对相关工作项的清单与逐件许可，再重新预览或单独执行 backup'


class _Restricted(ValueError):
    """仅含可公开的原因，不携带原始路径、正文或异常详情。"""


def _relative(name):
    try:
        validate_path(name)
        return True
    except ValueError:
        return False


def _ignored(name):
    return (name.startswith(('.', '~')) or name.casefold() in IGNORE or
            name.lower().endswith(('~', '.lock', '.tmp', '.bak', '.swp', '.conflict.md')))


@contextmanager
def _directory(root, relative):
    """复用盘点的目录保护。宿主不支持 dir_fd 时逐层核对实际目录。"""
    with ExitStack() as stack:
        try:
            folder = stack.enter_context(source._directory(root, root=True))
            for part in PurePosixPath(relative).parts:
                folder = stack.enter_context(source._child(folder, part))
        except ValueError:
            raise _Restricted('拒绝跨入其他工作空间') from None
        yield folder


_OPEN_FOLDER = ContextVar('workspace_open_folder', default=None)


@contextmanager
def _parent(root, folder):
    opened = _OPEN_FOLDER.get()
    if opened is not None and opened[:2] == (root, folder):
        yield opened[2]
    else:
        with _directory(root, folder) as parent:
            yield parent


def _read(root, name, expected=None):
    if not _relative(name):
        raise _Restricted('路径越界或不规范')
    folder, _, leaf = name.rpartition('/')
    with _parent(root, folder) as parent:
        info = source._stat(parent, leaf)
        if expected is not None and source.candidate_stamp(info) != expected:
            raise _Restricted('候选文件已变化，请重新列出候选')
        if not source._regular(info):
            raise _Restricted('拒绝链接或特殊文件')
        if info.st_size > MAX_FILE_BYTES:
            raise _Restricted('超过归档单文件上限')
        with source._file(parent, leaf, info) as stream:
            raw = stream.read(info.st_size + 1)
            if len(raw) != info.st_size:
                raise ValueError('采集期间文件已变化')
            return raw


def check_protection_deadline(raw, relative):
    """升级日志会原样保存写前内容，连同 JSON 转义的基线原文一并检查。"""
    text = raw.decode('utf-8', errors='replace')
    if relative.endswith('.json'):
        try:
            text += '\n' + json.dumps(json.loads(text), ensure_ascii=False)
        except (ValueError, RecursionError):
            raise ValueError('无法核对升级保护点的留存期限') from None
    if DEADLINE.search(text):
        raise ValueError('升级保护点含硬性保留期限，无法保证按期清理，已停止升级')


def _check_text(text, grants):
    if DEADLINE.search(text):
        raise _Restricted('含硬性保留期限')
    if SECRET.search(text):
        raise _Restricted('疑似含凭据')
    # 模板命令中的示例参数，不能连带豁免其子路径或同一行的其他实参。
    text = text.replace('task_context.py /path/to/project create ', 'task_context.py PROJECT create ')
    if 'paths' not in grants and ABSOLUTE.search(text):
        raise _Restricted('正文含未获准的绝对路径')


def _json(text):
    def unique(pairs):
        value = dict(pairs)
        if len(pairs) != len(value):
            raise ValueError('JSON 键重复')
        return value
    return json.loads(text, object_pairs_hook=unique)


def _agents(text, grants):
    # 与升级共用受管标记和 Markdown 围栏判定。混合文件不得裁剪后冒充原件。
    spans = document_baseline._managed_spans(text)
    if spans and 'agents-managed' not in grants:
        raise _Restricted('AGENTS.md 受管段未授权')
    if 'agents-user' not in grants:
        for start, end in reversed(list(spans.values())):
            text = text[:start] + text[end:]
        if not spans or any(line.strip() and not (document_baseline.MANAGED_START.fullmatch(line)
                                                   or document_baseline.MANAGED_END.fullmatch(line))
                            for line in text.splitlines()):
            raise _Restricted('AGENTS.md 用户正文未授权')


def _baseline(value, grants):
    # 校验同一次读取的字节。升级读取器会忽略未知字段，原样复制时还须拒绝夹带内容。
    if document_baseline._validate_baseline(None, value) != value:
        raise _Restricted('基线包含未知条目')
    for name, entry in value['documents'].items():
        _check_text(entry['content'], grants)
        if name == 'AGENTS.md':
            _agents(entry['content'], grants)
    if 'adopted' in value:
        if 'agents-managed' not in grants:
            raise _Restricted('基线受管段未授权')
        _check_text(value['adopted']['workflow-upgrade'], grants)


def _manifest(text):
    """按 v7 六列清单解析许可。不得调用会读取全部原件的工作项检查。"""
    prose = '\n'.join(line for line in text.splitlines() if not line.strip().startswith('|'))
    if DEADLINE.search(prose):
        raise _Restricted('清单正文含整体保留期限')
    rows = {}
    header = False
    for line in text.splitlines():
        if not line.strip().startswith('|'):
            continue
        cells = [v.strip().strip('`') for v in line.strip().strip('|').split('|')]
        if cells == artifact_policy.MANIFEST_HEADER:
            header = True
            continue
        if all(re.fullmatch(r':?-{3,}:?', v) for v in cells):
            continue
        if not header or len(cells) != 6 or not all(cells):
            raise _Restricted('原件授权清单格式无效')
        name, _, _, expiry, _, digest = cells
        if (not _relative(name) or name in rows or name.casefold() == 'readme.md' or re.search(r'[\[\]]', name)
                or any(v in ('待补充', '待确认', '无', '-', 'TODO') for v in cells[1:5])
                or not re.fullmatch('[0-9a-f]{64}', digest)):
            raise _Restricted('原件授权清单条目无效或重复')
        rows[name] = (expiry, digest, line)
    if not header:
        raise _Restricted('缺少原件授权清单表头')
    return rows


def approval_rows(root, grants):
    """将长期备份许可绑定到逐件清单原行。无效或未登记的原件不预授未来许可。"""
    approvals = {}
    manifests = {}
    for grant in grants:
        if not grant.startswith('evidence:'):
            continue
        path = grant[len('evidence:'):]
        folder, name = path.split('/evidence/', 1)
        try:
            if folder not in manifests:
                manifests[folder] = _manifest(_read(root, folder + '/evidence/README.md').decode())
            expiry, _, line = manifests[folder][name]
            if expiry == '长期':
                approvals[path] = hashlib.sha256(line.encode()).hexdigest()
        except (OSError, ValueError, KeyError):
            continue
    return approvals


class DailyMarkdownChecks:
    """仅供同一次日常备份的两轮采集共享，保留通过筛查的原始字节引用。"""

    def __init__(self):
        self._checked = {}

    def check(self, root, name, grants, raw, text):
        key = (root, name, grants)
        if self._checked.get(key) != raw:
            _check_text(text, grants)
            self._checked[key] = raw


class _Collection:
    def __init__(self, root, grants, approvals, previous, daily_markdown=None):
        self.daily_markdown = daily_markdown
        self.approvals = approvals
        self.previous = previous or {}
        self.root = root
        self.grants = grants
        self.files = {}
        self.gaps = set()
        self.restricted = set()
        self.blocked = set()
        self.derived = []
        self.partial = set()
        self.total = 0
        self.expiring = {}
        self.verify_only = verification_grants(grants)
        self.pending_folders = {g[len('evidence:'):].split('/evidence/', 1)[0] + '/evidence'
                                for g in grants if g.startswith('evidence:')}
        self.verification_budget = MAX_TOTAL_BYTES

    def unknown_retention(self, reason):
        self.gap(reason, restricted=True)
        self.gap(RETENTION_UNVERIFIED, restricted=True)

    def put(self, name, raw):
        self.total += len(raw) - len(self.files.get(name, b''))
        check_capacity(len(self.files) + (name not in self.files), self.total)
        self.files[name] = raw

    def omit(self, name):
        self.total -= len(self.files.pop(name))

    def exclude_copies(self):
        # 只识别整件和原样逐行嵌入。核验受阻时仍尽量从只读预览排除已知副本。
        if not self.expiring:
            return
        # 限制逐行比对总量，无法核实则停写，避免反复散列大段正文。
        budget = MAX_TOTAL_BYTES * 4

        def matches(raw):
            nonlocal budget
            if hashlib.sha256(raw).hexdigest() in self.expiring:
                return True
            for size, digests in sizes.items():
                if len(raw) <= size:
                    continue
                start = 0
                while start + size <= len(raw):
                    budget -= max(size, 256)
                    if budget < 0:
                        raise ValueError('限期原件副本核对量过大，请分批复核授权范围')
                    if hashlib.sha256(memoryview(raw)[start:start + size]).hexdigest() in digests:
                        return True
                    start = raw.find(b'\n', start) + 1
                    if not start:
                        break
            return False

        sizes = {}
        for digest, size in self.expiring.items():
            if size:
                sizes.setdefault(size, set()).add(digest)
        for name, raw in list(self.files.items()):
            if name == BASELINE:
                baseline = json.loads(raw)
                embedded = [doc['content'] for doc in baseline['documents'].values()]
                embedded.extend(baseline.get('adopted', {}).values())
            else:
                embedded = []
            if matches(raw) or any(matches(text.encode()) for text in embedded):
                self.omit(name)
                self.gap('文档含有硬性保留期限的原件副本', restricted=True)
                if name.startswith(ITEMS + '/'):
                    self.partial.add(name[len(ITEMS) + 1:].split('/')[0])

    def gap(self, reason, *, restricted=False, block=None):
        self.gaps.add(reason)
        if restricted:
            self.restricted.add(reason)
        if block:
            self.blocked.add(block)

    def entries(self, folder, label, *, names_only=False):
        try:
            with _directory(self.root, folder) as parent:
                try:
                    names = os.listdir(parent)
                except (TypeError, NotImplementedError):
                    path = self.root / folder
                    if not isinstance(parent, int) or not os.path.samestat(os.fstat(parent), path.lstat()):
                        raise _Restricted('目录已变化') from None
                    names = os.listdir(path)
                if folder == STAGING and names_only:
                    return dict.fromkeys(names)
                if folder == PUBLISHED:
                    names = self.publication_names(set(names), label)
                # 身份、锁及事务由调用方处理，连文件属性也不采集。
                return {name: None if names_only else source._stat(parent, name).st_mode
                        for name in sorted(names) if not _ignored(name) or
                        (folder == FLOW and name == '.document-baseline.json')}
        except FileNotFoundError:
            self.gap(label + '目录缺失')
        except (OSError, _Restricted):
            if folder == ITEMS or folder == ITEMS + '/' + label:
                self.unknown_retention(label + '目录不可安全访问')
            else:
                self.gap(label + '目录不可安全访问', restricted=True)
        return {}

    def publication_names(self, names, label):
        # 特殊 ID 的正文和 JSON 可能只有一端命中临时文件过滤规则。
        # 仅对获准发布目录的顶层配对放行，仍经 take 检查敏感内容和链接。
        special = {leaf.rsplit('.', 1)[0] for leaf in names
                   if leaf.endswith(('.md', '.json')) and _ignored(leaf)}
        for key in sorted(special):
            body, meta = key + '.md', key + '.json'
            paired = body in names and meta in names
            names.difference_update((body, meta))
            md, side = PUBLISHED + '/' + body, PUBLISHED + '/' + meta
            try:
                delivery_context.validate_artifact_id(key)
                data = self.take(side, label) if paired else None
                if not isinstance(data, dict) or data.get('artifact_id') != key:
                    raise ValueError('发布件缺少匹配的元数据')
                delivery_context.validate_metadata(data)
                if data['status'] not in ('published', 'superseded', 'withdrawn'):
                    raise ValueError('非发布记录')
                self.take(md, label)
                if md not in self.files:
                    raise ValueError('缺少正文')
                delivery_context.validate_published_digest(data, hashlib.sha256(self.files[md]).hexdigest())
            except ArchiveLimit:
                raise
            except ValueError:
                for name in (md, side):
                    if name in self.files:
                        self.omit(name)
                self.gap('发布目录存在无法核验的特殊名称文件，未带出，请核对原件', restricted=True)
        return names

    def take(self, name, label, *, binary=False, digest=None, file_paths=None, expected=None):
        try:
            grants = self.grants
            if file_paths is not None and name not in file_paths:
                grants = grants.difference({'paths'})
            if SECRET_NAME.search(name.rsplit('/', 1)[-1]):
                raise _Restricted('疑似凭据文件')
            raw = _read(self.root, name, expected) if expected is not None else _read(self.root, name)
            if file_paths is not None:
                # 路径授权允许编辑器替换原件，每个新版本仍需重新检查。
                if name.lower().endswith('.pdf'):
                    if not raw.startswith(b'%PDF-'):
                        raise _Restricted('报告格式已变化，请重新核对')
                elif not name.lower().endswith('.xlsx'):
                    try:
                        if b'\x00' in raw:
                            raise _Restricted('无法核对二进制成果，请人工核对原件')
                        raw.decode('utf-8')
                    except UnicodeDecodeError:
                        raise _Restricted('无法核对二进制成果，请人工核对原件') from None
            # 发布前同一范围的第二次采集，逐字节匹配才复用普通文档筛查结果。
            if not binary and name.endswith('.md') and raw == self.previous.get(name):
                self.put(name, raw)
                return None
            if digest is not None and hashlib.sha256(raw).hexdigest() != digest:
                raise _Restricted('原件与授权清单摘要不符')
            if binary and not name.endswith('.json') and (name.lower().endswith('.xlsx') or
                    (raw.startswith(b'PK\x03\x04') and b'xl/workbook.xml' in raw)):
                from workspace_xlsx import check_workbook, UncheckedWorkbook
                try:
                    check_workbook(raw, lambda text: _check_text(text, grants))
                except UncheckedWorkbook as error:
                    raise _Restricted(f'{error}，请人工核对原件') from None
                self.put(name, raw)
                return None
            text = raw.decode('utf-8', errors='replace' if binary else 'strict')
            if not binary and ('\0' in text or not text.strip()):
                raise ValueError('无效正文')
            # 已复核目录、文件身份、格式和完整字节。普通 previous 不证明外部文件曾获许可。
            if (self.daily_markdown is not None and binary and file_paths is not None
                    and digest is None and name.lower().endswith('.md')):
                self.daily_markdown.check(self.root, name, grants, raw, text)
            else:
                _check_text(text, grants)
            value = None
            if name.endswith('.json'):
                value = _json(text)
                # 先还原 JSON 转义，避免转义的路径和内嵌正文绕过检查。
                _check_text(json.dumps(value, ensure_ascii=False), grants)
            if name == 'AGENTS.md':
                _agents(text, self.grants)
            elif name == BASELINE:
                _baseline(value, self.grants)
            elif name.startswith(ITEMS + '/') and name.endswith('/.state.json'):
                if not isinstance(value, dict):
                    raise ValueError('状态必须是对象')
                task_context.validate_state(value, label)
            self.put(name, raw)
            return value
        except ArchiveLimit:
            raise
        except _Restricted as error:
            self.gap(f'{label}：{error}', restricted=True)
        except FileNotFoundError:
            self.gap(label + '文件缺失')
        except OSError:
            self.gap(label + '文件不可安全访问', restricted=True)
        except (ValueError, RecursionError):
            self.gap(label + '文件格式或内容无效', restricted=name in ('AGENTS.md', BASELINE))
        return None

    def check_expiring(self, item, path, expiry, digest, line, selected):
        # 旧 evidence 许可只取文件信息辅助预览。核验通过必须另有逐件许可。
        try:
            if not selected and path not in self.verify_only:
                raise _Restricted('限期原件未获准核验')
            parent, _, leaf = path.rpartition('/')
            with _directory(self.root, parent) as directory:
                info = source._stat(directory, leaf)
            if not source._regular(info) or self.expiring.get(digest, info.st_size) != info.st_size:
                raise _Restricted('限期原件长度不可用')
            self.expiring[digest] = info.st_size
            if self.verify_only.get(path) != hashlib.sha256(line.encode()).hexdigest():
                raise _Restricted('缺少限期原件核验许可或清单行已变更')
            deadline = date.fromisoformat(expiry)
            if deadline.isoformat() != expiry or deadline < date.today():
                raise _Restricted('限期原件授权已过期或日期无效')
            if SECRET_NAME.search(leaf) or any(_ignored(part) for part in path.split('/evidence/', 1)[1].split('/')):
                raise _Restricted('限期原件路径不安全')
            if info.st_size > self.verification_budget:
                raise _Restricted('限期原件核验量超过上限')
            self.verification_budget -= info.st_size
            raw = _read(self.root, path, source.candidate_stamp(info))
            if hashlib.sha256(raw).hexdigest() != digest:
                raise _Restricted('限期原件与清单摘要不符')
            del self.verify_only[path]
        except _Restricted as error:
            self.unknown_retention(f'{item}：{error}')
        except (OSError, ValueError):
            self.unknown_retention(item + ' 限期原件或日期无法核实')

    def evidence(self, folder, item):
        self.pending_folders.discard(folder)
        was_partial = item in self.partial
        self.partial.add(item)
        prefix = 'evidence:' + folder + '/'
        selected = {v[len(prefix):] for v in self.grants if v.startswith(prefix)}
        verify = {p[len(folder) + 1:] for p in self.verify_only if p.startswith(folder + '/')}
        if not selected and not verify:
            self.unknown_retention(item + ' 原件未逐件授权')
            return
        index = folder + '/README.md'
        try:
            raw = _read(self.root, index)
            text = raw.decode('utf-8')
            rows = _manifest(text)
        except _Restricted as error:
            self.unknown_retention(f'{item}：{error}')
            return
        except (OSError, ValueError):
            self.unknown_retention(item + ' 原件授权清单缺失或无效')
            return
        if (selected | verify) - rows.keys():
            self.unknown_retention(item + ' 指定原件未登记')
        included = []
        for name, (expiry, digest, line) in rows.items():
            path = folder + '/' + name
            try:
                if expiry != '长期':
                    self.check_expiring(item, path, expiry, digest, line, name in selected)
                    raise _Restricted('原件有硬性保留期限')
                if name in verify:
                    self.unknown_retention(item + ' 限期原件清单已变更，请重新核对许可')
                if name not in selected:
                    raise _Restricted('原件未逐件授权')
                if any(_ignored(part) for part in name.split('/')):
                    raise _Restricted('原件路径不安全')
                if self.approvals is not None and self.approvals.get(path) != hashlib.sha256(line.encode()).hexdigest():
                    raise _Restricted('原件或授权行变化，须重新授权备份')
                _check_text(line, self.grants)
                self.take(path, item, binary=True, digest=digest)
            except _Restricted as error:
                self.gap(f'{item}：{error}', restricted=True)
            if path in self.files:
                included.append(line)
        # 混合清单不能连带泄露未选原件的名称、用途、授权原话和摘要。
        if not included:
            return
        if len(included) == len(rows):
            try:
                _check_text(text, self.grants)
                self.put(index, raw)
                if not was_partial:
                    self.partial.discard(item)
                return
            except _Restricted as error:
                self.gap(f'{item}：{error}', restricted=True)
        # 只保留已核验的原始授权行。显式区分派生清单与原件，不沿用源清单摘要。
        header = '| ' + ' | '.join(artifact_policy.MANIFEST_HEADER) + ' |'
        self.put(index, ('\n'.join([header, '| --- ' * 6 + '|', *included]) + '\n').encode())
        self.derived.append(index)
        self.gap(item + ' 原件清单仅保留已核验的授权行')

    def documents(self, folder, label, *, item=False):
        pending = [folder]
        while pending:
            current = pending.pop()
            entries = self.entries(current, label)
            if not entries:
                continue
            # 一次目录遍历共用句柄。逐件核实文件，退出时逐级核对父目录身份与变更时间。
            with _directory(self.root, current) as parent:
                token = _OPEN_FOLDER.set((self.root, current, parent))
                try:
                    self._documents(entries, current, folder, label, item, pending)
                finally:
                    _OPEN_FOLDER.reset(token)

    def _documents(self, entries, current, folder, label, item, pending):
        for leaf, mode in entries.items():
            name = current + '/' + leaf
            if not leaf.endswith(('.md', '.json')) and not _relative(name):
                self.gap(label + ' 文件名无法安全迁移', restricted=True)
                continue
            if leaf.casefold() == 'evidence':
                if item and current == folder and leaf == 'evidence':
                    self.evidence(name, label)
                elif item and current == folder:
                    self.unknown_retention(label + ' 原件目录名称不规范')
                else:
                    self.gap(label + ' 原件目录不在工作项授权范围', restricted=True)
            elif stat.S_ISDIR(mode):
                pending.append(name)
            elif stat.S_ISLNK(mode):
                self.gap(label + ' 拒绝链接', restricted=True)
                if item:
                    self.partial.add(label)
            elif leaf.endswith('.md') or (folder == PUBLISHED and leaf.endswith('.json')):
                self.take(name, label)
                if item and name not in self.files:
                    self.partial.add(label)
            else:
                self.gap(label + ' 已略过非工作流文档')

    def public(self, quick):
        flow = self.entries(FLOW, '工作流', names_only=True)
        if {'agents-managed', 'agents-user'}.isdisjoint(self.grants):
            try:
                with _directory(self.root, '') as root:
                    source._stat(root, 'AGENTS.md')
                self.gap('AGENTS.md 未授权', restricted=True)
            except FileNotFoundError:
                self.gap('AGENTS.md 文件缺失')
            except (OSError, _Restricted):
                self.gap('AGENTS.md 不可安全访问', restricted=True)
        else:
            self.take('AGENTS.md', 'AGENTS.md')
        if '.document-baseline.json' in flow:
            if 'baseline' in self.grants:
                self.take(BASELINE, '文档基线')
            else:
                self.gap('文档基线未授权', restricted=True)
        for leaf in ('README.md', 'WORKFLOW_VERSION', '.capabilities.json'):
            self.take(FLOW + '/' + leaf, leaf)
        for leaf in PUBLIC:
            if leaf in flow:
                self.documents(FLOW + '/' + leaf, '公共文档')
        if quick:
            self.gap('快速包省略未选工作项及跨任务历史')
            return
        for leaf, mode in self.entries(RECORDS, '公共记录').items():
            if leaf == 'delivery':
                # 仅核对目录项，不打开草稿，也不把草稿名称写进迁移清单。
                drafts = self.entries(STAGING, '交付草稿', names_only=True)
                if any(n.endswith('.json') and n[:-5] + '.md' in drafts for n in drafts):
                    self.gap('暂存区有草稿或发布留底，未获准迁移，续办前请核对原件')
                if 'published' in self.grants:
                    self.documents(PUBLISHED, '已发布交付物')
                else:
                    self.gap('已发布交付物未授权', restricted=True)
            elif leaf in ('adr', 'fix-backlog') and stat.S_ISDIR(mode):
                self.documents(RECORDS + '/' + leaf, '决策' if leaf == 'adr' else '缺陷记录')
            elif leaf.endswith('.md'):
                self.take(RECORDS + '/' + leaf, '公共记录')
            elif leaf != 'work-items':
                self.gap('已略过未识别的公共记录或未单独获准的资料')

    def work_items(self, requested):
        entries = self.entries(ITEMS, '工作项', names_only=True)
        if 'README.md' in entries:
            self.take(ITEMS + '/README.md', '工作项入口')
        known = {n for n in entries if task_context.WORK_ITEM_ID_RE.fullmatch(n)}
        pending = set(requested) if requested is not None else known.copy()
        selected = set()
        refs = []
        while pending:
            item = pending.pop()
            if item in selected:
                continue
            selected.add(item)
            if item not in entries:
                self.gap(item + ' 工作项缺失', block=item)
                continue
            folder = ITEMS + '/' + item
            state = self.take(folder + '/.state.json', item)
            if state is not None:
                parent = state['parent']
                if parent is not None:
                    if parent not in known:
                        self.gap(item + ' 父项缺失或无效', block=item)
                    else:
                        pending.add(parent)
                records = state.get('activity_records')
                if isinstance(records, list):
                    for record in records:
                        if isinstance(record, dict) and isinstance(record.get('evidence_refs'), list):
                            refs.extend(record['evidence_refs'])
            self.documents(folder, item, item=True)
            if any(folder + '/' + leaf not in self.files for leaf in CORE):
                self.gap(item + ' 核心原件不全', block=item)
        self.shared_evidence(refs, requested is not None)
        if requested is not None and known - selected:
            # 公共文件也可能含未选工作项的限期正文。只检查目录项是否存在，
            # 不枚举未选项中的文件，不打开清单或原件，也不输出未选项名称。
            for item in known - selected:
                try:
                    with _directory(self.root, ITEMS + '/' + item) as parent:
                        try:
                            source._stat(parent, 'evidence')
                        except FileNotFoundError:
                            continue
                except (OSError, ValueError):
                    self.unknown_retention('快速包无法核对未选工作项的原件目录')
                else:
                    self.unknown_retention('快速包未核对未选工作项的原件清单')
                break
            # 项目入口或基线也可能混有未选工作项的历史，不改写受保护的原件。
            omitted = {s.encode() for s in known - selected}
            for name, raw in list(self.files.items()):
                if not name.startswith(ITEMS + '/') or name == ITEMS + '/README.md':
                    if any(m[0] in omitted for m in re.finditer(rb'W-[a-zA-Z0-9-]+', raw)):
                        self.omit(name)
                        self.gap('快速包省略混有未选工作项的公共原件')

    def shared_evidence(self, refs, quick):
        # 历史引用允许 JSON。只补公共记录和决策，不从引用扩展到其他项目或工作项。
        for ref in refs:
            name = ref.get('path') if isinstance(ref, dict) else None
            if not _relative(name) or name in self.files or not name.startswith(RECORDS + '/'):
                continue
            parts = name[len(RECORDS) + 1:].split('/')
            if any(_ignored(part) for part in parts) or not name.endswith(('.md', '.json')):
                continue
            if name.startswith(PUBLISHED + '/'):
                if 'published' not in self.grants:
                    self.gap('所需已发布交付物未授权', restricted=True)
                    continue
            elif len(parts) > 1 and parts[:-1] not in (['adr'], ['fix-backlog']):
                continue
            self.take(name, '公共证据')
            # 一段引用不能为快速包额外授权整份跨任务日志。
            if quick and name in self.files:
                count = len(self.files[name].decode().splitlines())
                if ref.get('line_start') != 1 or ref.get('line_end') != count:
                    self.omit(name)
                    self.gap('快速包未带出仅部分被引用的公共历史')

    def verify(self):
        # 与恢复共用证据范围、原始字节摘要、父链和跨项依赖校验。只查已入选字节。
        for item in validate_records(self.files):
            self.gap(item + ' 工作项依赖、状态或活动证据不完整', block=item)

    def external(self, names, bindings, file_paths, expected_files):
        for name in names:
            try:
                validate_path(name)
                if bindings is None:
                    source.safe_external(self.root, name)
                else:
                    with source.external_parent(self.root, name) as (parent, key):
                        if bindings.get(name) != key:
                            raise ValueError('成果目录已更换')
                        # 读取必须沿用刚刚核对的父目录，避免再次解析相同路径。
                        token = _OPEN_FOLDER.set((self.root, name.rpartition('/')[0], parent))
                        try:
                            self.take(name, '外部成果', binary=True, file_paths=file_paths,
                                      expected=expected_files.get(name))
                        finally:
                            _OPEN_FOLDER.reset(token)
                    continue
            except ArchiveLimit:
                raise
            except (OSError, ValueError):
                if name in self.files and bindings is not None:
                    self.omit(name)
                self.gap('外部选入路径不安全或属于受管范围', restricted=True)
                continue
            self.take(name, '外部成果', binary=True)


def collect(root: Path, *, items=None, grants=(), external=(), inventory=False, approvals=None,
            previous=None, bindings=None, file_paths=(), expected_files=None, daily_markdown=None) -> tuple[dict[str, bytes], dict]:
    """完整或按工作项采集。盘点只补充已选文件大小，不扩大读取或复制授权。

    gaps 包含全部已知缺口，restricted 只反映限制导致的排除。blocked_items
    只列核心文件、上级依赖或活动原件不全的工作项，不含单纯的可选附件缺口。
    """
    if any(isinstance(values, (str, bytes)) for values in (items, grants, external)):
        raise ValueError('工作项、许可和外部成果须逐项指定')
    if items is not None:
        items = tuple(items)
        if not items or any(not isinstance(i, str) or not task_context.WORK_ITEM_ID_RE.fullmatch(i) for i in items):
            raise ValueError('快速包须指定非空的有效工作项 ID 列表')
    grants = frozenset(grants)
    if not all(isinstance(g, str) for g in grants):
        raise ValueError('许可必须为字符串')
    result = _Collection(Path(root), grants, approvals, previous, daily_markdown)
    with source.directory_checks():
        result.public(items is not None)
        result.work_items(items)
        if result.verify_only or result.pending_folders:
            # 目录整体消失时不会经过 evidence，不能让旧副本绕过核验。
            result.unknown_retention('指定原件未完成核验，请核对原件目录和清单')
        result.external(external, bindings, file_paths, expected_files or {})
        result.exclude_copies()
    result.verify()
    files = dict(sorted(result.files.items()))
    report = dict(gaps=sorted(result.gaps), blocked_items=sorted(result.blocked),
                  restricted=bool(result.restricted), restricted_gaps=sorted(result.restricted))
    if result.partial:
        report['partial_items'] = sorted(result.partial)
    if result.derived:
        report['derived'] = sorted(result.derived)
    if inventory:
        report['sizes'] = {name: len(data) for name, data in files.items()}
    return files, report
