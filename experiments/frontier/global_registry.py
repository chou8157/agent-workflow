"""全局工作流登记簿 P1。

中央 SQLite 是唯一在线权威；项目本地的 ``.frontier-node.json`` 仍是身份锚点。
扫描、查询、诊断和导出不修改权威事实，JSON 只作为显式导出或停写恢复介质。
"""

from __future__ import annotations

import contextlib
import datetime as _datetime
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
from collections import deque
from pathlib import Path


SCHEMA_VERSION = 1
RESULT_SCHEMA = "aw-global-registry-result/1"
MAX_LIST = 100
MAX_SUBTREE_NODES = 100
MAX_SUBTREE_DEPTH = 3
IDENTITY = ".frontier-node.json"


class RegistryError(ValueError):
    """登记簿输入、结构或权限错误。"""


class RevisionConflict(RegistryError):
    """中央 revision 已变化。"""


def _now():
    return _datetime.datetime.now(_datetime.timezone.utc).isoformat()


def _uuid():
    return str(uuid.uuid4())


def _path(value):
    candidate = Path(value).expanduser()
    if candidate.is_symlink():
        raise RegistryError("拒绝符号链接路径：{}".format(candidate))
    return candidate.resolve()


def default_registry_home():
    value = os.environ.get("AGENT_WORKFLOW_REGISTRY_HOME")
    return _path(value) if value else Path.home() / ".agent-workflow" / "global-registry"


