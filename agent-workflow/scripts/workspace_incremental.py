"""同一工作空间的只读记录核对与增量选择。所有路径均相对工作空间根。

调用方负责采集稳定且获准的字节、核对身份和目标隐藏占用、保护点及实际写入。
这里不读写工作空间，不解析 Markdown 指令，也不合并两个版本的工作项。
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from unicodedata import normalize

import artifact_policy
import task_context
from workspace_archive import validate_path


WORKFLOW = task_context.WORKFLOW_DIR + '/'
ITEMS = WORKFLOW + task_context.WORK_ITEMS_REL.as_posix() + '/'
STATE = task_context.STATE_FILENAME
DOCUMENTS = ('README.md', 'current-status.md', 'work-item.md')


def _check_paths(paths):
    """同时比较目录分量，防止换机后不同拼写的目录合并或文件充当父目录。"""
    spellings = {}
    for path in paths:
        validate_path(path)
        prefix = ''
        for part in path.split('/'):
            prefix = prefix + '/' + part if prefix else part
            key = normalize('NFKC', prefix).casefold()
            if spellings.setdefault(key, prefix) != prefix or (prefix != path and prefix in paths):
                raise ValueError('资料路径有大小写、Unicode 或文件与目录冲突')


def _owner(path):
    if path.startswith(ITEMS):
        item, sep, _ = path[len(ITEMS):].partition('/')
        if sep or item.startswith('W-'):
            task_context.validate_work_item_id(item)
            if not sep:
                raise ValueError('工作项目录被文件占用')
            return item
    return None


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('状态中有重复 JSON 字段')
    return result


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and '\x00' not in value


class _Evidence:
    """只给 v7 清单检查器提供内存中的原件，清单路径不能触发磁盘访问。"""
    def __init__(self, contents, name=''):
        self.contents = contents
        self.name = name

    def __truediv__(self, name):
        return _Evidence(self.contents, name)

    def read_text(self, encoding):
        return self.contents[self.name].decode(encoding)

    def open(self, mode):
        return BytesIO(self.contents[self.name])


def _documents(files, item, paths, gaps):
    prefix = ITEMS + item + '/'
    for name in DOCUMENTS:
        if prefix + name not in paths:
            gaps.add('缺少工作项文档 ' + name)
    raw = {}
    for path in paths:
        local = path[len(prefix):]
        if local == STATE:
            continue
        parts = normalize('NFKC', local).casefold().split('/')
        if any(part.startswith('.') for part in parts) or local.endswith(('.lock', '.tmp', '~')):
            gaps.add('工作项含隐藏资料、临时文件或未完成事务')
        elif local.startswith('evidence/'):
            raw[local[len('evidence/'):]] = files[path]
        elif 'evidence' in parts or not local.endswith(('.md', '.json')):
            gaps.add('工作项含非工作流资料或未登记的原件')
        elif local.startswith('progress/') and not local.endswith('.md'):
            gaps.add('进展目录含非 Markdown 资料')
        else:
            try:
                if not _text(files[path].decode('utf-8')):
                    raise ValueError
            except ValueError:
                gaps.add('工作项文档为空或不可读 ' + local)
    if raw:
        folder = _Evidence(raw)
        issues = []
        artifact_policy._evidence(folder, {name: folder / name for name in raw}, issues, date.today())
        gaps.update(issue['message'] for issue in issues)


def _reference(files, ref):
    path = ref.get('path') if isinstance(ref, dict) else None
    # 历史记录可引用 JSON。状态、原始附件及嵌套工作空间不属于活动证据。
    try:
        validate_path(path)
    except ValueError as error:
        raise ValueError('证据路径越界或不规范') from error
    if (not path.startswith(WORKFLOW) or not path.endswith(('.md', '.json'))
            or any(p.startswith('.') or p == 'evidence'
                   for p in normalize('NFKC', path[len(WORKFLOW):]).casefold().split('/'))):
        raise ValueError('证据路径越界或不支持')
    if path not in files:
        raise ValueError('缺少证据原件')
    first, last = ref.get('line_start'), ref.get('line_end')
    scope = ref.get('hash_scope', 'file')
    if type(first) is not int or type(last) is not int or not 1 <= first <= last:
        raise ValueError('证据行号无效')
    if scope not in ('file', 'lines'):
        raise ValueError('证据摘要范围无效')
    raw = files[path]
    try:
        lines = raw.decode('utf-8').splitlines(keepends=True)
    except UnicodeError as error:
        raise ValueError('证据不是 UTF-8') from error
    if last > len(lines):
        raise ValueError('证据行号越界 ' + path)
    if scope == 'lines':
        raw = ''.join(lines[first - 1:last]).encode('utf-8')
    digest = ref.get('sha256')
    if not isinstance(digest, str) or sha256(raw).hexdigest() != digest.lower():
        raise ValueError('证据摘要不符 ' + path)
    return path


def _shared_record(record):
    """旧 record 的默认 ID 不含工作项。仅对可重算且整条相同的记录兼容。"""
    refs = record.get('evidence_refs')
    if not (record['id'].startswith('activity-') and isinstance(refs, list) and len(refs) == 1
            and isinstance(refs[0], dict) and refs[0].get('hash_scope') == 'lines'):
        return None
    identity = {key: record.get(key) for key in ('date', 'summary', 'status')}
    identity['evidence_refs'] = [{k: v for k, v in refs[0].items() if k != 'sha256'}]
    raw = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    if record['id'] == 'activity-' + sha256(raw.encode()).hexdigest()[:24]:
        return json.dumps(record, ensure_ascii=False, sort_keys=True)
    return None


def _activities(files, state, item, owners, references, gaps):
    records = state.get('activity_records', [])
    if not isinstance(records, list):
        gaps.add('activity_records 必须是列表')
        return
    for index, record in enumerate(records, 1):
        label = f'活动 {index} '
        if not isinstance(record, dict) or not _text(record.get('id')):
            gaps.add(label + '缺少有效 ID')
            continue
        users = owners[record['id'].strip()]
        if item in users:
            gaps.add(label + 'ID 重复或冲突')
        users[item] = None
        day = record.get('date')
        try:
            if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError:
            gaps.add(label + '日期无效')
        if not _text(record.get('summary')) or record.get('status') not in task_context.VALID_STATUSES:
            gaps.add(label + '摘要或状态无效')
        refs = record.get('evidence_refs')
        if not isinstance(refs, list) or not refs:
            gaps.add(label + '缺少证据引用')
            continue
        seen = set()
        for number, ref in enumerate(refs, 1):
            try:
                path = _reference(files, ref)
            except ValueError as error:
                gaps.add(f'{label}引用 {number} {error}')
                continue
            if path in seen:
                gaps.add(label + '证据路径重复')
            seen.add(path)
        references.update(seen)
        if not gaps:
            users[item] = _shared_record(record)


def _state(raw):
    if raw is None:
        raise ValueError('缺少 .state.json')
    try:
        state = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_object)
        # 与状态写入器一致，拒绝非有限数和转义的孤立代理码。
        json.dumps(state, ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (ValueError, RecursionError, OverflowError) as error:
        raise ValueError('状态文件不是有效 UTF-8 JSON') from error
    if not isinstance(state, dict):
        raise ValueError('状态文件必须是对象')
    return state


def _lifecycle(state, item):
    task_context.validate_state(state, item)
    if state['parent'] is not None:
        task_context.validate_work_item_id(state['parent'])
    if state['status'] == 'blocked' and not _text(state.get('blocked_reason')):
        raise ValueError('阻塞原因无效')
    if type(state.get('completed_at_unknown', False)) is not bool:
        raise ValueError('历史完成时间标记无效')
    history = state.get('completion_history', [])
    if not isinstance(history, list):
        raise ValueError('历史完成记录必须是列表')
    records = state.get('activity_records')
    if not history:
        return
    if isinstance(records, list):
        completed = {r['id'] for r in records if isinstance(r, dict) and _text(r.get('id'))
                     and r.get('status') == 'completed'}
    else:
        completed = set()
    for row in history:
        ids = row.get('activity_ids', []) if isinstance(row, dict) else None
        if (not isinstance(ids, list) or any(not _text(key) or key not in completed for key in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError('历史完成记录的活动引用重复、缺失或无效')


def _unorderable(dependencies, items):
    """迭代排除已有发布顺序的工作项，剩下的是环及依赖环的项。"""
    pending = set(items)
    dependents = defaultdict(set)
    counts = {}
    for item in pending:
        needed = dependencies.get(item, set()) & pending
        counts[item] = len(needed)
        for dependency in needed:
            dependents[dependency].add(item)
    ready = [item for item in pending if not counts[item]]
    while ready:
        item = ready.pop()
        pending.remove(item)
        for other in dependents[item]:
            counts[other] -= 1
            if not counts[other]:
                ready.append(other)
    return pending


class _Records:
    def __init__(self, files):
        self.paths = defaultdict(set)
        self.refs = defaultdict(set)
        self.owners = defaultdict(dict)
        self.dependencies = defaultdict(set)
        self.gaps = defaultdict(set)
        for path, raw in files.items():
            if not isinstance(raw, bytes):
                raise ValueError('资料内容必须是字节')
            item = _owner(path)
            if item:
                self.paths[item].add(path)

        parents = {}
        for item, paths in self.paths.items():
            gaps = self.gaps[item]
            _documents(files, item, paths, gaps)
            try:
                state = _state(files.get(ITEMS + item + '/' + STATE))
                # 生命周期损坏时，仍要保留可辨认的活动 ID，防止重复导入。
                _activities(files, state, item, self.owners, self.refs[item], gaps)
                _lifecycle(state, item)
            except ValueError as error:
                gaps.add(str(error))
                continue
            parent = state['parent']
            if parent:
                if parent not in self.paths:
                    gaps.add('缺少父工作项 ' + parent)
                parents[item] = {parent}
                self.dependencies[item].add(parent)
            for ref in self.refs[item]:
                owner = _owner(ref)
                if owner and owner != item:
                    self.dependencies[item].add(owner)
        for item in _unorderable(parents, parents):
            self.gaps[item].add('父工作项引用成环')
        for owners in self.owners.values():
            if len(owners) > 1 and not self.shared(owners):
                for item in owners:
                    self.gaps[item].add('跨工作项活动 ID 重复或冲突')

    def shared(self, owners):
        return (not any(self.gaps[item] for item in owners) and None not in owners.values()
                and len(set(owners.values())) == 1)

    def incomplete(self, unavailable=()):
        """缺口沿反向引用传播。父项或被引用项冲突时，不可仅补它的子项。"""
        dependents = defaultdict(set)
        for item, dependencies in self.dependencies.items():
            for dependency in dependencies:
                dependents[dependency].add(item)
        seen = set(unavailable) | {item for item, reasons in self.gaps.items() if reasons}
        queue = deque(sorted(seen))
        while queue:
            dependency = queue.popleft()
            for item in dependents[dependency] - seen:
                self.gaps[item].add('父项或证据所属工作项不可用 ' + dependency)
                seen.add(item)
                queue.append(item)
        return {item: sorted(reasons) for item, reasons in sorted(self.gaps.items()) if reasons}


def validate_records(files: dict[str, bytes]) -> dict[str, list[str]]:
    """核对完整快照，返回有缺口的工作项和原因。旧项没有活动字段时保留未知。"""
    _check_paths(files)
    return _Records(files).incomplete()


def _ids(items):
    if isinstance(items, str):
        items = [items]
    result = set()
    for item in items:
        if not isinstance(item, str):
            raise ValueError('工作项 ID 必须是字符串')
        task_context.validate_work_item_id(item)
        result.add(item)
    return result


def _plan(source, target, blocked_items):
    _check_paths(source.keys() | target.keys())
    src, dst = _Records(source), _Records(target)
    target_gaps = dst.incomplete()
    for item in _ids(blocked_items):
        src.gaps[item].add('资料未获准或缺失')
    for identifier, owners in src.owners.items():
        existing = dst.owners.get(identifier, {})
        for item, record in owners.items():
            if existing.keys() - {item} and not (record and dst.shared(existing)
                                                 and record in existing.values() and not src.gaps[item]):
                src.gaps[item].add('目标已有重复或冲突的活动 ID')

    differences = {}
    for item in sorted(src.paths):
        present = item in dst.paths
        paths = src.paths[item] | dst.paths.get(item, set()) | src.refs[item]
        changed = sorted(p for p in paths if (present or p in target) and source.get(p) != target.get(p))
        if changed:
            differences[item] = changed
        elif item in target_gaps:
            src.gaps[item].add('目标同名工作项依赖不完整')
    # 完整恢复可同时还原互引证据。增量逐项发布时，新增目录须能依次独立成立。
    for item in _unorderable(src.dependencies, src.paths.keys() - dst.paths.keys()):
        src.gaps[item].add('新增工作项的父项或证据依赖成环')
    gaps = src.incomplete(differences)
    for item in gaps:
        differences.pop(item, None)
    ready = src.paths.keys() - gaps.keys() - differences.keys()
    preview = dict(available=sorted(ready - dst.paths.keys()), identical=sorted(ready & dst.paths.keys()),
                   conflicts=sorted(differences), target_only=sorted(dst.paths.keys() - src.paths.keys() - gaps.keys()),
                   incomplete=sorted(gaps), differences=differences)
    return preview, src, gaps


def compare(source: dict[str, bytes], target: dict[str, bytes], blocked_items=()) -> dict:
    """预览五类工作项。差异路径相对工作空间根，新增项的依赖也须一并选齐。"""
    return _plan(source, target, blocked_items)[0]


def selected_files(source: dict[str, bytes], target: dict[str, bytes], blocked_items, items) -> dict[str, bytes]:
    """按本次快照重新核对选择，整批拒绝不完整选择，绝不隐式补入其他工作项。"""
    preview, src, gaps = _plan(source, target, blocked_items)
    chosen = _ids(items)
    identical = set(preview['identical'])
    additions = chosen - identical
    for item in sorted(additions):
        if item in gaps:
            raise ValueError(f'{item} 资料不完整：' + '、'.join(gaps[item]))
        if item in preview['differences']:
            raise ValueError(f'{item} 存在冲突，不能覆盖目标')
        if item not in src.paths:
            raise ValueError(f'来源没有工作项 {item}')
        missing = src.dependencies[item] - chosen - identical
        if missing:
            raise ValueError(f'{item} 尚未选择父项或证据所属工作项：' + '、'.join(sorted(missing)))
    paths = set()
    for item in additions:
        paths.update(src.paths[item], src.refs[item])
    return {path: source[path] for path in sorted(paths) if path not in target}
