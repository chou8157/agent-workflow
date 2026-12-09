"""路线 A：项目本地身份与按需只读扫描的隔离原型。"""

import base64
import copy
import fcntl
import hashlib
import json
import os
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


IDENTITY_NAME = "registry-identity.json"
LOCK_NAME = "registry-identity.lock"
LOCAL_FACTS_NAME = "local-facts.jsonl"
VALID_LIFECYCLES = frozenset(("active", "archived"))
VALID_EDGE_KINDS = frozenset(("contains", "related"))
MAX_LIMIT = 100
MAX_NODES = 1000
MAX_DEPTH = 20


def _canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value):
    return "sha256:" + hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _uuid(value, field="workflow_id"):
    if not isinstance(value, str):
        raise ValueError("{} 必须是 UUID 字符串".format(field))
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        raise ValueError("{} 不是有效 UUID：{!r}".format(field, value))


def _atomic_write_json(path, payload, overwrite=True):
    """在同一目录写临时文件并原子替换；不在读取路径调用。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite and path.exists():
        raise FileExistsError("目标已存在，拒绝覆盖：{}".format(path))
    descriptor, temporary_name = tempfile.mkstemp(
        prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            os.chmod(temporary_name, 0o600)
            json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if not overwrite and path.exists():
            raise FileExistsError("目标已存在，拒绝覆盖：{}".format(path))
        os.replace(str(temporary), str(path))
        try:
            directory_descriptor = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(directory_descriptor)
            finally:
                os.close(directory_descriptor)
        except OSError:
            # 某些文件系统不支持目录 fsync；原子替换本身已经完成。
            pass
    finally:
        if temporary.exists():
            temporary.unlink()


class Route:
    """无中央权威登记簿的扫描路线。

    control_dir 仅为统一接口保留，本路线不会创建或写入它。
    """

    def __init__(self, control_dir):
        self.control_dir = Path(control_dir)
        self.lock_timeout = 2.0
        self._last_records = []
        self._last_conflicts = {}
        self._last_view = None
        self._last_roots = None
        self._last_max_depth = 5

    @staticmethod
    def _workflow_dir(project):
        return Path(project) / ".agent-workflow"

    @staticmethod
    def _identity_path(project):
        return Route._workflow_dir(project) / IDENTITY_NAME

    @staticmethod
    def _item(project, identity):
        return {
            "workflow_id": identity["workflow_id"],
            "path": str(Path(project).resolve()),
            "current_path": str(Path(project).resolve()),
            "display_name": identity.get("display_name") or Path(project).name,
            "workflow_version": identity.get("workflow_version"),
            "lifecycle": identity.get("lifecycle", "active"),
        }

    def _load_identity(self, project):
        path = self._identity_path(project)
        try:
            with path.open("r", encoding="utf-8") as stream:
                identity = json.load(stream)
        except FileNotFoundError:
            raise
        except json.JSONDecodeError as error:
            raise ValueError("身份文件不是有效 JSON：{}：{}".format(path, error))
        except UnicodeDecodeError as error:
            raise ValueError("身份文件不是有效 UTF-8：{}：{}".format(path, error))
        if not isinstance(identity, dict):
            raise ValueError("身份文件根节点必须是对象：{}".format(path))
        if type(identity.get("schema_version")) is not int or identity["schema_version"] != 1:
            raise ValueError("身份文件 schema_version 必须为 1：{}".format(path))
        identity["workflow_id"] = _uuid(identity.get("workflow_id"))
        lifecycle = identity.get("lifecycle", "active")
        if lifecycle not in VALID_LIFECYCLES:
            raise ValueError("身份文件 lifecycle 无效：{}".format(path))
        identity["lifecycle"] = lifecycle
        edges = identity.get("out_edges", [])
        if not isinstance(edges, list):
            raise ValueError("身份文件 out_edges 必须是数组：{}".format(path))
        normalized_edges = []
        seen_edges = set()
        for edge in edges:
            if not isinstance(edge, dict):
                raise ValueError("身份文件出边必须是对象：{}".format(path))
            kind = edge.get("kind")
            if kind not in VALID_EDGE_KINDS:
                raise ValueError("身份文件出边 kind 无效：{}".format(path))
            target_id = _uuid(edge.get("target_id"), "target_id")
            key = (target_id, kind)
            if key in seen_edges:
                raise ValueError("身份文件存在重复出边：{}".format(path))
            seen_edges.add(key)
            normalized_edges.append({"target_id": target_id, "kind": kind})
        identity["out_edges"] = normalized_edges
        if "display_name" in identity and not isinstance(identity["display_name"], str):
            raise ValueError("display_name 必须是字符串：{}".format(path))
        return identity

    @contextmanager
    def _identity_lock(self, project):
        workflow_dir = self._workflow_dir(project)
        workflow_dir.mkdir(parents=True, exist_ok=True)
        lock_path = workflow_dir / LOCK_NAME
        descriptor = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
        stream = os.fdopen(descriptor, "a+b")
        deadline = time.monotonic() + self.lock_timeout
        try:
            while True:
                try:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("项目身份锁被占用：{}".format(lock_path))
                    time.sleep(0.02)
            yield
        finally:
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
            finally:
                stream.close()

    def create_project(self, project, workflow_id=None):
        project = Path(project)
        if project.exists() and not project.is_dir():
            raise OSError("项目路径不是目录：{}".format(project))
        project.mkdir(parents=True, exist_ok=True)
        requested_id = _uuid(workflow_id) if workflow_id is not None else None
        with self._identity_lock(project):
            try:
                identity = self._load_identity(project)
            except FileNotFoundError:
                identity = None
            if identity is not None:
                if requested_id is not None and identity["workflow_id"] != requested_id:
                    raise ValueError("项目已有身份，拒绝改变：{}".format(identity["workflow_id"]))
                result = self._item(project, identity)
                result.update({"status": "existing", "identity": identity})
                return result
            identity = {
                "schema_version": 1,
                "workflow_id": requested_id or str(uuid.uuid4()),
                "display_name": project.name,
                "workflow_version": None,
                "lifecycle": "active",
                "out_edges": [],
            }
            _atomic_write_json(self._identity_path(project), identity)
        result = self._item(project, identity)
        result.update({"status": "created", "identity": identity})
        return result

    def register(self, project):
        result = self.create_project(project)
        if result["status"] == "created":
            result["status"] = "registered"
        return result

    @staticmethod
    def _root_id(roots):
        normalized = sorted({str(Path(root).resolve()) for root in roots})
        digest = hashlib.sha256("\0".join(normalized).encode("utf-8")).hexdigest()[:16]
        return "scan-" + digest

    def _scan(self, roots, max_depth):
        if type(max_depth) is not int or not 0 <= max_depth <= MAX_DEPTH:
            raise ValueError("max_depth 必须是 0 到 {} 的整数".format(MAX_DEPTH))
        if isinstance(roots, (str, bytes, Path)):
            raise ValueError("roots 必须是路径集合，而不是单个路径")
        root_paths = sorted({Path(root).resolve() for root in roots}, key=str)
        records_by_path = {}
        candidates_by_path = {}
        gaps = []

        def gap(code, path, **extra):
            entry = {"code": code, "path": str(path)}
            entry.update(extra)
            gaps.append(entry)

        def visit(directory, depth):
            try:
                entries = sorted(os.scandir(str(directory)), key=lambda entry: entry.name)
            except OSError as error:
                gap("scan_failed", directory, error=str(error))
                return
            workflow_dir = directory / ".agent-workflow"
            try:
                workflow_exists = workflow_dir.exists()
            except OSError as error:
                workflow_exists = False
                gap("workflow_dir_check_failed", workflow_dir, error=str(error))
            if workflow_exists:
                if not workflow_dir.is_dir():
                    gap("invalid_workflow_dir", workflow_dir)
                else:
                    identity_path = workflow_dir / IDENTITY_NAME
                    if not identity_path.exists():
                        candidates_by_path[str(directory)] = {
                            "path": str(directory), "status": "missing_identity"
                        }
                    else:
                        try:
                            identity = self._load_identity(directory)
                            item = self._item(directory, identity)
                            records_by_path[str(directory)] = {
                                "item": item,
                                "identity": identity,
                                "project": directory,
                            }
                        except (ValueError, OSError) as error:
                            gap("invalid_identity", directory, error=str(error))
            if depth >= max_depth:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False) and entry.name not in (".git", ".agent-workflow"):
                            gap("max_depth_reached", Path(entry.path))
                    except OSError as error:
                        gap("scan_failed", Path(entry.path), error=str(error))
                return
            for entry in entries:
                if entry.name in (".git", ".agent-workflow"):
                    continue
                try:
                    if entry.is_dir(follow_symlinks=False):
                        visit(Path(entry.path), depth + 1)
                except OSError as error:
                    gap("scan_failed", Path(entry.path), error=str(error))

        for root in root_paths:
            if not root.exists():
                gap("root_missing", root)
            elif not root.is_dir():
                gap("invalid_root", root)
            else:
                visit(root, 0)
        records = sorted(records_by_path.values(), key=lambda record: record["item"]["path"])
        candidates = sorted(candidates_by_path.values(), key=lambda candidate: candidate["path"])
        return records, candidates, gaps

    def _scan_view(self, roots, max_depth=5):
        roots = list(roots)
        records, candidates, gaps = self._scan(roots, max_depth)
        grouped = {}
        for record in records:
            grouped.setdefault(record["item"]["workflow_id"], []).append(record)
        conflicts = {}
        usable = []
        for workflow_id, group in grouped.items():
            active = [record for record in group if record["item"]["lifecycle"] == "active"]
            if len(group) == 1:
                usable.extend(group)
                continue
            paths = sorted(record["item"]["path"] for record in group)
            if len(active) == 1 and len(group) > 1:
                usable.extend(active)
                gaps.append({
                    "code": "duplicate_archived_identity",
                    "workflow_id": workflow_id,
                    "paths": paths,
                    "active_path": active[0]["item"]["path"],
                })
                continue
            conflicts[workflow_id] = paths
            gaps.append({
                "code": "duplicate_workflow_id",
                "workflow_id": workflow_id,
                "paths": paths,
            })
        for candidate in candidates:
            gaps.append({"code": "missing_identity", "path": candidate["path"]})
        items = sorted((record["item"] for record in usable), key=lambda item: item["workflow_id"])
        edges = []
        for record in usable:
            for edge in record["identity"]["out_edges"]:
                edges.append({
                    "source_id": record["item"]["workflow_id"],
                    "target_id": edge["target_id"],
                    "kind": edge["kind"],
                })
        edges.sort(key=lambda edge: (edge["source_id"], edge["target_id"], edge["kind"]))
        gaps.sort(key=_canonical_json)
        registry_id = self._root_id(roots)
        content = {
            "schema_version": 1,
            "registry_id": registry_id,
            "items": items,
            "edges": edges,
            "candidates": candidates,
            "gaps": gaps,
        }
        view = dict(content)
        view["registry_revision"] = _digest(content)
        view["next_cursor"] = None
        self._last_records = usable
        self._last_conflicts = conflicts
        self._last_view = copy.deepcopy(view)
        self._last_roots = [Path(root).resolve() for root in roots]
        self._last_max_depth = max_depth
        return view, usable, conflicts

    def discover(self, roots, max_depth=5):
        view, _, _ = self._scan_view(roots, max_depth)
        discovered_items = list(view["items"])
        for candidate in view["candidates"]:
            path = Path(candidate["path"])
            discovered_items.append({
                "workflow_id": None,
                "path": candidate["path"],
                "current_path": candidate["path"],
                "display_name": path.name,
                "workflow_version": None,
                "lifecycle": "unregistered",
                "status": "missing_identity",
            })
        discovered_items.sort(key=lambda item: (item["workflow_id"] or "", item["path"]))
        return {
            "schema_version": 1,
            "registry_id": view["registry_id"],
            "registry_revision": view["registry_revision"],
            "items": discovered_items,
            "candidates": view["candidates"],
            "gaps": view["gaps"],
        }

    def repair(self, project):
        project = Path(project)
        identity = self._load_identity(project)
        workflow_id = identity["workflow_id"]
        if self._last_roots is not None:
            self._scan_view(self._last_roots, self._last_max_depth)
        if workflow_id in self._last_conflicts:
            raise ValueError("相同身份存在于多个路径，拒绝任选其一：{}".format(
                ", ".join(self._last_conflicts[workflow_id])
            ))
        result = self._item(project, identity)
        result.update({
            "status": "current",
            "changed": False,
            "scope": "local_identity",
            "gaps": [],
        })
        if self._last_view is None:
            result["gaps"].append({
                "code": "global_conflict_check_not_run",
                "message": "本接口没有 roots；本次未执行全局双路径检查",
            })
        return result

    @staticmethod
    def _resolve(records, conflicts, workflow_id):
        workflow_id = _uuid(workflow_id)
        if workflow_id in conflicts:
            raise ValueError("身份存在双路径冲突：{}".format(workflow_id))
        matches = [record for record in records if record["item"]["workflow_id"] == workflow_id]
        if len(matches) != 1:
            raise ValueError("找不到唯一项目身份：{}".format(workflow_id))
        return matches[0]

    @staticmethod
    def _contains_reachable(records, start_id, wanted_id):
        adjacency = {}
        for record in records:
            source = record["item"]["workflow_id"]
            adjacency[source] = [
                edge["target_id"] for edge in record["identity"]["out_edges"]
                if edge["kind"] == "contains"
            ]
        pending = [start_id]
        visited = set()
        while pending:
            current = pending.pop()
            if current == wanted_id:
                return True
            if current in visited:
                continue
            visited.add(current)
            pending.extend(adjacency.get(current, []))
        return False

    def add_edge(self, source_id, target_id, kind, roots):
        source_id = _uuid(source_id, "source_id")
        target_id = _uuid(target_id, "target_id")
        if kind not in VALID_EDGE_KINDS:
            raise ValueError("kind 必须为 contains 或 related")
        if kind == "contains" and source_id == target_id:
            raise ValueError("contains 禁止自环")
        view, records, conflicts = self._scan_view(roots)
        source = self._resolve(records, conflicts, source_id)
        self._resolve(records, conflicts, target_id)
        if kind == "contains" and self._contains_reachable(records, target_id, source_id):
            raise ValueError("contains 出边会形成环")
        edge_value = {"target_id": target_id, "kind": kind}
        if edge_value in source["identity"]["out_edges"]:
            return {
                "source_id": source_id, "target_id": target_id, "kind": kind,
                "status": "existing", "registry_revision": view["registry_revision"],
            }
        with self._identity_lock(source["project"]):
            identity = self._load_identity(source["project"])
            if identity["workflow_id"] != source_id:
                raise ValueError("写入前源项目身份已变化，拒绝继续")
            if edge_value in identity["out_edges"]:
                status = "existing"
            else:
                identity["out_edges"].append(edge_value)
                identity["out_edges"].sort(key=lambda edge: (edge["target_id"], edge["kind"]))
                _atomic_write_json(self._identity_path(source["project"]), identity)
                status = "created"
        new_view, _, _ = self._scan_view(roots)
        return {
            "source_id": source_id, "target_id": target_id, "kind": kind,
            "status": status, "registry_revision": new_view["registry_revision"],
        }

    def archive(self, workflow_id, roots):
        workflow_id = _uuid(workflow_id)
        _, records, conflicts = self._scan_view(roots)
        target = self._resolve(records, conflicts, workflow_id)
        with self._identity_lock(target["project"]):
            identity = self._load_identity(target["project"])
            if identity["workflow_id"] != workflow_id:
                raise ValueError("写入前项目身份已变化，拒绝继续")
            status = "existing" if identity["lifecycle"] == "archived" else "archived"
            identity["lifecycle"] = "archived"
            _atomic_write_json(self._identity_path(target["project"]), identity)
        view, _, _ = self._scan_view(roots)
        item = next(item for item in view["items"] if item["workflow_id"] == workflow_id)
        item.update({"status": status, "registry_revision": view["registry_revision"]})
        return item

    @staticmethod
    def _encode_cursor(offset, revision):
        raw = _canonical_json({"offset": offset, "registry_revision": revision}).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @staticmethod
    def _decode_cursor(cursor, revision):
        try:
            raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
            value = json.loads(raw.decode("utf-8"))
            offset = value["offset"]
            if type(offset) is not int or offset < 0 or value["registry_revision"] != revision:
                raise ValueError
            return offset
        except (ValueError, KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
            raise ValueError("cursor 无效或视图已经变化")

    def list(self, roots, limit=100, cursor=None):
        if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
            raise ValueError("limit 必须是 1 到 {} 的整数".format(MAX_LIMIT))
        view, _, _ = self._scan_view(roots)
        offset = self._decode_cursor(cursor, view["registry_revision"]) if cursor is not None else 0
        items = view["items"][offset:offset + limit]
        next_offset = offset + len(items)
        next_cursor = None
        if next_offset < len(view["items"]):
            next_cursor = self._encode_cursor(next_offset, view["registry_revision"])
        return {
            "schema_version": 1,
            "registry_id": view["registry_id"],
            "registry_revision": view["registry_revision"],
            "items": items,
            "next_cursor": next_cursor,
            "gaps": view["gaps"],
        }

    def subtree(self, workflow_id, roots, max_depth=3, max_nodes=100):
        workflow_id = _uuid(workflow_id)
        if type(max_depth) is not int or not 0 <= max_depth <= MAX_DEPTH:
            raise ValueError("max_depth 必须是 0 到 {} 的整数".format(MAX_DEPTH))
        if type(max_nodes) is not int or not 1 <= max_nodes <= MAX_NODES:
            raise ValueError("max_nodes 必须是 1 到 {} 的整数".format(MAX_NODES))
        view, records, conflicts = self._scan_view(roots)
        gaps = list(view["gaps"])
        if workflow_id in conflicts:
            return {
                "schema_version": 1,
                "registry_id": view["registry_id"],
                "registry_revision": view["registry_revision"],
                "items": [], "nodes": [], "edges": [], "truncated": False,
                "gaps": gaps,
            }
        by_id = {record["item"]["workflow_id"]: record for record in records}
        if workflow_id not in by_id:
            raise ValueError("找不到项目身份：{}".format(workflow_id))
        adjacency = {}
        for source_id, record in by_id.items():
            adjacency[source_id] = sorted({
                edge["target_id"] for edge in record["identity"]["out_edges"]
                if edge["kind"] == "contains"
            })
        selected = {}
        selected_edges = {}
        visited = set()
        pending = [(workflow_id, 0)]
        truncated = False
        depth_limited = False
        while pending:
            source_id, depth = pending.pop(0)
            if source_id in visited:
                continue
            if len(selected) >= max_nodes:
                truncated = True
                break
            visited.add(source_id)
            record = by_id.get(source_id)
            if record is None:
                gaps.append({"code": "missing_target", "workflow_id": source_id})
                continue
            selected[source_id] = record["item"]
            if depth >= max_depth:
                if adjacency.get(source_id):
                    depth_limited = True
                continue
            for target_id in adjacency.get(source_id, []):
                edge_key = (source_id, target_id, "contains")
                selected_edges[edge_key] = {
                    "source_id": source_id, "target_id": target_id, "kind": "contains"
                }
                if target_id not in by_id:
                    gaps.append({"code": "missing_target", "workflow_id": target_id})
                elif target_id not in visited:
                    pending.append((target_id, depth + 1))
        if pending:
            truncated = True
        if depth_limited:
            gaps.append({"code": "depth_limit", "max_depth": max_depth})
        if truncated:
            gaps.append({"code": "node_limit", "max_nodes": max_nodes})
        unique_gaps = {_canonical_json(gap): gap for gap in gaps}
        nodes = sorted(selected.values(), key=lambda item: item["workflow_id"])
        edges = sorted(selected_edges.values(), key=lambda edge: (
            edge["source_id"], edge["target_id"], edge["kind"]
        ))
        return {
            "schema_version": 1,
            "registry_id": view["registry_id"],
            "registry_revision": view["registry_revision"],
            "items": nodes,
            "nodes": nodes,
            "edges": edges,
            "truncated": truncated or depth_limited,
            "gaps": sorted(unique_gaps.values(), key=_canonical_json),
        }

    def local_write(self, project, text):
        if not isinstance(text, str):
            raise ValueError("text 必须是字符串")
        project = Path(project)
        workflow_dir = self._workflow_dir(project)
        workflow_dir.mkdir(parents=True, exist_ok=True)
        path = workflow_dir / LOCAL_FACTS_NAME
        payload = (json.dumps({"text": text}, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
        descriptor = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            with os.fdopen(descriptor, "ab") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        finally:
            # fdopen 已关闭描述符；这里只为异常路径兜底。
            try:
                os.close(descriptor)
            except OSError:
                pass
        return {"status": "written", "path": str(path), "bytes": len(payload)}

    def backup(self, destination, roots):
        destination = Path(destination)
        if destination.exists() and destination.is_dir():
            destination = destination / "scan-view.json"
        view, _, _ = self._scan_view(roots)
        payload = {
            "schema_version": 1,
            "backup_type": "scan_derived_view",
            "registry_id": view["registry_id"],
            "registry_revision": view["registry_revision"],
            "restorable": False,
            "items": view["items"],
            "edges": view["edges"],
            "candidates": view["candidates"],
            "gaps": view["gaps"],
            "restore_gaps": [
                "仅是扫描时的派生视图，不是权威备份",
                "不包含项目本地事实、身份原件或完整历史",
                "不能据此恢复分布式项目文件或证明路径仍然有效",
            ],
        }
        _atomic_write_json(destination, payload, overwrite=False)
        return {
            "status": "exported",
            "path": str(destination),
            "backup_type": "scan_derived_view",
            "restorable": False,
            "registry_revision": view["registry_revision"],
        }
