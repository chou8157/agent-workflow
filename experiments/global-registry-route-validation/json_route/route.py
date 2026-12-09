"""本地身份加 JSON 中央登记簿的隔离实验实现。

只支持 POSIX 本机文件系统；所有调用方都必须使用同一把锁，外部写入不受保护。
"""

import base64
import copy
import errno
import fcntl
import hashlib
import json
import math
import os
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


class RevisionConflict(ValueError):
    """写入前发现 revision 已变化，可在业务操作可重入时重试。"""


class CommitUncertainError(OSError):
    """替换后持久化确认失败；调用方必须先重读，禁止盲目重试。"""


class Route:
    """统一实验契约的 JSON 路线实现。"""

    MAX_LIMIT = 100
    MAX_SUBTREE_NODES = 1000
    SCAN_PRUNE = {".git", ".hg", ".svn", "node_modules", "__pycache__"}

    def __init__(self, control_dir, lock_timeout=5.0):
        if not math.isfinite(lock_timeout) or lock_timeout < 0:
            raise ValueError("锁等待时限必须是非负有限秒数")
        self.control_dir = Path(control_dir).expanduser().resolve()
        self.registry_path = self.control_dir / "registry.json"
        self.lock_path = self.control_dir / "registry.lock"
        self.lock_timeout = lock_timeout

    @staticmethod
    def _path(value):
        return Path(value).expanduser().resolve()

    @staticmethod
    def _uuid(value, field="workflow_id"):
        if not isinstance(value, str):
            raise ValueError(field + " 必须是 UUID 字符串")
        try:
            parsed = uuid.UUID(value)
        except (ValueError, AttributeError) as exc:
            raise ValueError(field + " 必须是 UUID 字符串") from exc
        if str(parsed) != value.lower():
            raise ValueError(field + " 必须是规范 UUID 字符串")
        return str(parsed)

    @staticmethod
    def _identity_path(project):
        return project / ".agent-workflow" / "registry-identity.json"

    @staticmethod
    def _empty_registry():
        return {
            "schema_version": 1,
            "registry_id": str(uuid.uuid4()),
            "revision": 1,
            "projects": [],
            "edges": [],
        }

    @classmethod
    def _validate_registry(cls, value):
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            raise ValueError("登记簿 schema_version 无效")
        if type(value.get("revision")) is not int or value["revision"] < 1:
            raise ValueError("登记簿 revision 无效")
        cls._uuid(value.get("registry_id"), "registry_id")
        projects, edges = value.get("projects"), value.get("edges")
        if not isinstance(projects, list) or not isinstance(edges, list):
            raise ValueError("登记簿 projects/edges 必须是列表")
        by_id, paths = {}, set()
        for node in projects:
            if not isinstance(node, dict):
                raise ValueError("项目记录必须是对象")
            required = {"workflow_id", "path", "display_name", "version", "lifecycle", "reachable"}
            if set(node) != required:
                raise ValueError("项目记录字段不符合 schema")
            workflow_id = cls._uuid(node["workflow_id"])
            path = node["path"]
            if not isinstance(path, str) or not path or Path(path) != Path(path).resolve() or not Path(path).is_absolute():
                raise ValueError("项目路径必须是规范绝对路径")
            if workflow_id in by_id or path in paths:
                raise ValueError("登记簿存在重复身份或重复路径")
            if not isinstance(node["display_name"], str) or not node["display_name"]:
                raise ValueError("项目展示名无效")
            if node["version"] is not None and type(node["version"]) not in (int, str):
                raise ValueError("项目版本缓存无效")
            if node["lifecycle"] not in ("active", "archived"):
                raise ValueError("项目生命周期无效")
            if node["reachable"] is not None and type(node["reachable"]) is not bool:
                raise ValueError("项目可达观测无效")
            by_id[workflow_id] = node
            paths.add(path)
        seen = set()
        adjacency = {workflow_id: [] for workflow_id in by_id}
        indegree = {workflow_id: 0 for workflow_id in by_id}
        for edge in edges:
            if not isinstance(edge, dict) or set(edge) != {"source", "target", "kind"}:
                raise ValueError("关系记录字段不符合 schema")
            source, target, kind = edge["source"], edge["target"], edge["kind"]
            if source not in by_id or target not in by_id or kind not in ("contains", "related"):
                raise ValueError("关系存在悬空引用或未知类型")
            key = (source, target, kind)
            if key in seen:
                raise ValueError("关系记录重复")
            seen.add(key)
            if kind == "contains":
                if source == target:
                    raise ValueError("包含关系禁止自环")
                adjacency[source].append(target)
                indegree[target] += 1
        queue = sorted(node for node, degree in indegree.items() if degree == 0)
        consumed = 0
        while queue:
            source = queue.pop()
            consumed += 1
            for target in adjacency[source]:
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        if consumed != len(by_id):
            raise ValueError("登记簿包含关系成环")

    @staticmethod
    def _normalized(value):
        result = copy.deepcopy(value)
        result["projects"] = sorted(result["projects"], key=lambda node: node["workflow_id"])
        result["edges"] = sorted(
            result["edges"], key=lambda edge: (edge["source"], edge["target"], edge["kind"])
        )
        return result

    @contextmanager
    def _locked(self, exclusive):
        self.control_dir.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(str(self.lock_path), os.O_RDWR | os.O_CREAT, 0o600)
        acquired = False
        operation = (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB
        deadline = time.monotonic() + self.lock_timeout
        try:
            while True:
                try:
                    fcntl.flock(descriptor, operation)
                    acquired = True
                    break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EINTR):
                        raise
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("等待登记簿跨进程锁超时") from exc
                    time.sleep(min(0.01, remaining))
            yield
        finally:
            try:
                if acquired:
                    fcntl.flock(descriptor, fcntl.LOCK_UN)
            finally:
                os.close(descriptor)

    def _read_unlocked(self):
        if self.registry_path.is_symlink():
            raise ValueError("中央登记簿不能是符号链接")
        try:
            with self.registry_path.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
        except FileNotFoundError:
            raise FileNotFoundError("中央登记簿缺失，拒绝自动重建") from None
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("中央登记簿损坏，拒绝自动重建") from exc
        self._validate_registry(value)
        return self._normalized(value)

    def _snapshot(self, allow_uninitialized=False):
        if allow_uninitialized and not os.path.lexists(str(self.registry_path)) and not os.path.lexists(str(self.lock_path)):
            value = self._empty_registry()
            value["registry_id"] = "00000000-0000-0000-0000-000000000000"
            return value
        with self._locked(exclusive=False):
            return self._read_unlocked()

    @staticmethod
    def _fsync_directory(path):
        descriptor = os.open(str(path), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _atomic_replace(self, value, expected_revision):
        """在同目录临时文件上完整落盘，再做 revision CAS 与原子替换。"""
        self._validate_registry(value)
        if expected_revision is not None:
            current = self._read_unlocked()
            if current["revision"] != expected_revision or current["registry_id"] != value["registry_id"]:
                raise RevisionConflict("登记簿 revision 已变化")
        descriptor, temporary = tempfile.mkstemp(
            prefix="." + self.registry_path.name + ".", suffix=".tmp", dir=str(self.control_dir)
        )
        replaced = False
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, str(self.registry_path))
            replaced = True
            try:
                self._fsync_directory(self.control_dir)
            except OSError as exc:
                raise CommitUncertainError("登记簿已替换但目录持久化失败；必须重读，禁止盲重试") from exc
        finally:
            if not replaced:
                try:
                    os.unlink(temporary)
                except FileNotFoundError:
                    pass

    def _mutate(self, mutator):
        """业务变更最多重读重试三次；不确定提交和系统故障不重试。"""
        control_preexisting = os.path.lexists(str(self.registry_path)) or os.path.lexists(str(self.lock_path))
        with self._locked(exclusive=True):
            if not os.path.lexists(str(self.registry_path)):
                if control_preexisting:
                    raise FileNotFoundError("中央登记簿缺失，拒绝自动重建")
                self._atomic_replace(self._empty_registry(), None)
            for _ in range(3):
                current = self._read_unlocked()
                updated, result = mutator(current)
                if updated is None:
                    result["registry_revision"] = current["revision"]
                    result["registry_id"] = current["registry_id"]
                    return result
                updated["revision"] = current["revision"] + 1
                try:
                    self._atomic_replace(updated, current["revision"])
                    result["registry_revision"] = updated["revision"]
                    result["registry_id"] = updated["registry_id"]
                    return result
                except RevisionConflict:
                    continue
            raise RevisionConflict("登记簿持续竞争，三次重试后仍失败")

    def _read_identity(self, project):
        path = self._identity_path(project)
        if path.is_symlink():
            raise ValueError("项目身份文件不能是符号链接")
        try:
            with path.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
        except FileNotFoundError:
            return None
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("项目身份文件损坏") from exc
        if not isinstance(value, dict) or value.get("schema_version") != 1:
            raise ValueError("项目身份 schema_version 无效")
        self._uuid(value.get("workflow_id"))
        return value

    def _ensure_identity(self, project, workflow_id=None):
        existing = self._read_identity(project)
        if existing is not None:
            if workflow_id is not None and existing["workflow_id"] != workflow_id:
                raise ValueError("项目已有身份，禁止改变")
            return existing, False
        if workflow_id is None:
            workflow_id = str(uuid.uuid4())
        else:
            workflow_id = self._uuid(workflow_id)
        workflow_dir = project / ".agent-workflow"
        workflow_dir.mkdir(parents=True, exist_ok=True)
        value = {"schema_version": 1, "workflow_id": workflow_id}
        destination = self._identity_path(project)
        descriptor, temporary = tempfile.mkstemp(prefix=".registry-identity.", suffix=".tmp", dir=str(workflow_dir))
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temporary, str(destination))
            self._fsync_directory(workflow_dir)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
        return value, True

    @staticmethod
    def _node(identity, project, previous=None):
        return {
            "workflow_id": identity["workflow_id"],
            "path": str(project),
            "display_name": project.name,
            "version": identity.get("workflow_version"),
            "lifecycle": previous["lifecycle"] if previous else "active",
            "reachable": True,
        }

    @staticmethod
    def _project_result(node, identity_created=False):
        result = copy.deepcopy(node)
        result["identity_created"] = identity_created
        return result

    def create_project(self, project, workflow_id=None):
        project = self._path(project)
        project.mkdir(parents=True, exist_ok=True)
        if not project.is_dir():
            raise ValueError("项目路径不是目录")
        requested = self._uuid(workflow_id) if workflow_id is not None else None

        def mutate(current):
            by_id = {node["workflow_id"]: node for node in current["projects"]}
            by_path = {node["path"]: node for node in current["projects"]}
            if requested in by_id and by_id[requested]["path"] != str(project):
                raise ValueError("相同身份不能登记到多个活动路径")
            existing_identity = self._read_identity(project)
            path_owner = by_path.get(str(project))
            if (path_owner and existing_identity and
                    path_owner["workflow_id"] != existing_identity["workflow_id"]):
                raise ValueError("同一路径已经登记其他身份")
            desired = requested or (path_owner["workflow_id"] if path_owner else None)
            identity, created = self._ensure_identity(project, desired)
            workflow_id_value = identity["workflow_id"]
            existing = by_id.get(workflow_id_value)
            if existing and existing["path"] != str(project):
                raise ValueError("相同身份同时出现在多个路径，必须显式解决冲突")
            if path_owner and path_owner["workflow_id"] != workflow_id_value:
                raise ValueError("同一路径已经登记其他身份")
            node = self._node(identity, project, existing)
            if existing == node:
                return None, self._project_result(existing, created)
            updated = copy.deepcopy(current)
            updated["projects"] = [item for item in updated["projects"] if item["workflow_id"] != workflow_id_value]
            updated["projects"].append(node)
            return self._normalized(updated), self._project_result(node, created)

        return self._mutate(mutate)

    def register(self, project):
        project = self._path(project)
        if not project.is_dir():
            raise ValueError("待登记项目目录不存在")
        return self.create_project(project)

    def _scan(self, roots, max_depth):
        if type(max_depth) is not int or not 0 <= max_depth <= 20:
            raise ValueError("扫描深度必须在 0 到 20 之间")
        candidates = []
        seen_paths = set()
        for root_value in roots:
            root = self._path(root_value)
            if not root.is_dir():
                raise ValueError("扫描根目录不存在")
            for current, directories, files in os.walk(str(root), followlinks=False):
                current_path = Path(current)
                relative = current_path.relative_to(root)
                depth = 0 if str(relative) == "." else len(relative.parts)
                directories[:] = sorted(
                    name for name in directories
                    if name not in self.SCAN_PRUNE and name != ".agent-workflow" and depth < max_depth
                )
                if str(current_path) in seen_paths:
                    continue
                workflow_dir = current_path / ".agent-workflow"
                if not workflow_dir.is_dir():
                    continue
                seen_paths.add(str(current_path))
                identity = self._read_identity(current_path)
                candidates.append({
                    "path": str(current_path),
                    "workflow_id": identity["workflow_id"] if identity else None,
                    "has_identity": identity is not None,
                })
        return sorted(candidates, key=lambda item: item["path"])

    @staticmethod
    def _duplicate_gaps(candidates):
        paths_by_id = {}
        for candidate in candidates:
            if candidate["workflow_id"]:
                paths_by_id.setdefault(candidate["workflow_id"], []).append(candidate["path"])
        return [
            {"code": "duplicate_identity", "workflow_id": workflow_id, "paths": sorted(paths)}
            for workflow_id, paths in sorted(paths_by_id.items()) if len(paths) > 1
        ]

    def discover(self, roots, max_depth=5):
        candidates = self._scan(roots, max_depth)
        registry = self._snapshot(allow_uninitialized=True)
        by_id = {node["workflow_id"]: node for node in registry["projects"]}
        duplicates = self._duplicate_gaps(candidates)
        duplicate_ids = {gap["workflow_id"] for gap in duplicates}
        for candidate in candidates:
            workflow_id = candidate["workflow_id"]
            if not workflow_id:
                candidate["status"] = "needs_identity"
            elif workflow_id in duplicate_ids:
                candidate["status"] = "conflict"
            elif workflow_id not in by_id:
                candidate["status"] = "unregistered"
            elif by_id[workflow_id]["path"] == candidate["path"]:
                candidate["status"] = "registered"
            else:
                candidate["status"] = "location_mismatch"
        return {"schema_version": 1, "items": copy.deepcopy(candidates), "candidates": candidates,
                "conflicts": duplicates, "gaps": duplicates}

    def repair(self, project, roots=None):
        project = self._path(project)
        identity = self._read_identity(project)
        if identity is None:
            raise ValueError("迁址修复要求项目已有本地身份")
        if roots is None:
            roots = [project.parent]
        candidates = self._scan(roots, 10)
        matching = [item for item in candidates if item["workflow_id"] == identity["workflow_id"]]
        paths = sorted({item["path"] for item in matching})
        if str(project) not in paths or len(paths) != 1:
            raise ValueError("相同身份同时出现在多个活动路径或目标不在授权根内")

        def mutate(current):
            by_id = {node["workflow_id"]: node for node in current["projects"]}
            existing = by_id.get(identity["workflow_id"])
            if existing is None:
                raise ValueError("待修复身份尚未登记")
            for node in current["projects"]:
                if node["path"] == str(project) and node["workflow_id"] != identity["workflow_id"]:
                    raise ValueError("目标路径已经登记其他身份")
            node = self._node(identity, project, existing)
            if node == existing:
                return None, self._project_result(existing)
            updated = copy.deepcopy(current)
            updated["projects"] = [item if item["workflow_id"] != node["workflow_id"] else node for item in current["projects"]]
            return self._normalized(updated), self._project_result(node)

        return self._mutate(mutate)

    def add_edge(self, source_id, target_id, kind, roots):
        source_id, target_id = self._uuid(source_id, "source_id"), self._uuid(target_id, "target_id")
        if kind not in ("contains", "related"):
            raise ValueError("关系类型必须是 contains 或 related")
        if kind == "contains" and source_id == target_id:
            raise ValueError("包含关系禁止自环")

        def mutate(current):
            ids = {node["workflow_id"] for node in current["projects"]}
            if source_id not in ids or target_id not in ids:
                raise ValueError("关系端点必须已经登记")
            edge = {"source": source_id, "target": target_id, "kind": kind}
            if edge in current["edges"]:
                return None, copy.deepcopy(edge)
            if kind == "contains":
                adjacency = {}
                for item in current["edges"]:
                    if item["kind"] == "contains":
                        adjacency.setdefault(item["source"], []).append(item["target"])
                todo, visited = [target_id], set()
                while todo:
                    node = todo.pop()
                    if node == source_id:
                        raise ValueError("包含关系将形成环")
                    if node not in visited:
                        visited.add(node)
                        todo.extend(adjacency.get(node, []))
            updated = copy.deepcopy(current)
            updated["edges"].append(edge)
            return self._normalized(updated), copy.deepcopy(edge)

        return self._mutate(mutate)

    def archive(self, workflow_id, roots):
        workflow_id = self._uuid(workflow_id)

        def mutate(current):
            existing = next((node for node in current["projects"] if node["workflow_id"] == workflow_id), None)
            if existing is None:
                raise ValueError("待归档身份不存在")
            if existing["lifecycle"] == "archived":
                return None, self._project_result(existing)
            updated = copy.deepcopy(current)
            node = next(node for node in updated["projects"] if node["workflow_id"] == workflow_id)
            node["lifecycle"] = "archived"
            return self._normalized(updated), self._project_result(node)

        return self._mutate(mutate)

    def _location_gaps(self, registry, roots):
        candidates = self._scan(roots, 10)
        gaps = self._duplicate_gaps(candidates)
        by_id = {node["workflow_id"]: node for node in registry["projects"]}
        by_path = {node["path"]: node for node in registry["projects"]}
        candidate_paths = {item["path"] for item in candidates}
        for node in registry["projects"]:
            if any(Path(node["path"]) == self._path(root) or self._path(root) in Path(node["path"]).parents for root in roots):
                if node["path"] not in candidate_paths:
                    gaps.append({"code": "unreachable", "workflow_id": node["workflow_id"], "path": node["path"]})
        for candidate in candidates:
            workflow_id, path = candidate["workflow_id"], candidate["path"]
            if workflow_id and workflow_id in by_id and by_id[workflow_id]["path"] != path:
                gaps.append({"code": "location_mismatch", "workflow_id": workflow_id, "path": path,
                             "registered_path": by_id[workflow_id]["path"]})
            if path in by_path and workflow_id != by_path[path]["workflow_id"]:
                gaps.append({"code": "path_identity_conflict", "path": path,
                             "registered_id": by_path[path]["workflow_id"], "local_id": workflow_id})
        return sorted(gaps, key=lambda gap: (gap["code"], json.dumps(gap, sort_keys=True)))

    @staticmethod
    def _encode_cursor(revision, offset):
        raw = json.dumps({"revision": revision, "offset": offset}, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @staticmethod
    def _decode_cursor(cursor):
        try:
            raw = base64.b64decode(cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True)
            value = json.loads(raw.decode("utf-8"))
            if set(value) != {"revision", "offset"} or type(value["revision"]) is not int or type(value["offset"]) is not int:
                raise ValueError
            if value["revision"] < 1 or value["offset"] < 0:
                raise ValueError
            return value
        except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("分页游标无效") from exc

    def list(self, roots, limit=100, cursor=None):
        if type(limit) is not int or not 1 <= limit <= self.MAX_LIMIT:
            raise ValueError("分页 limit 必须在 1 到 100 之间")
        registry = self._snapshot(allow_uninitialized=True)
        offset = 0
        if cursor is not None:
            state = self._decode_cursor(cursor)
            if state["revision"] != registry["revision"]:
                raise ValueError("分页期间登记簿已变化，请从第一页重新查询")
            offset = state["offset"]
        gaps = self._location_gaps(registry, roots)
        conflict_ids = {gap.get("workflow_id") for gap in gaps
                        if gap["code"] in ("duplicate_identity", "location_mismatch", "path_identity_conflict")}
        items = sorted(copy.deepcopy(registry["projects"]), key=lambda node: node["workflow_id"])
        for item in items:
            item["current_path"] = item["path"]
            item["reachability"] = ("identity_conflict" if item["workflow_id"] in conflict_ids else
                                    "reachable" if item["reachable"] else "unreachable")
        page = items[offset:offset + limit]
        next_offset = offset + len(page)
        next_cursor = self._encode_cursor(registry["revision"], next_offset) if next_offset < len(items) else None
        return {
            "schema_version": 1,
            "registry_id": registry["registry_id"],
            "registry_revision": registry["revision"],
            "items": page,
            "next_cursor": next_cursor,
            "gaps": gaps,
        }

    def subtree(self, workflow_id, roots, max_depth=3, max_nodes=100):
        workflow_id = self._uuid(workflow_id)
        if type(max_depth) is not int or not 0 <= max_depth <= 20:
            raise ValueError("子树深度必须在 0 到 20 之间")
        if type(max_nodes) is not int or not 1 <= max_nodes <= self.MAX_SUBTREE_NODES:
            raise ValueError("子树节点预算必须在 1 到 1000 之间")
        registry = self._snapshot()
        by_id = {node["workflow_id"]: node for node in registry["projects"]}
        if workflow_id not in by_id:
            raise ValueError("子树根节点不存在")
        children = {}
        for edge in registry["edges"]:
            if edge["kind"] == "contains":
                children.setdefault(edge["source"], []).append(edge["target"])
        for targets in children.values():
            targets.sort()
        selected, depths, gaps = [], {workflow_id: 0}, []
        visited, queue = set(), [workflow_id]
        truncated = False
        while queue:
            node_id = queue.pop(0)
            if node_id in visited:
                continue
            if len(selected) >= max_nodes:
                truncated = True
                continue
            visited.add(node_id)
            selected.append(node_id)
            depth = depths[node_id]
            if depth >= max_depth:
                if children.get(node_id):
                    truncated = True
                continue
            for child in children.get(node_id, []):
                if child not in depths or depth + 1 < depths[child]:
                    depths[child] = depth + 1
                queue.append(child)
        if truncated:
            gaps.append({"code": "budget_truncated", "max_depth": max_depth, "max_nodes": max_nodes})
        selected_set = set(selected)
        selected_nodes = []
        for node in sorted(selected):
            item = copy.deepcopy(by_id[node])
            item["current_path"] = item["path"]
            item["reachability"] = "reachable" if item["reachable"] else "unreachable"
            selected_nodes.append(item)
        return {
            "schema_version": 1,
            "registry_id": registry["registry_id"],
            "registry_revision": registry["revision"],
            "items": copy.deepcopy(selected_nodes),
            "nodes": selected_nodes,
            "edges": [copy.deepcopy(edge) for edge in registry["edges"]
                      if edge["kind"] == "contains" and edge["source"] in selected_set and edge["target"] in selected_set],
            "truncated": truncated,
            "gaps": gaps + self._location_gaps(registry, roots),
        }

    def local_write(self, project, text):
        if not isinstance(text, str):
            raise ValueError("本地事实 text 必须是字符串")
        project = self._path(project)
        workflow_dir = project / ".agent-workflow"
        workflow_dir.mkdir(parents=True, exist_ok=True)
        path = workflow_dir / "local-facts.jsonl"
        payload = json.dumps({"text": text}, ensure_ascii=False, allow_nan=False) + "\n"
        descriptor = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(descriptor, "a", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        return {"path": str(path), "written": 1}

    @staticmethod
    def _backup_bytes(registry):
        return json.dumps(registry, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")

    @staticmethod
    def _write_backup_file(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temporary, str(path))
            Route._fsync_directory(path.parent)
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass

    def backup(self, destination, roots):
        destination = self._path(destination)
        if os.path.lexists(str(destination)):
            raise FileExistsError("备份目标已存在，拒绝覆盖")
        with self._locked(exclusive=False):
            registry = self._read_unlocked()
            digest = hashlib.sha256(self._backup_bytes(registry)).hexdigest()
            artifact = {
                "schema_version": 1,
                "kind": "agent-workflow-json-registry-backup",
                "registry_id": registry["registry_id"],
                "registry_revision": registry["revision"],
                "sha256": digest,
                "registry": registry,
            }
            self._write_backup_file(destination, artifact)
        return {"path": str(destination), "registry_id": registry["registry_id"],
                "registry_revision": registry["revision"], "sha256": digest}

    def restore(self, source, roots=None, replace=False):
        # 默认拒绝覆盖；replace=True 才可显式替换现有或损坏权威。
        source = self._path(source)
        try:
            artifact = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("备份不可读") from exc
        if (not isinstance(artifact, dict) or artifact.get("schema_version") != 1 or
                artifact.get("kind") != "agent-workflow-json-registry-backup"):
            raise ValueError("备份 schema 无效")
        registry = artifact.get("registry")
        self._validate_registry(registry)
        if hashlib.sha256(self._backup_bytes(registry)).hexdigest() != artifact.get("sha256"):
            raise ValueError("备份摘要校验失败")
        if (artifact.get("registry_id") != registry["registry_id"] or
                artifact.get("registry_revision") != registry["revision"]):
            raise ValueError("备份清单与登记簿不一致")
        with self._locked(exclusive=True):
            if os.path.lexists(str(self.registry_path)) and not replace:
                raise FileExistsError("恢复目标已存在；必须显式 replace=True")
            self._atomic_replace(self._normalized(registry), None)
        return {"registry_id": registry["registry_id"], "registry_revision": registry["revision"],
                "projects": len(registry["projects"]), "edges": len(registry["edges"])}
