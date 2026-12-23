"""实验用活动收口：向单个工作项幂等追加一条结构化活动事实。

该模块只用于实验副本。它不迁移历史日志，也不更新父节点或关系库。
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import date, datetime, timezone
from pathlib import Path

if __package__:
    from . import node_workflow
    from .coordinator import _read_bytes
else:
    import node_workflow
    from coordinator import _read_bytes


ACTIVITY_STATUSES = node_workflow.ACTIVITY_STATUSES
_policy_spec = importlib.util.spec_from_file_location(
    "_activity_artifact_policy", node_workflow.STABLE_SCRIPT.with_name("artifact_policy.py"))
_artifact_policy = importlib.util.module_from_spec(_policy_spec)
_policy_spec.loader.exec_module(_artifact_policy)


class CloseoutError(ValueError):
    """收口输入或目标状态不满足实验契约。"""


def _require_clean(item):
    try:
        _artifact_policy.require_clean(item)
    except ValueError as error:
        raise CloseoutError(str(error)) from error


def _now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _load_state(item_path):
    state_path = item_path / ".state.json"
    if state_path.is_symlink() or not state_path.is_file():
        raise CloseoutError("工作项缺少可写的 .state.json")
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise CloseoutError(".state.json 无法读取或不是有效 JSON") from error
    if not isinstance(state, dict):
        raise CloseoutError(".state.json 必须是对象")
    try:
        node_workflow._stable.validate_state(state, item_path.name)
    except (ValueError, TypeError, KeyError) as error:
        raise CloseoutError(".state.json 未通过现有工作项状态校验：{}".format(error)) from error
    return state


def _evidence(project, ref):
    if not isinstance(ref, dict):
        raise CloseoutError("evidence_refs 每项必须是对象")
    relative = ref.get("path")
    expected_hash = ref.get("sha256")
    line_start, line_end = ref.get("line_start"), ref.get("line_end")
    hash_scope = ref.get("hash_scope", "file")
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise CloseoutError("证据路径必须是项目内相对路径")
    relative_path = Path(relative)
    if not relative_path.parts or ".." in relative_path.parts:
        raise CloseoutError("证据路径不能包含 ..")
    if relative_path.name == ".state.json":
        raise CloseoutError("证据不能引用 .state.json，请引用独立验证记录，避免状态写入使自身证据失效")
    if relative_path.parts[0] != ".agent-workflow" or relative_path.suffix != ".md":
        raise CloseoutError("新活动证据必须是 .agent-workflow 内的 Markdown 结论")
    if not isinstance(expected_hash, str) or len(expected_hash) != 64:
        raise CloseoutError("证据必须提供 SHA-256")
    try:
        int(expected_hash, 16)
    except ValueError as error:
        raise CloseoutError("证据 SHA-256 格式无效") from error
    if (type(line_start) is not int or type(line_end) is not int or
            line_start < 1 or line_end < line_start):
        raise CloseoutError("证据行号范围无效")
    candidate = project / relative_path
    if any(part.is_symlink() for part in (candidate,) + tuple(candidate.parents) if part != project):
        raise CloseoutError("证据路径不能包含符号链接")
    path = candidate.resolve()
    try:
        path.relative_to(project.resolve())
    except ValueError as error:
        raise CloseoutError("证据路径超出项目目录") from error
    try:
        if path.is_symlink() or not path.is_file():
            raise CloseoutError("证据文件不存在或不是普通文件")
        raw = _read_bytes(path)
        actual_hash = node_workflow.evidence_digest(raw, line_start, line_end, hash_scope)
    except CloseoutError:
        raise
    except (OSError, UnicodeError, ValueError) as error:
        raise CloseoutError("证据文件无法安全读取") from error
    if actual_hash != expected_hash.lower():
        raise CloseoutError("证据文件哈希已变化")
    normalized = {
        "path": relative_path.as_posix(),
        "sha256": expected_hash.lower(),
        "line_start": line_start,
        "line_end": line_end,
    }
    if "hash_scope" in ref:
        normalized["hash_scope"] = hash_scope
    return normalized


def _record(project, payload):
    if not isinstance(payload, dict):
        raise CloseoutError("活动记录必须是对象")
    identifier = payload.get("id")
    value = payload.get("date")
    summary = payload.get("summary")
    status = payload.get("status")
    if not isinstance(identifier, str) or not identifier.strip():
        raise CloseoutError("活动记录缺少 id")
    if not isinstance(value, str):
        raise CloseoutError("活动记录缺少 date")
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("必须使用 YYYY-MM-DD")
    except ValueError as error:
        raise CloseoutError("活动记录 date 无效") from error
    if not isinstance(summary, str) or not summary.strip():
        raise CloseoutError("活动记录缺少 summary")
    if status not in ACTIVITY_STATUSES:
        raise CloseoutError("活动记录 status 无效")
    refs = payload.get("evidence_refs")
    if not isinstance(refs, list) or not refs:
        raise CloseoutError("每次收口至少需要一条 evidence_refs")
    normalized = [_evidence(project, ref) for ref in refs]
    unique_paths = [ref["path"] for ref in normalized]
    if len(unique_paths) != len(set(unique_paths)):
        raise CloseoutError("evidence_refs 不能重复引用同一文件")
    return {
        "id": identifier.strip(),
        "date": value,
        "summary": summary.strip(),
        "status": status,
        "evidence_refs": normalized,
    }


def _canonical(record):
    return json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def append_activity(project, item_id, payload, lock_timeout=5.0):
    """追加活动事实；相同 ID 和内容重复提交时不写文件。"""
    project = Path(project).resolve()
    try:
        node_workflow._stable.validate_work_item_id(item_id)
    except ValueError as error:
        raise CloseoutError("工作项 ID 无效") from error
    item = project / node_workflow.ITEMS / item_id
    if not item.is_dir() or item.is_symlink():
        raise CloseoutError("工作项目录不存在或不是普通目录")
    if any(part.is_symlink() for part in item.parents if part != project):
        raise CloseoutError("工作项路径不能包含符号链接")
    _require_clean(item)
    _record(project, payload)  # 已知无效输入在创建锁文件前拒绝。
    with node_workflow._stable.item_write(project, item, timeout=lock_timeout):
        result = _append_locked(project, item_id, item, payload)
    if result['status'] == 'created':
        node_workflow._stable.after_local_write(project)
        snapshot = node_workflow._stable.backup_after_save(project)
        if snapshot is not None:
            result['backup'] = snapshot
    return result


def _append_locked(project, item_id, item, payload):
    _require_clean(item)
    state = _load_state(item)
    try:
        node_workflow.activity_records(state, item_id, {"source": {"path": str(item / ".state.json"),
                                                          "sha256": "0" * 64, "line_start": 1, "line_end": 1}})
    except (ValueError, TypeError, KeyError) as error:
        raise CloseoutError("现有 activity_records 无效：{}".format(error)) from error
    record = _record(project, payload)
    records = state.get("activity_records", [])
    if records is None:
        records = []
    if not isinstance(records, list):
        raise CloseoutError("现有 activity_records 不是列表")
    for existing in records:
        if not isinstance(existing, dict):
            raise CloseoutError("现有 activity_records 包含非法项")
        if existing.get("id") != record["id"]:
            continue
        if _canonical(existing) != _canonical(record):
            raise CloseoutError("相同活动 ID 已存在不同内容，拒绝覆盖")
        return {"status": "unchanged", "record": existing, "state_sha256": _digest(_read_bytes(item / ".state.json"))}
    if state['status'] == 'archived':
        raise CloseoutError('工作项已归档，请用新工作项引用原成果')
    updated = dict(state)
    updated["activity_records"] = records + [record]
    updated["updated_at"] = _now()
    node_workflow._stable.write_json_atomic(item / ".state.json", updated)
    raw = _read_bytes(item / ".state.json")
    return {"status": "created", "record": record, "state_sha256": _digest(raw)}


def evidence_ref(project, relative, line_start=1, line_end=None, hash_scope="file"):
    """根据当前文件内容生成待传给 append_activity 的证据引用。"""
    project = Path(project).resolve()
    relative_path = Path(relative)
    if relative_path.is_absolute() or ".." in relative_path.parts or not relative_path.parts:
        raise CloseoutError("证据路径必须是项目内相对路径")
    path = project / relative_path
    if any(part.is_symlink() for part in (path,) + tuple(path.parents) if part != project):
        raise CloseoutError("证据路径不能包含符号链接")
    node_workflow.within(path, project)
    raw = _read_bytes(path)
    if line_end is None:
        line_end = max(1, len(raw.decode("utf-8").splitlines()))
    ref = {"path": relative_path.as_posix(),
           "sha256": node_workflow.evidence_digest(raw, line_start, line_end, hash_scope),
           "line_start": line_start, "line_end": line_end}
    if hash_scope != "file":
        ref["hash_scope"] = hash_scope
    return _evidence(project, ref)


class LocalActivity:
    """收口事务的活动步骤。与旧 record 共用证据校验，锁由调用方持有。"""

    def __init__(self, project, item_id, operation, day, summary, status, lifecycle, reason):
        import re
        if not isinstance(operation, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,95}', operation):
            raise CloseoutError('操作标识须为 1–96 位字母、数字、点、短横线或下划线，首位为字母或数字')
        if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
            raise CloseoutError('请使用实际活动日期 YYYY-MM-DD')
        if status not in ACTIVITY_STATUSES or (lifecycle is not None and lifecycle not in ACTIVITY_STATUSES):
            raise CloseoutError('请核对活动状态和目标工作项状态')
        self.project = project
        self.item = project / node_workflow.ITEMS / item_id
        self.inputs = {'id': operation, 'date': day, 'status': status,
                       'lifecycle': lifecycle, 'reason': reason}
        self.fields = {'id': 'closeout-' + operation, 'date': day, 'status': status, 'summary': summary.strip()}

    def _existing(self, state):
        records = node_workflow.activity_records(state, self.item.name, {'source': {}})
        for index, record in enumerate(records):
            if record['id'] == self.fields['id']:
                return state['activity_records'][index]
        return None

    def _record_for(self, path, body):
        ref = {'path': path.relative_to(self.project).as_posix(), 'line_start': 1,
               'line_end': len(body.decode().splitlines()), 'sha256': _digest(body)}
        return dict(self.fields, evidence_refs=[ref])

    def prepare(self, path, body, raw, timestamp):
        if raw is None:
            raise CloseoutError('工作项缺少状态文件，请先进行只读迁移检查')
        state = json.loads(raw)
        node_workflow._stable.validate_state(state, self.item.name)
        if self._existing(state):
            raise CloseoutError('操作标识已使用，请核对原活动')
        # 原操作可在归档后核对。新操作须在写恢复记录和 Markdown 之前拒绝。
        if state['status'] == 'archived':
            raise CloseoutError('工作项已归档，请用新工作项引用原成果')
        target = self.inputs['lifecycle']
        if state['status'] == 'completed' and target == 'in_progress' and not (self.inputs['reason'] or '').strip():
            raise CloseoutError('重开工作项须用 --reason 说明补验原因')
        if target is not None:
            node_workflow._stable.transition(state, target, self.inputs['reason'], timestamp)
        state['updated_at'] = timestamp
        state['activity_records'] = (state.get('activity_records') or []) + [self._record_for(path, body)]
        node_workflow._stable.validate_state(state, self.item.name)
        return (json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()

    def validate(self, path, body):
        return _record(self.project, self._record_for(path, body))

    def result(self, path, body, recorded=True):
        record = self.validate(path, body)
        if record != self._existing(_load_state(self.item)):
            raise CloseoutError('活动与当前证据不一致，请检查原记录')
        return {'operation_id': self.inputs['id'], 'recorded': recorded, 'record': record,
                'registration': 'unchanged', 'path': str(path)}

    def replay(self, path, request):
        if self._existing(_load_state(self.item)) is None:
            return None
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
            raise CloseoutError('原操作证据缺失或链接异常，请核对原记录')
        body = path.read_bytes()
        if body.decode().splitlines()[2:3] != [f'- 输入摘要：`{request}`']:
            raise CloseoutError('操作标识与输入内容冲突，请核对原记录')
        return self.result(path, body, recorded=False)


def closeout(project, item_id, operation, day, summary, status, tests=(), lifecycle=None, reason=None,
             *, expected_handoff=None, access=None, source_package=None, writers_stopped=False):
    """一次本地操作。显式 ID 独立于 Git、日期和摘要，重试复用输入。"""
    import sys
    scripts = str(node_workflow.STABLE_SCRIPT.parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import finalize_context
    project = Path(project).resolve()
    activity = LocalActivity(project, item_id, operation, day, summary, status, lifecycle, reason)
    guard = None
    if any(value is not None for value in (expected_handoff, access, source_package)) or writers_stopped:
        from functools import partial
        if __package__:
            from . import handoff
        else:
            import handoff
        guard = partial(handoff.guard, project, item_id, expected_handoff, access, source_package, writers_stopped)
    return finalize_context.finalize(project, item_id, summary, list(tests), recover=True, activity=activity,
                                     handoff_guard=guard)