def _json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _atomic_json(path, value, mode=0o600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / ("." + path.name + ".{}.tmp".format(uuid.uuid4()))
    descriptor = os.open(str(temporary), os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    try:
        os.write(descriptor, _json_bytes(value))
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    os.replace(str(temporary), str(path))
    try:
        os.chmod(str(path), mode)
    except OSError:
        pass


def _read_json(path):
    try:
        with Path(path).open("r", encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, UnicodeError, ValueError) as error:
        raise RegistryError("文件无法读取：{}".format(path)) from error


class GlobalRegistry:
    """用户级全局登记簿。实例不会隐式创建中央库。"""

    BUSY_TIMEOUT_MS = 5000

    def __init__(self, home=None):
        self.home = _path(home or default_registry_home())
        self.config_path = self.home / "config.json"
        self.database_path = self.home / "registry.sqlite3"
        self.backups_dir = self.home / "backups"
        self.exports_dir = self.home / "exports"
        self.quarantine_dir = self.home / "quarantine"
        self.lock_path = self.home / ".registry-init.lock"

    # ---------- central lifecycle ----------
    def _config(self):
        if not self.config_path.is_file():
            if self.database_path.exists():
                raise RegistryError("中央登记簿缺少 config.json，拒绝继续写入")
            raise FileNotFoundError("全局登记簿尚未初始化：{}".format(self.home))
        value = _read_json(self.config_path)
        if (not isinstance(value, dict) or value.get("schema_version") != SCHEMA_VERSION or
                not isinstance(value.get("registry_id"), str) or not value.get("registry_id") or
                value.get("database") != "registry.sqlite3"):
            raise RegistryError("全局登记簿配置无效")
        if not self.database_path.is_file():
            raise RegistryError("配置存在但中央数据库缺失，拒绝静默创建空库")
        return value

    @staticmethod
    def _create_schema(connection, registry_id):
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute(
            "CREATE TABLE meta (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
            "revision INTEGER NOT NULL CHECK(revision>=1), schema_version INTEGER NOT NULL CHECK(schema_version=1), "
            "registry_id TEXT NOT NULL UNIQUE)"
        )
        # id/locator 保留既有 SQLiteRegistry 的 v1 读取契约。
        connection.execute(
            "CREATE TABLE nodes (id TEXT PRIMARY KEY NOT NULL CHECK(length(id)>0), "
            "locator TEXT NOT NULL CHECK(length(locator)>0), display_name TEXT NOT NULL, "
            "workflow_version TEXT, lifecycle TEXT NOT NULL CHECK(lifecycle IN ('active','tombstone')), "
            "reachable INTEGER NOT NULL CHECK(reachable IN (0,1)), created_at TEXT NOT NULL, "
            "updated_at TEXT NOT NULL, updated_in_revision INTEGER NOT NULL, "
            "tombstone_at TEXT, tombstone_reason TEXT) WITHOUT ROWID"
        )
        connection.execute(
            "CREATE UNIQUE INDEX nodes_active_path ON nodes(locator) WHERE lifecycle='active'"
        )
        connection.execute(
            "CREATE TABLE path_history (workflow_id TEXT NOT NULL REFERENCES nodes(id), path TEXT NOT NULL, "
            "first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, PRIMARY KEY(workflow_id,path)) WITHOUT ROWID"
        )
        connection.execute(
            "CREATE TABLE edges (source TEXT NOT NULL REFERENCES nodes(id), target TEXT NOT NULL REFERENCES nodes(id), "
            "kind TEXT NOT NULL CHECK(kind IN ('contains','related')), PRIMARY KEY(source,target,kind)) WITHOUT ROWID"
        )
        connection.execute("CREATE INDEX edges_target ON edges(target)")
        connection.execute("INSERT INTO meta VALUES (1,1,1,?)", (registry_id,))
        # 旧 SQLiteRegistry.remove_nodes() 不得绕过注销语义。
        connection.execute(
            "CREATE TRIGGER reject_global_node_delete BEFORE DELETE ON nodes "
            "BEGIN SELECT RAISE(ABORT,'全局登记簿禁止硬删除节点，请使用 unregister'); END"
        )

    def init(self):
        self.home.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(str(self.home), 0o700)
        except OSError:
            pass
        self.backups_dir.mkdir(mode=0o700, exist_ok=True)
        self.exports_dir.mkdir(mode=0o700, exist_ok=True)
        self.quarantine_dir.mkdir(mode=0o700, exist_ok=True)
        with self.lock_path.open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                if self.config_path.exists() or self.database_path.exists():
                    self._config()
                    raise RegistryError("全局登记簿已存在，拒绝覆盖")
                registry_id = _uuid()
                descriptor = os.open(str(self.database_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
                connection = sqlite3.connect(str(self.database_path), isolation_level=None)
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    self._create_schema(connection, registry_id)
                    connection.commit()
                except Exception:
                    connection.rollback()
                    raise
                finally:
                    connection.close()
                _atomic_json(self.config_path, {
                    "schema_version": SCHEMA_VERSION, "registry_id": registry_id,
                    "database": "registry.sqlite3", "initialized_at": _now(),
                })
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        return self.doctor()

    def _connect(self, readonly=False):
        config = self._config()
        mode = "ro" if readonly else "rw"
        try:
            connection = sqlite3.connect(
                self.database_path.as_uri() + "?mode=" + mode,
                uri=True, isolation_level=None, timeout=self.BUSY_TIMEOUT_MS / 1000,
            )
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout={}".format(self.BUSY_TIMEOUT_MS))
            if not readonly:
                connection.execute("PRAGMA synchronous=FULL")
            journal = connection.execute("PRAGMA journal_mode").fetchone()[0]
            if str(journal).lower() != "wal":
                raise RegistryError("中央登记簿未使用 WAL 持久化模式")
            rows = connection.execute("SELECT singleton,revision,schema_version,registry_id FROM meta").fetchall()
            if len(rows) != 1 or rows[0][0] != 1 or rows[0][2] != SCHEMA_VERSION or rows[0][3] != config["registry_id"]:
                raise RegistryError("中央登记簿身份或 schema 不匹配")
            return connection
        except sqlite3.Error as error:
            raise RegistryError("SQLite 中央登记簿不可用：{}".format(error)) from error

    @contextlib.contextmanager
    def _transaction(self, readonly=False):
        connection = self._connect(readonly=readonly)
        try:
            connection.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception as error:
            try:
                connection.rollback()
            except sqlite3.Error:
                pass
            if isinstance(error, sqlite3.Error):
                raise RegistryError("SQLite 事务失败：{}".format(error)) from error
            raise
        finally:
            connection.close()

    @staticmethod
    def _meta(connection):
        row = connection.execute("SELECT schema_version,registry_id,revision FROM meta WHERE singleton=1").fetchone()
        if row is None:
            raise RegistryError("中央登记簿元数据缺失")
        return {"schema_version": row[0], "registry_id": row[1], "revision": row[2]}

    @staticmethod
    def _bump(connection):
        connection.execute("UPDATE meta SET revision=revision+1 WHERE singleton=1")
        return connection.execute("SELECT revision FROM meta WHERE singleton=1").fetchone()[0]

    @staticmethod
    def _row(row):
        return {
            "workflow_id": row[0], "path": row[1], "current_path": row[1],
            "display_name": row[2], "workflow_version": row[3], "lifecycle": row[4],
            "reachable": bool(row[5]), "created_at": row[6], "updated_at": row[7],
            "updated_in_revision": row[8], "tombstone_at": row[9], "tombstone_reason": row[10],
        }

    _NODE_COLUMNS = "id,locator,display_name,workflow_version,lifecycle,reachable,created_at,updated_at,updated_in_revision,tombstone_at,tombstone_reason"

    # ---------- local identity ----------
    @staticmethod
    def _identity_path(project):
        return _path(project) / IDENTITY

    @classmethod
    def _read_identity(cls, project):
        path = cls._identity_path(project)
        value = _read_json(path)
        if (not isinstance(value, dict) or value.get("schema_version") != 1 or
                not isinstance(value.get("node_id"), str) or not value["node_id"].strip()):
            raise RegistryError("项目身份锚点无效：{}".format(path))
        return value

    @classmethod
    def _ensure_identity(cls, project, display_name=None):
        project = _path(project)
        if not project.is_dir() or not (project / ".agent-workflow").is_dir():
            raise RegistryError("项目必须已存在 .agent-workflow 工作流目录：{}".format(project))
        identity_path = cls._identity_path(project)
        if identity_path.exists():
            value = cls._read_identity(project)
            return value, False
        value = {
            "schema_version": 1,
            "node_id": str(uuid.uuid4()),
            "network_enabled": False,
            "registry": None,
            "backend": "file",
        }
        if display_name:
            value["display_name"] = display_name
        identity_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = identity_path.parent / ("." + identity_path.name + ".{}.tmp".format(uuid.uuid4()))
        descriptor = os.open(str(temporary), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(descriptor, _json_bytes(value))
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        try:
            os.link(str(temporary), str(identity_path))
        except FileExistsError:
            pass
        finally:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        actual = cls._read_identity(project)
        return actual, True

    # ---------- registration ----------
    def register(self, project, display_name=None):
        project = _path(project)
        identity, identity_created = self._ensure_identity(project, display_name)
        workflow_id = identity["node_id"]
        display_name = display_name or identity.get("display_name") or project.name
        now = _now()
        with self._transaction() as connection:
            path_owner = connection.execute(
                "SELECT id FROM nodes WHERE lifecycle='active' AND locator=?", (str(project),)
            ).fetchone()
            if path_owner is not None and path_owner[0] != workflow_id:
                raise RegistryError("同一路径已登记其他身份：{}".format(project))
            row = connection.execute(
                "SELECT {} FROM nodes WHERE id=?".format(self._NODE_COLUMNS), (workflow_id,)
            ).fetchone()
            if row is not None:
                previous = self._row(row)
                if previous["lifecycle"] == "active" and previous["path"] != str(project):
                    if Path(previous["path"]).exists():
                        raise RegistryError("相同身份同时存在于多个活动路径：{} 与 {}".format(previous["path"], project))
                changed = (previous["path"] != str(project) or previous["display_name"] != display_name or
                           previous["lifecycle"] != "active" or not previous["reachable"])
                if not changed:
                    metadata = self._meta(connection)
                    return dict(metadata, status="unchanged", identity_created=identity_created,
                                workflow_id=workflow_id, item=previous)
                revision = self._bump(connection)
                connection.execute(
                    "UPDATE nodes SET locator=?,display_name=?,lifecycle='active',reachable=1,updated_at=?,"
                    "updated_in_revision=?,tombstone_at=NULL,tombstone_reason=NULL WHERE id=?",
                    (str(project), display_name, now, revision, workflow_id),
                )
                status = "updated" if previous["lifecycle"] == "active" else "re-registered"
            else:
                revision = self._bump(connection)
                connection.execute(
                    "INSERT INTO nodes ({}) VALUES (?,?,?,?,?,?,?,?,?,?,?)".format(self._NODE_COLUMNS),
                    (workflow_id, str(project), display_name, identity.get("workflow_version"), "active", 1,
                     now, now, revision, None, None),
                )
                status = "registered"
            connection.execute(
                "INSERT INTO path_history(workflow_id,path,first_seen,last_seen) VALUES (?,?,?,?) "
                "ON CONFLICT(workflow_id,path) DO UPDATE SET last_seen=excluded.last_seen",
                (workflow_id, str(project), now, now),
            )
            row = connection.execute("SELECT {} FROM nodes WHERE id=?".format(self._NODE_COLUMNS), (workflow_id,)).fetchone()
            metadata = self._meta(connection)
        return dict(metadata, status=status, identity_created=identity_created,
                    workflow_id=workflow_id, item=self._row(row))

    def reconcile(self, project):
        project = _path(project)
        identity = self._read_identity(project)
        with self._transaction(readonly=True) as connection:
            row = connection.execute("SELECT lifecycle FROM nodes WHERE id=?", (identity["node_id"],)).fetchone()
        if row is not None and row[0] == "tombstone":
            raise RegistryError("该身份已有墓碑，reconcile 不会自动复活；请显式 register")
        return self.register(project)

    def repair(self, project):
        project = _path(project)
        identity = self._read_identity(project)
        workflow_id = identity["node_id"]
        now = _now()
        with self._transaction() as connection:
            row = connection.execute("SELECT {} FROM nodes WHERE id=?".format(self._NODE_COLUMNS), (workflow_id,)).fetchone()
            if row is None:
                raise RegistryError("中央登记簿中没有该身份，请使用 register/reconcile")
            previous = self._row(row)
            if previous["lifecycle"] == "tombstone":
                raise RegistryError("墓碑身份不能通过 repair 复活")
            if previous["path"] == str(project):
                metadata = self._meta(connection)
                return dict(metadata, status="unchanged", repaired=False, workflow_id=workflow_id, item=previous)
            if Path(previous["path"]).exists():
                raise RegistryError("原定位仍存在，不能确认哪个副本是活动权威")
            owner = connection.execute("SELECT id FROM nodes WHERE lifecycle='active' AND locator=?", (str(project),)).fetchone()
            if owner is not None and owner[0] != workflow_id:
                raise RegistryError("目标路径已登记其他身份")
            revision = self._bump(connection)
            connection.execute("UPDATE nodes SET locator=?,reachable=1,updated_at=?,updated_in_revision=? WHERE id=?",
                               (str(project), now, revision, workflow_id))
            connection.execute("INSERT INTO path_history(workflow_id,path,first_seen,last_seen) VALUES (?,?,?,?) "
                               "ON CONFLICT(workflow_id,path) DO UPDATE SET last_seen=excluded.last_seen",
                               (workflow_id, str(project), now, now))
            current = connection.execute("SELECT {} FROM nodes WHERE id=?".format(self._NODE_COLUMNS), (workflow_id,)).fetchone()
            metadata = self._meta(connection)
        return dict(metadata, status="repaired", repaired=True, workflow_id=workflow_id, item=self._row(current))

    # ---------- scan and relations ----------
    @staticmethod
    def _roots(roots):
        if isinstance(roots, (str, Path)):
            roots = [roots]
        return [_path(value) for value in roots]

    def _scan(self, roots, max_depth=5, max_nodes=1000):
        if type(max_depth) is not int or max_depth < 0:
            raise RegistryError("max_depth 必须是非负整数")
        if type(max_nodes) is not int or max_nodes < 1:
            raise RegistryError("max_nodes 必须是正整数")
        candidates, gaps, visited = [], [], set()
        for root in self._roots(roots):
            if root in visited:
                continue
            visited.add(root)
            if not root.is_dir():
                gaps.append({"code": "root_unavailable", "path": str(root)})
                continue
            queue = deque([(root, 0)])
            while queue:
                current, depth = queue.popleft()
                if len(candidates) >= max_nodes:
                    gaps.append({"code": "scan_truncated", "max_nodes": max_nodes})
                    break
                try:
                    children = sorted(current.iterdir(), key=lambda p: p.name)
                except OSError as error:
                    gaps.append({"code": "scan_error", "path": str(current), "message": str(error)})
                    continue
                if (current / ".agent-workflow").is_dir():
                    candidate = {"project": str(current), "path": str(current), "workflow_id": None}
                    identity_path = current / IDENTITY
                    try:
                        identity = self._read_identity(current)
                        candidate["workflow_id"] = identity["node_id"]
                        candidate["display_name"] = identity.get("display_name") or current.name
                    except FileNotFoundError:
                        candidate["status"] = "unenabled"
                    except (RegistryError, OSError) as error:
                        candidate.update(status="invalid_identity", error=str(error))
                    candidates.append(candidate)
                if depth >= max_depth:
                    if any(child.is_dir() and not child.is_symlink() for child in children):
                        gaps.append({"code": "depth_limit", "path": str(current), "max_depth": max_depth})
                    continue
                for child in children:
                    if child.is_symlink() or not child.is_dir() or child.name in (".git", ".agent-workflow"):
                        continue
                    queue.append((child, depth + 1))
        candidates.sort(key=lambda item: item["project"])
        return candidates, gaps

    @staticmethod
    def _classify(candidates, rows):
        by_id = {row[0]: row[1:] for row in rows}
        by_path = {row[1]: row[0] for row in rows if row[2] == "active"}
        occurrences = {}
        for candidate in candidates:
            if candidate.get("workflow_id"):
                occurrences.setdefault(candidate["workflow_id"], []).append(candidate["project"])
        gaps = []
        for candidate in candidates:
            identifier, project = candidate.get("workflow_id"), candidate["project"]
            if not identifier:
                continue
            if len(occurrences.get(identifier, ())) > 1:
                candidate["status"] = "identity_conflict"
            elif project in by_path and by_path[project] != identifier:
                candidate["status"] = "path_conflict"
            elif identifier not in by_id:
                candidate["status"] = "unregistered"
            elif by_id[identifier][0] == project and by_id[identifier][1] == "active":
                candidate["status"] = "registered"
            elif by_id[identifier][1] == "tombstone":
                candidate["status"] = "tombstoned_candidate"
            elif Path(by_id[identifier][0]).exists():
                candidate["status"] = "identity_conflict"
            else:
                candidate["status"] = "moved_candidate"
        for identifier, paths in sorted(occurrences.items()):
            if len(paths) > 1:
                gaps.append({"code": "identity_conflict", "workflow_id": identifier, "paths": sorted(paths)})
        return gaps

    def scan(self, roots, max_depth=5, max_nodes=1000):
        candidates, gaps = self._scan(roots, max_depth, max_nodes)
        try:
            with self._transaction(readonly=True) as connection:
                metadata = self._meta(connection)
                rows = connection.execute("SELECT id,locator,lifecycle FROM nodes").fetchall()
        except FileNotFoundError:
            metadata = {"schema_version": SCHEMA_VERSION, "registry_id": None, "revision": None}
            rows = []
        gaps.extend(self._classify(candidates, rows))
        unenabled = [item for item in candidates if item.get("status") == "unenabled"]
        missing = [item for item in candidates if item.get("status") in ("unregistered", "moved_candidate")]
        conflicts = [item for item in candidates if "conflict" in item.get("status", "") or item.get("status") == "tombstoned_candidate"]
        return dict(metadata, candidates=candidates, unenabled=unenabled, missing=missing,
                    conflicts=conflicts, gaps=gaps, truncated=any(g.get("code") == "scan_truncated" for g in gaps))

    def add_relation(self, source, target, kind):
        if not isinstance(source, str) or not isinstance(target, str) or not source or not target:
            raise RegistryError("关系端点不能为空")
        if kind not in ("contains", "related"):
            raise RegistryError("关系类型必须是 contains 或 related")
        if source == target:
            raise RegistryError("关系禁止自环")
        with self._transaction() as connection:
            count = connection.execute("SELECT COUNT(*) FROM nodes WHERE id IN (?,?) AND lifecycle='active'", (source, target)).fetchone()[0]
            if count != 2:
                raise RegistryError("关系端点必须是活动登记项目")
            existing = connection.execute("SELECT 1 FROM edges WHERE source=? AND target=? AND kind=?", (source, target, kind)).fetchone()
            if existing:
                return dict(self._meta(connection), status="unchanged", edge={"source": source, "target": target, "kind": kind})
            if kind == "contains":
                parent = connection.execute("SELECT 1 FROM edges WHERE target=? AND kind='contains' AND source<>?", (target, source)).fetchone()
                if parent:
                    raise RegistryError("P1 contains 操作界面只允许一个父节点")
                cycle = connection.execute(
                    "WITH RECURSIVE reachable(id) AS (SELECT target FROM edges WHERE source=? AND kind='contains' "
                    "UNION SELECT e.target FROM edges e JOIN reachable r ON e.source=r.id WHERE e.kind='contains') "
                    "SELECT 1 FROM reachable WHERE id=? LIMIT 1", (target, source)).fetchone()
                if cycle:
                    raise RegistryError("contains 会形成环")
            revision = self._bump(connection)
            connection.execute("INSERT INTO edges VALUES (?,?,?)", (source, target, kind))
            return dict(self._meta(connection), status="added", edge={"source": source, "target": target, "kind": kind})

    def remove_relation(self, source, target, kind):
        with self._transaction() as connection:
            row = connection.execute("SELECT 1 FROM edges WHERE source=? AND target=? AND kind=?", (source, target, kind)).fetchone()
            if row is None:
                return dict(self._meta(connection), status="unchanged", edge={"source": source, "target": target, "kind": kind})
            self._bump(connection)
            connection.execute("DELETE FROM edges WHERE source=? AND target=? AND kind=?", (source, target, kind))
            return dict(self._meta(connection), status="removed", edge={"source": source, "target": target, "kind": kind})

    def relations(self, workflow_id=None):
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            if workflow_id:
                rows = connection.execute("SELECT source,target,kind FROM edges WHERE source=? OR target=? ORDER BY source,target,kind", (workflow_id, workflow_id)).fetchall()
            else:
                rows = connection.execute("SELECT source,target,kind FROM edges ORDER BY source,target,kind").fetchall()
        return dict(metadata, edges=[{"source": row[0], "target": row[1], "kind": row[2]} for row in rows], truncated=False, gaps=[])

    # ---------- read-only queries ----------
    def list_nodes(self, limit=MAX_LIST):
        if type(limit) is not int or limit < 1 or limit > MAX_LIST:
            raise RegistryError("limit 必须是 1..{} 的整数".format(MAX_LIST))
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            rows = connection.execute("SELECT {} FROM nodes WHERE lifecycle='active' ORDER BY locator,id LIMIT ?".format(self._NODE_COLUMNS), (limit + 1,)).fetchall()
        items = [self._row(row) for row in rows[:limit]]
        truncated = len(rows) > limit
        gaps = [{"code": "list_truncated", "limit": limit}] if truncated else []
        return dict(metadata, items=items, truncated=truncated, gaps=gaps)

    def show(self, workflow_id):
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            row = connection.execute("SELECT {} FROM nodes WHERE id=?".format(self._NODE_COLUMNS), (workflow_id,)).fetchone()
            if row is None:
                raise RegistryError("工作流尚未登记：{}".format(workflow_id))
            history = [{"path": value[0], "first_seen": value[1], "last_seen": value[2]}
                       for value in connection.execute("SELECT path,first_seen,last_seen FROM path_history WHERE workflow_id=? ORDER BY path", (workflow_id,))]
            edges = [{"source": value[0], "target": value[1], "kind": value[2]}
                     for value in connection.execute("SELECT source,target,kind FROM edges WHERE source=? OR target=? ORDER BY source,target,kind", (workflow_id, workflow_id))]
        return dict(metadata, item=self._row(row), path_history=history, edges=edges, truncated=False, gaps=[])

    def subtree(self, workflow_id, max_depth=MAX_SUBTREE_DEPTH, max_nodes=MAX_SUBTREE_NODES):
        if type(max_depth) is not int or max_depth < 0 or max_depth > MAX_SUBTREE_DEPTH:
            raise RegistryError("max_depth 超出 0..{}".format(MAX_SUBTREE_DEPTH))
        if type(max_nodes) is not int or max_nodes < 1 or max_nodes > MAX_SUBTREE_NODES:
            raise RegistryError("max_nodes 超出 1..{}".format(MAX_SUBTREE_NODES))
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            rows = connection.execute("SELECT {} FROM nodes".format(self._NODE_COLUMNS)).fetchall()
            nodes = {row[0]: self._row(row) for row in rows}
            if workflow_id not in nodes:
                raise RegistryError("工作流尚未登记：{}".format(workflow_id))
            adjacency = {}
            for source, target in connection.execute("SELECT source,target FROM edges WHERE kind='contains' ORDER BY source,target"):
                adjacency.setdefault(source, []).append(target)
            queue, depths, selected, visited = deque([workflow_id]), {workflow_id: 0}, [], {workflow_id}
            edges = []
            truncated = False
            while queue:
                current = queue.popleft()
                if len(selected) >= max_nodes:
                    truncated = True
                    break
                selected.append(current)
                depth = depths[current]
                children = adjacency.get(current, [])
                if depth >= max_depth:
                    if children:
                        truncated = True
                    continue
                for child in children:
                    edges.append({"source": current, "target": child, "kind": "contains"})
                    if child not in visited:
                        visited.add(child)
                        depths[child] = depth + 1
                        queue.append(child)
                    if len(visited) > max_nodes:
                        truncated = True
            included = set(selected)
            edges = sorted({(item["source"], item["target"], item["kind"]) for item in edges if item["source"] in included and item["target"] in included})
        result_edges = [{"source": source, "target": target, "kind": kind} for source, target, kind in edges]
        gaps = [{"code": "subtree_truncated", "max_depth": max_depth, "max_nodes": max_nodes}] if truncated else []
        items = [nodes[key] for key in sorted(selected)]
        return dict(metadata, items=items, nodes=items, edges=result_edges, truncated=truncated, gaps=gaps)

    # ---------- lifecycle and recovery ----------
    def unregister(self, workflow_id, reason=""):
        now = _now()
        with self._transaction() as connection:
            row = connection.execute("SELECT lifecycle FROM nodes WHERE id=?", (workflow_id,)).fetchone()
            if row is None:
                raise RegistryError("工作流尚未登记：{}".format(workflow_id))
            if row[0] == "tombstone":
                return dict(self._meta(connection), status="unchanged", workflow_id=workflow_id)
            revision = self._bump(connection)
            connection.execute("UPDATE nodes SET lifecycle='tombstone',reachable=0,updated_at=?,updated_in_revision=?,tombstone_at=?,tombstone_reason=? WHERE id=?",
                               (now, revision, now, reason or None, workflow_id))
            return dict(self._meta(connection), status="unregistered", workflow_id=workflow_id)

    def doctor(self):
        result = {"status": "ok", "home": str(self.home), "config": str(self.config_path), "database": str(self.database_path), "warnings": [], "gaps": []}
        try:
            config = self._config()
            result["registry_id"] = config["registry_id"]
            connection = self._connect(readonly=True)
            try:
                integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
                result["integrity_check"] = integrity
                result["revision"] = self._meta(connection)["revision"]
                if integrity != "ok":
                    result["status"] = "partial"
                    result["gaps"].append({"code": "integrity_failed", "value": integrity})
            finally:
                connection.close()
            for path in (self.home, self.config_path, self.database_path):
                try:
                    mode = path.stat().st_mode & 0o777
                    if path == self.home and mode != 0o700:
                        result["warnings"].append({"code": "permission", "path": str(path), "mode": oct(mode)})
                    if path != self.home and mode != 0o600:
                        result["warnings"].append({"code": "permission", "path": str(path), "mode": oct(mode)})
                except OSError as error:
                    result["gaps"].append({"code": "stat_failed", "path": str(path), "message": str(error)})
        except (OSError, RegistryError) as error:
            result["status"] = "error"
            result["gaps"].append({"code": "registry_unavailable", "message": str(error)})
        return result

    def backup(self, destination=None):
        if destination is None:
            destination = self.backups_dir / ("registry-{}.sqlite3".format(_datetime.datetime.now().strftime("%Y%m%d%H%M%S")))
        destination = _path(destination)
        if destination.exists():
            raise RegistryError("备份目标已存在：{}".format(destination))
        destination.parent.mkdir(parents=True, exist_ok=True)
        source = self._connect(readonly=True)
        try:
            target = sqlite3.connect(str(destination), isolation_level=None)
            try:
                source.backup(target, pages=8, sleep=0.001)
                target.execute("PRAGMA journal_mode=WAL")
                target.execute("PRAGMA synchronous=FULL")
                target.execute("PRAGMA foreign_keys=ON")
                if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RegistryError("备份完整性检查失败")
            finally:
                target.close()
        finally:
            source.close()
        os.chmod(str(destination), 0o600)
        return {"status": "backup_completed", "destination": str(destination), "revision": self._meta(self._connect(readonly=True))["revision"]}

    def restore(self, source):
        source = _path(source)
        if not source.is_file():
            raise RegistryError("备份文件不存在：{}".format(source))
        config = self._config()
        connection = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            row = connection.execute("SELECT schema_version,registry_id,revision FROM meta WHERE singleton=1").fetchone()
            if row is None or row[0] != SCHEMA_VERSION or row[1] != config["registry_id"] or connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RegistryError("备份身份、schema 或完整性校验失败")
            revision = row[2]
        finally:
            connection.close()
        self.quarantine_dir.mkdir(parents=True, exist_ok=True)
        if self.database_path.exists():
            quarantine = self.quarantine_dir / ("registry-{}.sqlite3".format(_datetime.datetime.now().strftime("%Y%m%d%H%M%S%f")))
            shutil.copy2(str(self.database_path), str(quarantine))
            os.chmod(str(quarantine), 0o600)
        temporary = self.home / (".registry.restore.{}.tmp".format(uuid.uuid4()))
        shutil.copy2(str(source), str(temporary))
        os.chmod(str(temporary), 0o600)
        os.replace(str(temporary), str(self.database_path))
        return {"status": "restored", "source": str(source), "revision": revision}

    def export(self, destination=None):
        if destination is None:
            destination = self.exports_dir / ("registry-{}.json".format(_datetime.datetime.now().strftime("%Y%m%d%H%M%S")))
        destination = _path(destination)
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            nodes = [self._row(row) for row in connection.execute("SELECT {} FROM nodes ORDER BY id".format(self._NODE_COLUMNS))]
            edges = [{"source": row[0], "target": row[1], "kind": row[2]} for row in connection.execute("SELECT source,target,kind FROM edges ORDER BY source,target,kind")]
            history = [{"workflow_id": row[0], "path": row[1], "first_seen": row[2], "last_seen": row[3]} for row in connection.execute("SELECT workflow_id,path,first_seen,last_seen FROM path_history ORDER BY workflow_id,path")]
        payload = {"schema": "aw-global-registry-export/1", "registry_id": metadata["registry_id"], "revision": metadata["revision"], "exported_at": _now(), "nodes": nodes, "edges": edges, "path_history": history}
        _atomic_json(destination, payload)
        return {"status": "exported", "destination": str(destination), "revision": metadata["revision"]}


def result_envelope(command, data=None, status="ok", registry_id=None, revision=None, warnings=None, truncated=False, gaps=None):
    return {"schema": RESULT_SCHEMA, "command": command, "status": status, "registry_id": registry_id,
            "revision": revision, "data": data or {}, "warnings": warnings or [], "truncated": bool(truncated), "gaps": gaps or []}

