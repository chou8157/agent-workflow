#!/usr/bin/env python3
"""项目升级的固定写集、事务日志和安全恢复。"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import uuid
from typing import Any

import document_baseline
import task_context
import upgrade_workflow


CONTROL_DIR = ".agent-workflow/.upgrade-transactions"
LOCK_FILE = ".agent-workflow/.upgrade-transaction.lock"
FINAL_STATES = {"committed", "recovered"}


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _safe(project: Path, relative: str | Path) -> Path:
    root = project.resolve()
    relative = Path(relative)
    if relative.is_absolute() or '..' in relative.parts or not relative.parts:
        raise ValueError(f"事务路径越出项目目录：{relative}")
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f'事务路径不能是符号链接：{path}')
    return path


def _snapshot(path: Path, *, protection=False) -> dict[str, Any]:
    if path.is_symlink():
        return {"kind": "symlink", "target": os.readlink(path)}
    if not path.exists():
        return {"kind": "missing"}
    if path.is_file():
        raw = path.read_bytes()
        if protection:
            from workspace_assets import check_protection_deadline
            check_protection_deadline(raw, path.name)
        return {"kind": "file", "sha256": _digest(raw), "size": len(raw)}
    if path.is_dir():
        raise ValueError(f"事务写集不支持目录目标：{path}")
    raise ValueError(f"事务目标类型不受支持：{path}")


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".transaction-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write((json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try: os.fsync(directory)
        finally: os.close(directory)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"事务记录无法读取：{path}") from error
    if not isinstance(data, dict) or data.get("schema_version") != 1 or data.get("state") not in {"prepared", "running", "failed", "committed", "recovered"}:
        raise ValueError(f"事务记录无效：{path}")
    return data


@contextmanager
def project_lock(project: Path):
    path = _safe(project, LOCK_FILE)
    if not path.parent.is_dir():
        raise ValueError('项目工作流不存在')
    # 目录锁覆盖首次创建锁文件之前的窗口，登记写入持同目录的共享锁。
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)
    finally:
        os.close(directory)


def _transactions(project: Path) -> list[tuple[Path, dict[str, Any]]]:
    root = _safe(project, CONTROL_DIR)
    if not root.exists(): return []
    if not root.is_dir() or root.is_symlink(): raise ValueError(f"事务目录无效：{root}")
    result = []
    for path in sorted(root.iterdir()):
        journal = path / "journal.json"
        if not path.is_dir() or path.is_symlink(): raise ValueError(f"事务目录包含非法条目：{path}")
        if journal.is_symlink() or not journal.is_file():
            raise ValueError('事务日志缺失或类型不安全，请人工核对')
        result.append((path, _read_json(journal)))
    return result


def pending(project: Path) -> list[dict[str, Any]]:
    return [{'transaction': path.name, 'state': data['state']} for path, data in _transactions(project)
            if data['state'] not in FINAL_STATES]


def _write_set(base_plan: dict[str, Any], document_plan: dict[str, Any]) -> list[str]:
    paths: set[str] = set()
    if document_plan.get('mode') in ('export', 'adopt'):
        return sorted(item['path'] for item in document_plan['actions'])
    for action in base_plan.get("safe_actions", []): paths.add(str(Path(action["target"])))
    for action in base_plan.get("migration_actions", []): paths.add(str(Path(action["target"])))
    for action in base_plan.get("review_actions", []): paths.add(str(Path(action["suggestion"])))
    for action in document_plan.get("actions", []):
        if action.get("action") in ("initialize_baseline", "write_document"):
            paths.add(str(Path(action["target"] if action.get("action") == "initialize_baseline" else action["path"])))
    if any(action.get('action') in ('write_document', 'record_template') for action in document_plan.get('actions', [])):
        paths.add(str(Path(document_plan["baseline"])))
    return sorted(paths)


def _relative(project: Path, absolute: str) -> str:
    return Path(absolute).relative_to(project.resolve()).as_posix()


def scope_snapshot(project, plan):
    inputs = {'.frontier-node.json', '.agent-workflow/WORKFLOW_VERSION', '.agent-workflow/.capabilities.json',
              document_baseline.BASELINE_FILE, *(entry[0] for entry in document_baseline.DOCUMENTS)}
    inputs.update(_relative(project, entry['target']) for entry in plan['review_actions'])
    for entry in plan['migration_actions']:
        inputs.add(_relative(project, str(Path(entry['target']).with_name('work-item.md'))))
    return {relative: _snapshot(_safe(project, relative)) for relative in sorted(inputs)}


def build_plan(project: Path, base_plan: dict[str, Any], document_plan: dict[str, Any]) -> dict[str, Any]:
    project = project.resolve()
    writes = _write_set(base_plan, document_plan)
    entries = []
    for absolute in writes:
        relative = _relative(project, absolute)
        entries.append({"path": relative, "before": _snapshot(_safe(project, relative), protection=True)})
    unfinished = pending(project)
    return {"status": "blocked" if unfinished else "ready", "control": str(_safe(project, CONTROL_DIR)),
            "lock": str(_safe(project, LOCK_FILE)), "write_set": entries, "pending": unfinished}


def planned_files(transaction):
    # 已有建议仍参与指纹校验，独占创建会跳过它，不应单独开启事务。
    return [entry['path'] for entry in transaction['write_set']
            if entry['before']['kind'] == 'missing' or not entry['path'].endswith('-suggestion')]


def _restore(project, journal, relative, dry_run=False):
    path = _safe(project, relative)
    before = journal['before'][relative]
    if before['kind'] == 'file':
        raw = bytes.fromhex(journal.get('before_bytes', {}).get(relative, ''))
        if _digest(raw) != before['sha256'] or len(raw) != before['size']:
            raise ValueError('事务备份校验失败，拒绝恢复')
    current = _snapshot(path)
    if current == before:
        return
    if current != journal.get('intended', {}).get(relative):
        raise ValueError(f'无法确认事务写入归属，保留现场：{path}')
    if dry_run:
        return
    if before["kind"] == "missing":
        if path.exists() or path.is_symlink(): path.unlink()
        return
    if before["kind"] != "file": raise ValueError(f"无法恢复事务目标：{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".restore-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        if _snapshot(_safe(project, relative)) != current:
            raise ValueError('恢复期间目标变化，保留现场')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)


def _recover_locked(project: Path) -> dict[str, Any]:
    records = [(path, data) for path, data in _transactions(project) if data["state"] not in FINAL_STATES]
    if len(records) > 1: raise ValueError("存在多个未完成项目事务，拒绝猜测恢复顺序")
    if not records: return {"status": "unchanged", "transactions": []}
    path, journal = records[0]
    if not isinstance(journal.get('before'), dict):
        raise ValueError('事务写集损坏，请人工核对')
    for dry_run in (True, False):
        for relative in journal['before']:
            _restore(project, journal, relative, dry_run)
    journal["state"] = "recovered"; journal["recovered_at"] = datetime.now(timezone.utc).isoformat()
    _write_json(path / "journal.json", journal)
    return {"status": "recovered", "transactions": [{"transaction": path.name, "status": "recovered"}]}


def recover(project: Path) -> dict[str, Any]:
    project = project.resolve()
    with project_lock(project):
        return _recover_locked(project)


def apply(project: Path, base_plan: dict[str, Any], document_plan: dict[str, Any], expected_plan_fingerprint: str | None = None) -> dict[str, Any]:
    project = project.resolve()
    with project_lock(project):
        if pending(project): raise ValueError("存在未完成项目事务，请先执行 recover")
        for item in task_context.work_items_dir(project).glob('W-*'):
            task_context.require_idle_item(item)
        current = upgrade_workflow.build_upgrade_plan(project)
        if 'scope_snapshot' in base_plan and scope_snapshot(project, current) != base_plan['scope_snapshot']:
            raise ValueError('项目身份或升级输入已变更，请重新预检')
        if expected_plan_fingerprint and current['plan_fingerprint'] != expected_plan_fingerprint:
            raise ValueError('项目锁内复核失败，旧计划指纹失效')
        review = document_plan.get('mode') in ('export', 'adopt')
        fresh = (document_baseline.review_documents(project, document_plan.get('adopt')) if review
                 else document_baseline.build_plan(project, safe_actions=current['safe_actions']))
        if (not review and not current['can_apply']) or fresh != document_plan:
            raise ValueError('结构或文档已变化，拒绝执行旧计划')
        plan = build_plan(project, base_plan, document_plan)
        if base_plan.get('transaction', plan)['write_set'] != plan['write_set']:
            raise ValueError('写集已变化，拒绝执行旧计划')
        if plan["status"] == "blocked": raise ValueError("存在未完成项目事务，请先执行 recover")

        def verify_sources():
            if 'template_snapshot' in base_plan and document_baseline.template_snapshot() != base_plan['template_snapshot']:
                raise ValueError('入口模板发生变化，请重新预检')
            if 'scope_snapshot' in base_plan:
                for relative, original in base_plan['scope_snapshot'].items():
                    if relative not in journal['intended'] and _snapshot(_safe(project, relative)) != original:
                        raise ValueError(f'项目升级输入发生变化，请重新预检：{relative}')

        transaction = uuid.uuid4().hex
        root = _safe(project, CONTROL_DIR) / transaction
        before = {entry["path"]: entry["before"] for entry in plan["write_set"]}
        before_bytes: dict[str, str] = {}
        for relative, snapshot in before.items():
            if snapshot['kind'] == 'file':
                raw = _safe(project, relative).read_bytes()
                if _digest(raw) != snapshot['sha256']:
                    raise ValueError('准备备份时文件已变化')
                from workspace_assets import check_protection_deadline
                check_protection_deadline(raw, relative)
                before_bytes[relative] = raw.hex()
        journal = {"schema_version": 1, "transaction": transaction, "state": "prepared", "created_at": datetime.now(timezone.utc).isoformat(), "before": before, "before_bytes": before_bytes, "observed_after": {}}
        journal['intended'] = {}
        verify_sources()
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
        _write_json(root / "journal.json", journal)

        def verify_write(path, temporary):
            relative = _relative(project, path)
            if relative not in before or _snapshot(_safe(project, relative)) != before[relative]:
                raise ValueError(f'写入目标已变化，拒绝覆盖：{relative}')
            if review or relative == document_baseline.BASELINE_FILE:
                verify_sources()
            if relative.endswith('-suggestion') and before[relative]['kind'] == 'file':
                return  # 独占创建不会替换原件，也不能把临时内容记作已写入。
            journal['intended'][relative] = _snapshot(temporary)
            _write_json(root / 'journal.json', journal)
            if _snapshot(_safe(project, relative)) != before[relative]:
                raise ValueError(f'落盘前目标已变化：{relative}')

        token = task_context.UPGRADE_GUARD.set(verify_write)
        try:
            journal["state"] = "running"; _write_json(root / "journal.json", journal)
            result = ({'status': 'reviewed'} if review else
                      upgrade_workflow.apply_safe_upgrade(project, base_plan.get("plan_fingerprint")))
            document_written = document_baseline.apply_plan(project, document_plan)
            verify_sources()
            journal["observed_after"] = {relative: _snapshot(_safe(project, relative)) for relative in before}
            if any(journal['observed_after'][relative] != journal['intended'].get(relative, original)
                   for relative, original in before.items()):
                raise ValueError('提交时写集出现外部变更，停止升级')
            journal["state"] = "committed"; journal["committed_at"] = datetime.now(timezone.utc).isoformat(); _write_json(root / "journal.json", journal)
            result["transaction"] = transaction; result["document_written"] = document_written; result["transaction_status"] = "committed"
            return result
        except Exception as error:
            journal["observed_after"] = {relative: _snapshot(_safe(project, relative)) for relative in before}
            journal["state"] = "failed"; journal["error"] = str(error); _write_json(root / "journal.json", journal)
            try:
                _recover_locked(project)
            except Exception as recovery_error:
                raise ValueError(f"项目升级失败且恢复未完成，事务 {transaction}：{recovery_error}") from error
            raise
        finally:
            task_context.UPGRADE_GUARD.reset(token)
