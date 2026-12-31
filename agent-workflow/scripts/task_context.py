#!/usr/bin/env python3
"""创建和检查项目工作项上下文。"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import tempfile
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path


WORKFLOW_DIR = ".agent-workflow"
UPGRADE_GUARD = ContextVar('upgrade_guard', default=None)


def check_upgrade_write(path, temporary):
    guard = UPGRADE_GUARD.get()
    if guard is not None:
        guard(path, Path(temporary))


def backup_after_save(project):
    """保存已提交。日常备份独立于自动登记，失败不撤销本地事实。"""
    if UPGRADE_GUARD.get() is not None:
        return None
    try:
        # 未配置的工作空间没有备份授权。保持原入口的只读成本及返回结构。
        home = Path.home() / '.agent-workflow' / 'workspace-backups'
        if not os.path.lexists(home):
            return None
        scripts = str(Path(__file__).resolve().parent)
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        from workspace_store import settings_path
        if not os.path.lexists(settings_path(Path(project).resolve())):
            return None
        from workspace_backup import backup
        result = backup(project, after_save=True)
        scope = result['coverage']
        print('本地已保存。' + scope['summary'] + scope['next'], file=sys.stderr)
        gaps = result.get('report', {}).get('gaps', [])
        if gaps:
            print(f'本次备份有 {len(gaps)} 项缺口，' + '、'.join(gaps[:3]) + '。', file=sys.stderr)
        if scope.get('latest'):
            print('最近核对的快照 ' + scope['latest'], file=sys.stderr)
        if result.get('damaged'):
            print('发现损坏的工作空间快照，请核对，暂停轮换。', file=sys.stderr)
        return result
    except Exception as error:
        from workspace_coverage import skipped
        scope = skipped('failed')
        if getattr(error, 'code', None) == 'retention_unverified':
            scope['next'] = str(error) + '，勿重记活动。'
            print('本地已保存。' + scope['summary'] + scope['next'], file=sys.stderr)
            return dict(status='failed', reason=error.code, coverage=scope)
        if getattr(error, 'code', None) == 'archive_limit':
            print(f'本地已保存，最新变化未备份。{error}。请检查 history 和归档范围，勿重记活动。', file=sys.stderr)
            return dict(status='failed', reason='archive_limit', message=str(error), covered=False, coverage=scope)
        print('本地已保存。' + scope['summary'] + scope['next'], file=sys.stderr)
        return dict(status='failed', reason=type(error).__name__, coverage=scope)


def after_local_write(project):
    if UPGRADE_GUARD.get() is not None or os.environ.get('AGENT_WORKFLOW_AUTO_REGISTER') == '0':
        return 'disabled'
    try:
        script = Path(__file__).resolve().with_name('scaffold_workflow.py')
        spec = importlib.util.spec_from_file_location('_registration_hook', script)
        scaffold = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(scaffold)
        warnings = []
        scaffold.reconcile_global_registry(project, warnings)
        for warning in warnings:
            print(warning, file=sys.stderr)
        return 'attention' if warnings else 'checked'
    except (OSError, ValueError, ImportError) as error:
        print(f'本地写入已完成，登记待补 {error}', file=sys.stderr)
        return 'attention'


PENDING = '.finalize-pending.json'
WORK_ITEMS_REL = Path("30-records") / "work-items"
TEMPLATE_ROOT = Path(__file__).resolve().parents[1] / "assets" / "templates" / "work-item"
VALID_STATUSES = ("planned", "in_progress", "blocked", "completed", "archived")
ALLOWED_TRANSITIONS = {
    "planned": {"in_progress", "blocked", "archived"},
    "in_progress": {"blocked", "completed", "archived"},
    "blocked": {"in_progress", "completed", "archived"},
    "completed": {"in_progress", "archived"},
    "archived": set(),
}
STATE_FILENAME = ".state.json"
WORK_ITEM_ID_RE = re.compile(r"^W-[A-Za-z0-9][A-Za-z0-9-]*$")
FIELD_RE = re.compile(r"^- (ID|标题|类型|状态|父工作项)：\s*(.*)$", re.MULTILINE)


def work_items_dir(project: Path) -> Path:
    return project / WORKFLOW_DIR / WORK_ITEMS_REL


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def state_path(item_path: Path) -> Path:
    return item_path / STATE_FILENAME


def state_lock_path(path: Path) -> Path:
    return path.with_name(path.name + ".lock")


def require_idle_item(item):
    if os.path.lexists(item / PENDING):
        raise ValueError(f"{item.name} 上次收口未完成，请核对原操作后续办")


@contextmanager
def _workflow_write(project, *, exclusive=False, timeout=5.0):
    """统一保护创建、日常写入及单独的旧项迁移。升级事务自身已经独占目录。"""
    workflow = Path(project) / WORKFLOW_DIR
    require_local_directory(workflow)
    if not workflow.is_dir():
        raise ValueError('.agent-workflow/ 不存在，请先初始化项目工作流。')
    directory = os.open(workflow, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        # 短时快照与升级都持有独占锁。给正在保存的工作项一次有界等待。
        deadline = time.monotonic() + max(0, timeout)
        mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        while True:
            try:
                fcntl.flock(directory, mode | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ValueError('项目正在升级、备份、迁移或保存工作项，请稍后重试') from None
                time.sleep(min(0.05, remaining))
        if not os.path.samestat(os.fstat(directory), workflow.lstat()):
            raise ValueError('等待时工作空间已变化，请重新核对')
        root = work_items_dir(workflow.parent)
        for path in (root.parent, root):
            require_local_directory(path)
        transactions = workflow / '.upgrade-transactions'
        if os.path.lexists(transactions):
            require_local_directory(transactions)
            for entry in transactions.iterdir():
                require_local_directory(entry)
                journal = entry / 'journal.json'
                if journal.is_symlink() or not journal.is_file():
                    raise ValueError('请先核对项目升级事务')
                data = json.loads(journal.read_text(encoding='utf-8'))
                if not isinstance(data, dict) or data.get('schema_version') != 1 or data.get('state') not in ('committed', 'recovered'):
                    raise ValueError('存在未完成项目升级，请先恢复')
        yield
    finally:
        os.close(directory)


@contextmanager
def item_write(project, item, *, recover=False, timeout=5.0, completing=False, completion_record=None):
    """先锁工作流目录，再锁目标。完成时独占至提交，避免盘点后新增或重开子项。"""
    with _workflow_write(project, exclusive=completing, timeout=timeout):
        require_local_directory(item)
        path = state_path(item)
        # 目录独占期间所有工作项写入已暂停。在创建本项锁前盘点一次，拒绝不留新锁。
        if completing:
            require_completion_ready(item, completion_record)
        elif not recover and not os.path.lexists(state_lock_path(path)) and not path.is_symlink():
            read_state(item)  # 新检出尚无锁文件，先拒绝损坏的状态，取锁后仍须复核。
        with state_lock(path, timeout=timeout):
            if not recover:
                require_idle_item(item)
            # 普通写入（含独立 record）在锁内核对原件。续办由收口预检核对中断现场。
            yield None if recover else read_state(item)


@contextmanager
def state_lock(path: Path, timeout: float = 5.0, *, shared=False):
    """串行化同一工作项的读取、修改和写入；锁文件保留以避免 inode 竞争。"""
    path = Path(path)
    if path.is_symlink():
        raise ValueError("状态文件不能是符号链接")
    lock_path = state_lock_path(path)
    descriptor = None
    try:
        mode = os.O_RDONLY if shared else os.O_RDWR
        descriptor = os.open(lock_path, os.O_CREAT | mode | os.O_NOFOLLOW, 0o600)
        kind = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        deadline = time.monotonic() + max(0, timeout)
        while True:
            try:
                fcntl.flock(descriptor, kind | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    if shared:
                        raise ValueError(f'父项 {path.parent.name} 共享锁超时，请等待写入结束后重新核对交接快照')
                    raise ValueError("工作项写入锁超时，请稍后重试")
                time.sleep(min(0.05, max(0, deadline - time.monotonic())))
        yield
    except OSError as error:
        raise ValueError(f"工作项写入失败：{error}") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)


def write_json_atomic(path: Path, payload: dict[str, object]) -> None:
    """原子替换并刷盘；修改已有状态的调用方必须持有 state_lock。"""
    temporary = None
    replaced = False
    try:
        descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        check_upgrade_write(path, temporary)
        os.replace(temporary, path)
        replaced = True
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError as error:
        message = "状态已替换但持久化结果待确认，请重读状态或使用相同活动 ID 重试" if replaced else "状态写入失败，原状态未替换"
        raise ValueError(f"{message}：{error}") from error
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def validate_state(state: dict[str, object], expected_id: str | None = None) -> None:
    required = {"id", "title", "type", "status", "parent", "created_at", "updated_at"}
    missing = sorted(required - state.keys())
    if missing:
        raise ValueError(f"状态文件缺少字段：{'、'.join(missing)}")
    if expected_id and state["id"] != expected_id:
        raise ValueError(f"状态文件 ID 与目录不一致：{expected_id}")
    if state["status"] not in VALID_STATUSES:
        raise ValueError(f"状态文件包含不支持的状态：{state['status']}")
    for field in ("id", "title", "type", "updated_at"):
        if not isinstance(state[field], str) or not state[field].strip():
            raise ValueError(f"状态文件字段无效：{field}")
    for field in ("created_at", "updated_at", "completed_at"):
        value = state.get(field)
        if value is not None:
            if not isinstance(value, str):
                raise ValueError(f"状态文件时间字段无效：{field}")
            try:
                datetime.fromisoformat(value)
            except ValueError as error:
                raise ValueError(f"状态文件时间格式无效：{field}") from error
    if state["parent"] is not None and not isinstance(state["parent"], str):
        raise ValueError("状态文件父工作项必须是字符串或 null")
    if state["status"] == "blocked" and not state.get("blocked_reason"):
        raise ValueError("blocked 状态必须填写 blocked_reason")
    if state["status"] == "completed" and state.get("completed_at") is None and not state.get("completed_at_unknown"):
        raise ValueError("completed 状态必须填写 completed_at；历史未知时请人工裁决")
    if state["status"] != "completed" and state.get("completed_at") is not None:
        raise ValueError("非 completed 状态不应填写 completed_at")


class DuplicateStateKey(ValueError):
    """状态原件的同一 JSON 对象内出现重复键。"""


def parse_state(item_path: Path, raw: bytes) -> dict[str, object]:
    """校验已读取的原件，交接时直接使用计算快照的同一份字节。"""
    def unique_object(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise DuplicateStateKey(f'{item_path.name}/{STATE_FILENAME} 含重复键，请核对原件。')
        return obj

    try:
        state = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
    except json.JSONDecodeError as error:
        raise ValueError(f"状态文件不是有效 JSON：{state_path(item_path)}：{error}") from error
    if not isinstance(state, dict):
        raise ValueError(f"状态文件必须是 JSON 对象：{state_path(item_path)}")
    validate_state(state, item_path.name)
    return state


def read_state(item_path: Path) -> dict[str, object] | None:
    path = state_path(item_path)
    return parse_state(item_path, path.read_bytes()) if path.is_file() else None


def copy_template_tree(source: Path, destination: Path, replacements: dict[str, str]) -> None:
    for child in source.rglob("*"):
        relative = child.relative_to(source)
        target = destination / relative
        if child.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        content = child.read_text(encoding="utf-8")
        for old, new in replacements.items():
            content = content.replace(old, new)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def ensure_work_items_root(project: Path) -> Path:
    root = work_items_dir(project)
    if root.exists():
        return root

    workflow = project / WORKFLOW_DIR
    if not workflow.is_dir():
        raise ValueError(".agent-workflow/ 不存在，请先初始化项目工作流。")

    root.mkdir(parents=True)
    readme = TEMPLATE_ROOT.parents[0] / ".agent-workflow" / WORK_ITEMS_REL / "README.md"
    (root / "README.md").write_text(readme.read_text(encoding="utf-8"), encoding="utf-8")
    return root


def validate_work_item_id(item_id: str) -> None:
    if not WORK_ITEM_ID_RE.fullmatch(item_id):
        raise ValueError("工作项 ID 必须以 W- 开头，并且只能包含字母、数字和连字符。")


def create_work_item(project: Path, item_id: str, title: str, item_type: str, parent: str) -> Path:
    validate_work_item_id(item_id)
    if not title.strip():
        raise ValueError("工作项标题不能为空。")

    if not item_type.strip():
        raise ValueError('工作项类型不能为空。')
    if parent:
        validate_work_item_id(parent)
        if parent == item_id:
            raise ValueError('不能将工作项自身设为父项')
        root = work_items_dir(project)
        for directory in (project / WORKFLOW_DIR, root.parent, root, root / parent):
            require_local_directory(directory)
        path = state_path(root / parent)
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f'父工作项不存在或状态文件异常：{parent}')
        with item_write(project, root / parent) as state:
            if state is None:
                raise ValueError(f'父工作项不存在或状态文件异常：{parent}')
            if state['status'] in ('completed', 'archived'):
                raise ValueError(f'父项 {parent} 已结束，请先复核验收范围或另建工作项')
            destination = _create_item(root, item_id, title, item_type, parent)
    else:
        with _workflow_write(project):
            destination = _create_item(ensure_work_items_root(project), item_id, title, item_type, parent)
    after_local_write(project)
    backup_after_save(project)
    return destination


def _create_item(root, item_id, title, item_type, parent):
    destination = root / item_id
    if os.path.lexists(destination):
        raise ValueError(f"工作项已存在：{item_id}")
    # 只在同一文件系统内暂存。失败不留下缺少机器状态的 W-*，并发同名也不能覆盖。
    scripts = str(Path(__file__).resolve().parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from workspace_archive import rename_new
    try:
        with tempfile.TemporaryDirectory(dir=root.resolve(), prefix='.aw-create-') as folder:
            staged = Path(folder) / item_id
            staged.mkdir()
            _write_new_item(staged, item_id, title, item_type, parent)
            rename_new(staged, staged.parent.parent / item_id)
    except FileExistsError:
        raise ValueError(f"工作项已存在：{item_id}") from None
    except OSError as error:
        raise ValueError(f'创建工作项失败，请先核对 {item_id} 是否已保存：{error}') from error
    return destination


def _write_new_item(destination, item_id, title, item_type, parent):
    with state_lock(state_path(destination)):
        copy_template_tree(
            TEMPLATE_ROOT,
            destination,
            {
                "{{WORK_ITEM_ID}}": item_id,
                "{{WORK_ITEM_TITLE}}": title.strip(),
                "{{WORK_ITEM_TYPE}}": item_type,
                "{{WORK_ITEM_PARENT}}": parent or "无",
            },
        )
        timestamp = now_iso()
        write_json_atomic(
            destination / STATE_FILENAME,
            {
                "id": item_id,
                "title": title.strip(),
                "type": item_type,
                "status": "planned",
                "parent": parent or None,
                "created_at": timestamp,
                "updated_at": timestamp,
                "completed_at": None,
                "blocked_reason": None,
            },
        )


def unpaired_progress(item, state):
    """只提示新分步进展缺少直接引用。另选证据是合法用法，不能推断漏记或自动补账。"""
    progress = item / 'progress'
    if progress.is_symlink() or not progress.is_dir() or os.path.lexists(progress / WORKFLOW_DIR):
        return []
    records = state.get('activity_records')
    records = records if isinstance(records, list) else []
    referenced = {ref['path'] for record in records if isinstance(record, dict)
                  and isinstance(record.get('evidence_refs'), list) for ref in record['evidence_refs']
                  if isinstance(ref, dict) and isinstance(ref.get('path'), str)}
    missing = []
    for path in sorted(progress.glob('finalize-*.md')):
        if not re.fullmatch(r'finalize-[0-9a-f]{16}\.md', path.name):
            continue
        relative = (Path(WORKFLOW_DIR) / WORK_ITEMS_REL / item.name / 'progress' / path.name).as_posix()
        if relative in referenced:
            continue
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
                continue
            with path.open('rb') as stream:
                header = stream.read(256)
                if not header.startswith('# 开发收口\n<!-- agent-workflow:finalize-v2 -->\n'.encode()):
                    continue
                stream.seek(max(0, stream.seek(0, os.SEEK_END) - 256))
                if b'`pending`' in header or '- 快照范围：本项活动配对'.encode() in stream.read(256):
                    missing.append(relative)
        except OSError:
            missing.append(relative)
    return missing


def read_work_item(path: Path) -> dict[str, str]:
    metadata = {
        "id": path.name,
        "title": "",
        "type": "",
        "status": "",
        "parent": "",
        "path": str(path),
    }
    require_idle_item(path)
    state = read_state(path)
    require_idle_item(path)
    if state:
        return {
            "id": str(state["id"]),
            "title": str(state["title"]),
            "type": str(state["type"]),
            "status": str(state["status"]),
            "parent": str(state["parent"] or "无"),
            "path": str(path),
        }

    item_file = path / "work-item.md"
    if not item_file.is_file():
        metadata["status"] = "invalid"
        return metadata

    field_names = {"ID": "id", "标题": "title", "类型": "type", "状态": "status", "父工作项": "parent"}
    for name, value in FIELD_RE.findall(item_file.read_text(encoding="utf-8", errors="replace")):
        key = field_names[name]
        if not metadata[key]:
            metadata[key] = value.strip().strip("`")
    return metadata


def list_work_items(project: Path, status: str | None = None) -> list[dict[str, str]]:
    root = work_items_dir(project)
    if not root.is_dir():
        return []

    items = [read_work_item(path) for path in root.iterdir() if path.is_dir() and path.name.startswith("W-")]
    if status:
        items = [item for item in items if item["status"] == status]
    return sorted(items, key=lambda item: item["id"])


def get_work_item(project: Path, item_id: str) -> dict[str, str]:
    validate_work_item_id(item_id)
    path = work_items_dir(project) / item_id
    if not path.is_dir():
        raise ValueError(f"工作项不存在：{item_id}")
    return read_work_item(path)


def transition(state, status, reason, timestamp):
    """仅调整内存中的生命周期，允许收口时与活动一次提交。"""
    previous = state["status"]
    if status != previous and status not in ALLOWED_TRANSITIONS[previous]:
        raise ValueError(f"不允许的状态转换：{previous} -> {status}")
    if previous == 'completed' and status in ('in_progress', 'archived'):
        history = state.setdefault('completion_history', [])
        if not isinstance(history, list):
            raise ValueError('历史完成记录异常，请先核对')
        history.append({'completed_at': state.get('completed_at'),
                        'completed_at_unknown': bool(state.get('completed_at_unknown')),
                        ('archived_at' if status == 'archived' else 'reopened_at'): timestamp,
                        'reason': (reason or '').strip() or None,
                        'activity_ids': [r['id'] for r in state.get('activity_records') or []
                                         if isinstance(r, dict) and r.get('status') == 'completed' and r.get('id')]})
    state["status"] = status
    state["updated_at"] = timestamp
    if status == "completed" and previous != "completed":
        state["completed_at"] = state["updated_at"]
        state["completed_at_unknown"] = False
    elif status != "completed":
        state["completed_at"] = None
        state["completed_at_unknown"] = False
    if status == "blocked":
        if not reason or not reason.strip():
            raise ValueError("设置 blocked 状态时必须提供 --reason")
        state["blocked_reason"] = reason.strip()
    else:
        state["blocked_reason"] = None


def require_completion_ready(item, record_id):
    """状态和活动原子提交。已有记录只走原操作校验，子项后来重开不影响重试。"""
    if state_path(item).is_symlink():
        raise ValueError('状态文件不能是符号链接')
    state = read_state(item)
    if not state or state['status'] not in ('in_progress', 'blocked', 'completed'):
        return  # 状态缺失或转换不合法，由原写入器拒绝。
    if record_id is None:
        if state['status'] == 'completed':
            return
    else:
        records = state.get('activity_records')
        if isinstance(records, list) and any(isinstance(r, dict) and r.get('id') == record_id for r in records):
            return  # 后续仍须校验原输入、回执和证据，不能据此认定重放成功。
    require_children_completed(item)


def _require_child_receipts(child, records):
    """只核对组合收口在本子项生成的完整进展文件，不沿任意引用读取业务材料。"""
    if not isinstance(records, list):
        raise ValueError(f'子项 {child.name} 活动列表异常，请先核对证据')
    for record in records:
        identifier = record.get('id') if isinstance(record, dict) else None
        if not isinstance(identifier, str) or not identifier.startswith('closeout-'):
            continue
        refs = record.get('evidence_refs')
        try:
            if not isinstance(refs, list) or len(refs) != 1 or not isinstance(refs[0], dict):
                raise ValueError
            ref = refs[0]
            path = Path(ref['path'])
            folder = Path(WORKFLOW_DIR) / WORK_ITEMS_REL / child.name / 'progress'
            if (path.parent != folder or not re.fullmatch(r'closeout-[0-9a-f]{16}\.md', path.name)
                    or ref.get('hash_scope', 'file') != 'file'):
                raise ValueError
            progress = child / 'progress'
            require_local_directory(progress)
            receipt = progress / path.name
            info = receipt.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError
            raw = receipt.read_bytes()
            if (hashlib.sha256(raw).hexdigest() != ref.get('sha256') or ref.get('line_start') != 1
                    or ref.get('line_end') != len(raw.decode('utf-8').splitlines())):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError(f'子项 {child.name} 的收口证据缺失、异常或已变化，请先复核再整体验收') from None


def require_children_completed(item):
    """持目录独占锁时调用。只有子项记录父 ID，一次盘点机器状态，迭代核对整棵子树。"""
    children = {}
    for other in item.parent.iterdir():
        if other == item or not other.name.startswith('W-'):
            continue
        try:
            validate_work_item_id(other.name)
            require_local_directory(other)
            info = state_path(other).lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('状态文件必须是独立普通文件')
            state = read_state(other)
            if state is None:
                raise ValueError('缺少机器状态')
            if state['parent'] is not None:
                validate_work_item_id(state['parent'])
                children.setdefault(state['parent'], []).append((other, state['status'], state.get('activity_records', [])))
        except (OSError, ValueError, RecursionError):
            raise ValueError(f'无法核对子项关系，请先检查 {other.name} 的 .state.json') from None

    pending = [item.name]
    while pending:
        name = pending.pop()
        for child, status, records in children.get(name, ()):
            require_idle_item(child)
            if status != 'completed':
                raise ValueError(f'子项 {child.name} 状态为 {status}，请先核对并完成子项，再整体验收 {item.name}')
            _require_child_receipts(child, records)
            pending.append(child.name)


def set_status(project: Path, item_id: str, status: str, reason: str | None = None, *,
               require_reopen_reason=False) -> Path:
    if status not in VALID_STATUSES:
        allowed = "、".join(VALID_STATUSES)
        raise ValueError(f"不支持的状态：{status}。可选值：{allowed}")

    metadata = get_work_item(project, item_id)
    item_path = Path(metadata["path"])
    with item_write(project, item_path, completing=status == 'completed') as state:
        if state is None:
            raise ValueError(f"工作项缺少 {STATE_FILENAME}，请先执行只读迁移检查：{item_id}")
        previous = state['status']
        if require_reopen_reason and previous == 'completed' and status == 'in_progress' and not (reason or '').strip():
            raise ValueError('重开工作项须用 --reason 说明补验原因')
        changed = previous != status or (status == 'blocked' and (reason or '').strip() != state['blocked_reason'])
        if changed:
            transition(state, status, reason, now_iso())
            write_json_atomic(state_path(item_path), state)
    if status == 'in_progress':
        sync_parent(project, item_path)
    if changed:
        after_local_write(project)
    return state_path(item_path)


def sync_parent(project, item):
    """单向启动尚未开始的父项。逐项解锁，可重复核对，不推断完成或重开。"""
    seen = {item.name}
    child = read_state(item)
    while child and child['status'] == 'in_progress' and child['parent']:
        name = child['parent']
        try:
            validate_work_item_id(name)
            if name in seen:
                raise ValueError('父链成环')
            seen.add(name)
            parent = work_items_dir(project) / name
            require_local_directory(parent)
            if not parent.is_dir() or not state_path(parent).is_file():
                raise ValueError('父项缺少状态文件')
            with item_write(project, parent) as child:
                if child is None:
                    raise ValueError('父项缺少状态文件')
                if child['status'] == 'planned':
                    transition(child, 'in_progress', None, now_iso())
                    write_json_atomic(state_path(parent), child)
                elif child['status'] != 'in_progress':
                    raise ValueError('父项已结束或受阻，请复核依赖和验收条件')
        except (ValueError, OSError) as error:
            warning = f'子项已保存，父项 {name} 待核对：{error}'
            print(warning, file=sys.stderr)
            return warning
    return None


def read_work_item_legacy(path: Path) -> dict[str, str]:
    item_file = path / "work-item.md"
    metadata = {"id": "", "status": "", "title": "", "type": "", "parent": "", "blocked_reason": ""}
    if not item_file.is_file():
        return metadata
    field_names = {"ID": "id", "标题": "title", "类型": "type", "状态": "status", "父工作项": "parent", "阻塞原因": "blocked_reason"}
    fields = re.findall(r"^- (ID|标题|类型|状态|父工作项|阻塞原因)：\s*(.*)$", item_file.read_text(encoding="utf-8"), re.MULTILINE)
    for name, value in fields:
        key, value = field_names[name], value.strip().strip("`")
        if metadata[key] and metadata[key] != value:
            raise ValueError(f"旧正文存在重复且冲突的字段：{name}")
        metadata[key] = value
    if metadata["id"] and metadata["id"] != path.name:
        raise ValueError("旧正文 ID 与工作项目录不一致")
    return metadata


def require_local_directory(path: Path) -> None:
    """先检查记录路径边界，再读取工作项和历史材料。"""
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"迁移路径必须是普通目录：{path}")
    if os.path.lexists(path / WORKFLOW_DIR):
        raise ValueError(f"记录路径包含嵌套项目，拒绝跨项目读取：{path}")


def validate_migration_paths(project: Path) -> list[Path]:
    """迁移只访问项目内普通目录和文件，拒绝符号链接及类型冲突。"""
    root = work_items_dir(project)
    for path in (project / WORKFLOW_DIR, root.parent, root):
        require_local_directory(path)
    if not root.is_dir():
        return []
    items = []
    for item_path in sorted(root.glob("W-*")):
        if item_path.is_symlink() or not item_path.is_dir():
            raise ValueError(f"工作项路径必须是普通目录：{item_path}")
        require_local_directory(item_path)
        validate_work_item_id(item_path.name)
        for name in ("work-item.md", STATE_FILENAME, STATE_FILENAME + ".lock"):
            path = item_path / name
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f"迁移路径必须是普通文件：{path}")
        items.append(item_path)
    return items


def legacy_state_payload(item_path: Path) -> dict[str, object]:
    legacy = read_work_item_legacy(item_path)
    if legacy["status"] not in VALID_STATUSES:
        raise ValueError("缺少状态文件且旧状态无效")
    if not legacy["title"] or not legacy["type"]:
        raise ValueError("旧正文缺少标题或类型")
    if legacy["status"] == "blocked" and not legacy["blocked_reason"]:
        raise ValueError("旧 blocked 状态缺少明确阻塞原因")
    timestamp = now_iso()
    return {
        "id": item_path.name, "title": legacy["title"], "type": legacy["type"],
        "status": legacy["status"], "parent": None if legacy["parent"] in ("", "无") else legacy["parent"],
        "created_at": None, "updated_at": timestamp, "completed_at": None,
        "completed_at_unknown": legacy["status"] == "completed",
        "blocked_reason": legacy["blocked_reason"] or None,
        "migrated_from": "work-item.md", "migrated_at": timestamp,
        "legacy_metadata": legacy,
    }


def migration_report(project: Path) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    for item_path in validate_migration_paths(project):
        try:
            item = read_work_item_legacy(item_path)
            if state_path(item_path).exists():
                state = read_state(item_path)
                # 未改动的旧元数据是迁移快照；后续生命周期以 .state.json 为准。
                if state.get("legacy_metadata") == item:
                    continue
                conflicts = [field for field in ("title", "type", "status") if item.get(field) and str(state[field]) != item[field]]
                if item["parent"] and (state["parent"] or "无") != item["parent"]:
                    conflicts.append("parent")
                if conflicts:
                    findings.append({"id": item_path.name, "status": str(state["status"]), "finding": f"状态文件与旧正文冲突：{'、'.join(conflicts)}"})
                continue
            legacy = legacy_state_payload(item_path)
            findings.append({"id": item_path.name, "status": str(legacy["status"]), "finding": "缺少状态文件"})
        except (ValueError, OSError, UnicodeError) as error:
            findings.append({"id": item_path.name, "status": "未知", "finding": f"迁移阻断：{error}"})
    return findings


def migrate_legacy_items(project: Path) -> list[Path]:
    with _workflow_write(project, exclusive=True):
        return _migrate_legacy_items_locked(project)


def _migrate_legacy_items_locked(project: Path) -> list[Path]:
    """调用方已持有项目独占锁，避免升级事务重复加锁。"""
    migrated: list[Path] = []
    findings = migration_report(project)
    blockers = [item for item in findings if item["finding"] != "缺少状态文件"]
    if blockers:
        raise ValueError("迁移预检未通过，未写入工作项：" + "；".join(f"{item['id']}：{item['finding']}" for item in blockers))
    for item_path in validate_migration_paths(project):
        if state_path(item_path).exists():
            continue
        with state_lock(state_path(item_path)):
            require_idle_item(item_path)
            if state_path(item_path).exists():
                continue
            write_json_atomic(state_path(item_path), legacy_state_payload(item_path))
            migrated.append(state_path(item_path))
    return migrated


def format_item(item: dict[str, str]) -> str:
    return "\n".join(
        [
            f"工作项：{item['id']}",
            f"标题：{item['title'] or '待补充'}",
            f"类型：{item['type'] or '待补充'}",
            f"状态：{item['status'] or '待补充'}",
            f"路径：{item['path']}",
        ]
    )


def format_brief(result):
    lines = [f"可排序匹配 {result['total']} 项，第 {result['page']} 页，本页 {len(result['items'])} 项。"]
    for item in result['items']:
        summary = item['summary'] or '摘要缺失'
        if item['summary_truncated']:
            summary += '…（截断）'
        lines.append(f"{item['updated_at'][:10]} {item['status']} {item['title']} {item['id']} "
                     f"父项 {item['parent'] or '无'} | {summary} | {item['path']}")
    lines.extend('清单缺口 ' + gap for gap in result['gaps'])
    lines.extend('未完成收口 ' + path for path in result['pending'])
    if result['next_page']:
        lines.append(f"后续省略，沿用原筛选及条数，加 --page {result['next_page']} --snapshot {result['snapshot']}")
    lines.append(result['notice'])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", default=".", help="项目控制根目录。")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create", help="创建工作项。")
    create_parser.add_argument("item_id", help="工作项 ID，例如 W-20260715-payment。")
    create_parser.add_argument("--title", required=True, help="工作项标题。")
    create_parser.add_argument("--type", default="任务", dest="item_type", help="工作项类型，例如 需求、任务或缺陷。")
    create_parser.add_argument("--parent", default="", help="父工作项 ID，可省略。")

    list_parser = subparsers.add_parser("list", help="列出工作项。")
    list_parser.add_argument("--status", choices=VALID_STATUSES, help="按状态过滤。")
    list_parser.add_argument("--json", action="store_true", help="输出机器可读 JSON。")

    list_parser.add_argument('--brief', action='store_true', help='只读简明浏览，按更新时间倒序列出末条活动摘要。')
    list_parser.add_argument('--parent', help='简明浏览只看指定父项的直接子项。')
    list_parser.add_argument('--limit', type=int, help='简明浏览每页条数，默认 5。')
    list_parser.add_argument('--page', type=int, help='简明浏览页码，从 1 开始。')
    list_parser.add_argument('--snapshot', help='翻页时核对前一页返回的列表快照标识。')

    show_parser = subparsers.add_parser("show", help="查看工作项元数据。")
    show_parser.add_argument("item_id", help="工作项 ID。")
    show_parser.add_argument("--json", action="store_true", help="输出机器可读 JSON。")

    status_parser = subparsers.add_parser("set-status", help="更新工作项生命周期状态。")
    status_parser.add_argument("item_id", help="工作项 ID。")
    status_parser.add_argument("status", choices=VALID_STATUSES, help="目标状态。")
    status_parser.add_argument("--reason", help="重开已完成项或设置 blocked 状态时必填。")

    migrate_parser = subparsers.add_parser("migration-check", help="检查旧工作项是否缺少状态文件。")
    migrate_parser.add_argument("--json", action="store_true", help="输出机器可读 JSON。")

    apply_migrate_parser = subparsers.add_parser("migration-apply", help="为无冲突旧工作项生成状态文件。")
    apply_migrate_parser.add_argument("--json", action="store_true", help="输出机器可读 JSON。")

    args = parser.parse_args(argv)
    project = Path(args.project).resolve()
    if not project.is_dir():
        print(f"项目目录不存在：{project}", file=sys.stderr)
        return 2

    try:
        if args.command == "create":
            path = create_work_item(project, args.item_id, args.title, args.item_type, args.parent)
            print(f"已创建工作项：{path}")
        elif args.command == "list":
            if args.brief:
                from resume_context import brief_list
                result = brief_list(project, status=args.status, parent=args.parent,
                                    page=1 if args.page is None else args.page,
                                    limit=5 if args.limit is None else args.limit, snapshot=args.snapshot)
                print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else format_brief(result))
                return 0
            if any(value is not None for value in (args.parent, args.page, args.limit, args.snapshot)):
                raise ValueError('筛选父项、分页及快照参数仅用于 list --brief。')
            items = list_work_items(project, args.status)
            if args.json:
                print(json.dumps(items, ensure_ascii=False, indent=2))
            elif not items:
                print("当前没有符合条件的工作项。")
            else:
                print("\n\n".join(format_item(item) for item in items))
        elif args.command == "show":
            item = get_work_item(project, args.item_id)
            if args.json:
                print(json.dumps(item, ensure_ascii=False, indent=2))
            else:
                print(format_item(item))
        elif args.command == "set-status":
            path = set_status(project, args.item_id, args.status, args.reason, require_reopen_reason=True)
            print(f"已更新工作项状态：{path}")
        elif args.command == "migration-check":
            findings = migration_report(project)
            if args.json:
                print(json.dumps(findings, ensure_ascii=False, indent=2))
            elif not findings:
                print("未发现缺少状态文件的工作项。")
            else:
                for finding in findings:
                    print(f"{finding['id']}：{finding['finding']}，旧状态={finding['status']}")
        elif args.command == "migration-apply":
            migrated = [str(path) for path in migrate_legacy_items(project)]
            if args.json:
                print(json.dumps(migrated, ensure_ascii=False, indent=2))
            else:
                print(f"已迁移 {len(migrated)} 个无冲突工作项。")
    except (ValueError, OSError) as error:
        print(f"错误：{error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
