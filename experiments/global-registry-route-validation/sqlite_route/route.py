"""路线 C：项目本地身份与 SQLite 中央登记簿的隔离实验原型。"""

import base64
import contextlib
import fcntl
import json
import os
import sqlite3
import uuid
from collections import deque
from pathlib import Path


SCHEMA_VERSION = 1
MAX_LIMIT = 100
MAX_SUBTREE_DEPTH = 1000
MAX_SUBTREE_NODES = 1000
IDENTITY_PARTS = (".agent-workflow", "registry-identity.json")
FACTS_PARTS = (".agent-workflow", "local-facts.jsonl")


class Route:
    """CONTROL/registry.sqlite 是中央权威；项目事实始终留在本地。"""

    BUSY_TIMEOUT_MS = 5000

    def __init__(self, control_dir):
        self.control_dir = Path(control_dir).resolve()
        self.registry_path = self.control_dir / "registry.sqlite"
        self._initialized_marker = self.control_dir / ".registry-initialized"
        self._init_lock = self.control_dir / ".registry-init.lock"

    @staticmethod
    def _identity_path(project):
        return Path(project).resolve().joinpath(*IDENTITY_PARTS)

    @staticmethod
    def _valid_uuid(value):
        if not isinstance(value, str):
            raise ValueError("workflow_id 必须是 UUID 字符串")
        try:
            parsed = uuid.UUID(value)
        except (ValueError, AttributeError) as error:
            raise ValueError("workflow_id 必须是 UUID 字符串") from error
        if str(parsed) != value.lower():
            raise ValueError("workflow_id 必须是规范 UUID 字符串")
        return str(parsed)

    @classmethod
    def _read_identity(cls, project):
        path = cls._identity_path(project)
        try:
            with path.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
        except FileNotFoundError:
            raise
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("本地身份无法读取：{}".format(path)) from error
        if not isinstance(value, dict) or value.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("本地身份 schema_version 不受支持：{}".format(path))
        value["workflow_id"] = cls._valid_uuid(value.get("workflow_id"))
        return value

    @staticmethod
    def _fsync_directory(directory):
        descriptor = os.open(str(directory), os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _create_identity(self, project, workflow_id=None):
        project = Path(project).resolve()
        identity_path = self._identity_path(project)
        try:
            identity = self._read_identity(project)
        except FileNotFoundError:
            identity = None
        if identity is not None:
            if workflow_id is not None and identity["workflow_id"] != self._valid_uuid(workflow_id):
                raise ValueError("已有本地身份不得改变")
            return identity, False
        identifier = self._valid_uuid(workflow_id) if workflow_id else str(uuid.uuid4())
        identity = {
            "schema_version": SCHEMA_VERSION,
            "workflow_id": identifier,
            "display_name": project.name,
        }
        identity_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = identity_path.parent / ".registry-identity.{}.tmp".format(uuid.uuid4())
        try:
            with temporary.open("x", encoding="utf-8") as stream:
                json.dump(identity, stream, ensure_ascii=False, sort_keys=True, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(str(temporary), str(identity_path))
            except FileExistsError:
                pass
            self._fsync_directory(identity_path.parent)
        finally:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        existing = self._read_identity(project)
        if workflow_id is not None and existing["workflow_id"] != identifier:
            raise ValueError("并发初始化产生了不同身份，拒绝覆盖")
        return existing, True

    def _connect(self, readonly=False):
        try:
            if not self.registry_path.is_file():
                raise FileNotFoundError("中央登记簿不存在：{}".format(self.registry_path))
            if self.registry_path.stat().st_size == 0:
                raise ValueError("中央登记簿是空文件，拒绝当作新库重建")
            mode = "ro" if readonly else "rw"
            connection = sqlite3.connect(
                self.registry_path.as_uri() + "?mode=" + mode,
                uri=True,
                isolation_level=None,
                timeout=self.BUSY_TIMEOUT_MS / 1000,
            )
            try:
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("PRAGMA busy_timeout={}".format(self.BUSY_TIMEOUT_MS))
                if not readonly:
                    connection.execute("PRAGMA synchronous=FULL")
                journal = connection.execute("PRAGMA journal_mode").fetchone()[0]
                if journal.lower() != "wal":
                    raise ValueError("中央登记簿未使用 WAL")
                self._meta(connection)
                return connection
            except Exception:
                connection.close()
                raise
        except sqlite3.Error as error:
            raise ValueError("中央登记簿不可用：{}".format(error)) from error

    @staticmethod
    def _meta(connection):
        rows = connection.execute(
            "SELECT singleton, schema_version, registry_id, revision FROM meta"
        ).fetchall()
        if len(rows) != 1:
            raise ValueError("中央登记簿元数据缺失或不唯一")
        singleton, schema_version, registry_id, revision = rows[0]
        if singleton != 1 or schema_version != SCHEMA_VERSION:
            raise ValueError("中央登记簿结构版本不受支持")
        if type(revision) is not int or revision < 1:
            raise ValueError("中央登记簿 revision 无效")
        Route._valid_uuid(registry_id)
        return {"schema_version": schema_version, "registry_id": registry_id,
                "registry_revision": revision}

    @contextlib.contextmanager
    def _transaction(self, readonly=False):
        connection = self._connect(readonly=readonly)
        try:
            connection.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
            yield connection
            if readonly:
                connection.commit()
            else:
                self._commit(connection)
        except Exception as error:
            try:
                connection.rollback()
            except sqlite3.Error:
                pass
            if isinstance(error, sqlite3.Error):
                raise ValueError("SQLite 事务失败：{}".format(error)) from error
            raise
        finally:
            connection.close()

    @staticmethod
    def _commit(connection):
        connection.commit()

    def _initialize_if_needed(self):
        self.control_dir.mkdir(parents=True, exist_ok=True)
        with self._init_lock.open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                if self.registry_path.exists():
                    connection = self._connect()
                    connection.close()
                    return
                if self._initialized_marker.exists():
                    raise FileNotFoundError("已初始化的中央登记簿缺失，拒绝静默重建")
                descriptor = os.open(str(self._initialized_marker), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
                descriptor = os.open(str(self.registry_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
                connection = sqlite3.connect(str(self.registry_path), isolation_level=None)
                try:
                    connection.execute("PRAGMA journal_mode=WAL")
                    connection.execute("PRAGMA foreign_keys=ON")
                    connection.execute("PRAGMA synchronous=FULL")
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        "CREATE TABLE meta ("
                        "singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
                        "schema_version INTEGER NOT NULL CHECK(schema_version=1), "
                        "registry_id TEXT NOT NULL UNIQUE, "
                        "revision INTEGER NOT NULL CHECK(revision>=1))"
                    )
                    connection.execute(
                        "CREATE TABLE workflows ("
                        "workflow_id TEXT PRIMARY KEY NOT NULL, "
                        "current_path TEXT NOT NULL UNIQUE, "
                        "display_name TEXT NOT NULL, "
                        "workflow_version TEXT, "
                        "lifecycle TEXT NOT NULL CHECK(lifecycle IN ('active','archived')), "
                        "reachable INTEGER NOT NULL CHECK(reachable IN (0,1)), "
                        "updated_in_revision INTEGER NOT NULL) WITHOUT ROWID"
                    )
                    connection.execute(
                        "CREATE TABLE edges ("
                        "source TEXT NOT NULL REFERENCES workflows(workflow_id), "
                        "target TEXT NOT NULL REFERENCES workflows(workflow_id), "
                        "kind TEXT NOT NULL CHECK(kind IN ('contains','related')), "
                        "PRIMARY KEY(source,target,kind)) WITHOUT ROWID"
                    )
                    connection.execute("CREATE INDEX edges_target_kind ON edges(target,kind,source)")
                    connection.execute(
                        "INSERT INTO meta VALUES (1,1,?,1)", (str(uuid.uuid4()),)
                    )
                    connection.commit()
                except sqlite3.Error as error:
                    connection.rollback()
                    raise ValueError("中央登记簿初始化失败：{}".format(error)) from error
                except Exception:
                    connection.rollback()
                    # 保留失败现场，后续调用显式报错，不能覆盖为新的空权威。
                    raise
                finally:
                    connection.close()
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    @staticmethod
    def _item(row):
        return {
            "workflow_id": row[0], "path": row[1], "current_path": row[1],
            "display_name": row[2],
            "workflow_version": row[3], "lifecycle": row[4],
            "reachable": bool(row[5]), "updated_in_revision": row[6],
        }

    _ITEM_COLUMNS = "workflow_id,current_path,display_name,workflow_version,lifecycle,reachable,updated_in_revision"

    @staticmethod
    def _next_revision(connection):
        connection.execute("UPDATE meta SET revision=revision+1 WHERE singleton=1")
        return connection.execute("SELECT revision FROM meta WHERE singleton=1").fetchone()[0]

    def _upsert(self, project, workflow_id=None):
        project = Path(project).resolve()
        identity, identity_created = self._create_identity(project, workflow_id)
        self._initialize_if_needed()
        identifier = identity["workflow_id"]
        display_name = identity.get("display_name") or project.name
        version = identity.get("workflow_version")
        with self._transaction() as connection:
            path_owner = connection.execute(
                "SELECT workflow_id FROM workflows WHERE current_path=?", (str(project),)
            ).fetchone()
            if path_owner is not None and path_owner[0] != identifier:
                raise ValueError("同一路径已登记其他身份：{}".format(project))
            row = connection.execute(
                "SELECT {} FROM workflows WHERE workflow_id=?".format(self._ITEM_COLUMNS),
                (identifier,),
            ).fetchone()
            changed = False
            if row is None:
                revision = self._next_revision(connection)
                connection.execute(
                    "INSERT INTO workflows VALUES (?,?,?,?, 'active',1,?)",
                    (identifier, str(project), display_name, version, revision),
                )
                status = "registered"
            else:
                previous = self._item(row)
                old_path = Path(previous["path"])
                if old_path != project and old_path.exists():
                    raise ValueError("相同身份同时存在于多个活动路径：{} 与 {}".format(old_path, project))
                changed = (
                    previous["path"] != str(project) or previous["display_name"] != display_name
                    or previous["workflow_version"] != version or previous["lifecycle"] != "active"
                    or not previous["reachable"]
                )
                if changed:
                    revision = self._next_revision(connection)
                    connection.execute(
                        "UPDATE workflows SET current_path=?,display_name=?,workflow_version=?,"
                        "lifecycle='active',reachable=1,updated_in_revision=? WHERE workflow_id=?",
                        (str(project), display_name, version, revision, identifier),
                    )
                status = "updated" if changed else "unchanged"
            current = connection.execute(
                "SELECT {} FROM workflows WHERE workflow_id=?".format(self._ITEM_COLUMNS),
                (identifier,),
            ).fetchone()
            metadata = self._meta(connection)
        result = dict(metadata)
        result.update({"status": status, "identity_created": identity_created,
                       "workflow_id": identifier, "item": self._item(current)})
        return result

    def create_project(self, project, workflow_id=None):
        return self._upsert(project, workflow_id)

    def register(self, project):
        return self._upsert(project)

    def repair(self, project):
        identity = self._read_identity(project)
        result = self._upsert(project, identity["workflow_id"])
        result["repaired"] = result["status"] == "updated"
        return result

    @staticmethod
    def _roots(roots):
        if isinstance(roots, (str, Path)):
            roots = [roots]
        return [Path(root).resolve() for root in roots]

    def _scan_roots(self, roots, max_depth=5):
        if type(max_depth) is not int or max_depth < 0 or max_depth > 20:
            raise ValueError("max_depth 必须是 0..20 的整数")
        candidates, gaps = [], []
        seen_roots = set()
        for root in self._roots(roots):
            if root in seen_roots:
                continue
            seen_roots.add(root)
            if not root.is_dir():
                gaps.append({"code": "root_unavailable", "path": str(root)})
                continue

            def onerror(error):
                gaps.append({"code": "scan_error", "path": getattr(error, "filename", str(root)),
                             "message": str(error)})

            for directory, directories, files in os.walk(str(root), topdown=True,
                                                          followlinks=False, onerror=onerror):
                current = Path(directory)
                depth = len(current.relative_to(root).parts)
                directories[:] = sorted(name for name in directories
                                        if name not in (".git", ".agent-workflow"))
                if depth >= max_depth:
                    directories[:] = []
                if not (current / ".agent-workflow").is_dir():
                    continue
                candidate = {"project": str(current), "path": str(current), "workflow_id": None}
                try:
                    candidate["workflow_id"] = self._read_identity(current)["workflow_id"]
                except FileNotFoundError:
                    candidate["status"] = "legacy_missing_identity"
                except (ValueError, OSError) as error:
                    candidate["status"] = "invalid_identity"
                    candidate["error"] = str(error)
                candidates.append(candidate)
        candidates.sort(key=lambda item: item["project"])
        return candidates, gaps

    @staticmethod
    def _classify_candidates(candidates, rows):
        by_id = {row[0]: row[1] for row in rows}
        by_path = {row[1]: row[0] for row in rows}
        occurrences = {}
        for candidate in candidates:
            if candidate["workflow_id"]:
                occurrences.setdefault(candidate["workflow_id"], []).append(candidate["project"])
        gaps = []
        for candidate in candidates:
            identifier, project = candidate["workflow_id"], candidate["project"]
            if identifier is None:
                continue
            if len(occurrences[identifier]) > 1:
                candidate["status"] = "identity_conflict"
            elif project in by_path and by_path[project] != identifier:
                candidate["status"] = "path_conflict"
            elif identifier not in by_id:
                candidate["status"] = "unregistered"
            elif by_id[identifier] == project:
                candidate["status"] = "registered"
            elif Path(by_id[identifier]).exists():
                candidate["status"] = "identity_conflict"
            else:
                candidate["status"] = "moved_candidate"
        for identifier, paths in sorted(occurrences.items()):
            if len(paths) > 1:
                gaps.append({"code": "identity_conflict", "workflow_id": identifier,
                             "paths": sorted(paths)})
        return gaps

    def _empty_metadata(self):
        # 未初始化视图不创建权威；registry_id 仅按 control 路径稳定派生。
        return {"schema_version": SCHEMA_VERSION,
                "registry_id": str(uuid.uuid5(uuid.NAMESPACE_URL, self.control_dir.as_uri())),
                "registry_revision": 0}

    def _is_uninitialized(self):
        if self.registry_path.exists():
            return False
        if self._initialized_marker.exists():
            raise FileNotFoundError("已初始化的中央登记簿缺失，拒绝静默重建")
        return True

    def discover(self, roots, max_depth=5):
        candidates, gaps = self._scan_roots(roots, max_depth)
        if self._is_uninitialized():
            metadata, rows = self._empty_metadata(), []
        else:
            with self._transaction(readonly=True) as connection:
                metadata = self._meta(connection)
                rows = connection.execute("SELECT workflow_id,current_path FROM workflows").fetchall()
        gaps.extend(self._classify_candidates(candidates, rows))
        return dict(metadata, items=candidates, candidates=candidates, gaps=gaps)

    def add_edge(self, source_id, target_id, kind, roots):
        source_id, target_id = self._valid_uuid(source_id), self._valid_uuid(target_id)
        if kind not in ("contains", "related"):
            raise ValueError("关系类型必须是 contains 或 related")
        if kind == "contains" and source_id == target_id:
            raise ValueError("contains 禁止自环")
        with self._transaction() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM workflows WHERE workflow_id IN (?,?)",
                (source_id, target_id),
            ).fetchone()[0]
            if count != (1 if source_id == target_id else 2):
                raise ValueError("关系端点必须已经登记")
            exists = connection.execute(
                "SELECT 1 FROM edges WHERE source=? AND target=? AND kind=?",
                (source_id, target_id, kind),
            ).fetchone()
            if exists:
                metadata = self._meta(connection)
                return dict(metadata, status="unchanged",
                            edge={"source": source_id, "target": target_id, "kind": kind})
            if kind == "contains":
                cycle = connection.execute(
                    "WITH RECURSIVE reachable(id) AS ("
                    "SELECT target FROM edges WHERE source=? AND kind='contains' "
                    "UNION SELECT e.target FROM edges e JOIN reachable r ON e.source=r.id "
                    "WHERE e.kind='contains') SELECT 1 FROM reachable WHERE id=? LIMIT 1",
                    (target_id, source_id),
                ).fetchone()
                if cycle:
                    raise ValueError("contains 会形成环")
            revision = self._next_revision(connection)
            connection.execute("INSERT INTO edges VALUES (?,?,?)", (source_id, target_id, kind))
            metadata = self._meta(connection)
        return dict(metadata, status="added",
                    edge={"source": source_id, "target": target_id, "kind": kind})

    def archive(self, workflow_id, roots):
        workflow_id = self._valid_uuid(workflow_id)
        with self._transaction() as connection:
            row = connection.execute(
                "SELECT lifecycle FROM workflows WHERE workflow_id=?", (workflow_id,)
            ).fetchone()
            if row is None:
                raise ValueError("工作流尚未登记")
            status = "unchanged"
            if row[0] != "archived":
                revision = self._next_revision(connection)
                connection.execute(
                    "UPDATE workflows SET lifecycle='archived',reachable=0,updated_in_revision=? "
                    "WHERE workflow_id=?", (revision, workflow_id),
                )
                status = "archived"
            metadata = self._meta(connection)
        return dict(metadata, status=status, workflow_id=workflow_id)

    @staticmethod
    def _cursor_encode(metadata, item):
        raw = json.dumps({"registry_id": metadata["registry_id"],
                          "revision": metadata["registry_revision"],
                          "path": item["path"], "workflow_id": item["workflow_id"]},
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @staticmethod
    def _cursor_decode(cursor):
        try:
            raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
            value = json.loads(raw.decode("utf-8"))
            if set(value) != {"registry_id", "revision", "path", "workflow_id"}:
                raise ValueError
            return value
        except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("分页 cursor 无效") from error

    def _gaps(self, connection, roots):
        candidates, gaps = self._scan_roots(roots)
        rows = connection.execute("SELECT workflow_id,current_path FROM workflows").fetchall()
        gaps.extend(self._classify_candidates(candidates, rows))
        return gaps

    def list(self, roots, limit=100, cursor=None):
        if type(limit) is not int or limit < 1 or limit > MAX_LIMIT:
            raise ValueError("limit 必须是 1..{} 的整数".format(MAX_LIMIT))
        if cursor is None and self._is_uninitialized():
            candidates, gaps = self._scan_roots(roots)
            gaps.extend(self._classify_candidates(candidates, []))
            return dict(self._empty_metadata(), items=[], next_cursor=None, gaps=gaps)
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            parameters = []
            where = ""
            if cursor is not None:
                position = self._cursor_decode(cursor)
                if (position["registry_id"] != metadata["registry_id"]
                        or position["revision"] != metadata["registry_revision"]):
                    raise ValueError("分页期间登记簿已变化，请从第一页重新读取")
                where = "WHERE current_path>? OR (current_path=? AND workflow_id>?)"
                parameters = [position["path"], position["path"], position["workflow_id"]]
            rows = connection.execute(
                "SELECT {} FROM workflows {} ORDER BY current_path,workflow_id LIMIT ?".format(
                    self._ITEM_COLUMNS, where), parameters + [limit + 1],
            ).fetchall()
            items = [self._item(row) for row in rows[:limit]]
            next_cursor = self._cursor_encode(metadata, items[-1]) if len(rows) > limit else None
            gaps = self._gaps(connection, roots)
        return dict(metadata, items=items, next_cursor=next_cursor, gaps=gaps)

    def subtree(self, workflow_id, roots, max_depth=3, max_nodes=100):
        workflow_id = self._valid_uuid(workflow_id)
        if type(max_depth) is not int or max_depth < 0 or max_depth > MAX_SUBTREE_DEPTH:
            raise ValueError("max_depth 超出 0..{}".format(MAX_SUBTREE_DEPTH))
        if type(max_nodes) is not int or max_nodes < 1 or max_nodes > MAX_SUBTREE_NODES:
            raise ValueError("max_nodes 超出 1..{}".format(MAX_SUBTREE_NODES))
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            rows = connection.execute(
                "SELECT {} FROM workflows".format(self._ITEM_COLUMNS)
            ).fetchall()
            nodes_by_id = {row[0]: self._item(row) for row in rows}
            if workflow_id not in nodes_by_id:
                raise ValueError("工作流尚未登记")
            adjacency = {}
            for source, target in connection.execute(
                    "SELECT source,target FROM edges WHERE kind='contains' ORDER BY source,target"):
                adjacency.setdefault(source, []).append(target)
            queue, depths, selected, result_edges = deque([workflow_id]), {workflow_id: 0}, [], []
            visited = {workflow_id}
            truncated = False
            while queue:
                current = queue.popleft()
                if len(selected) >= max_nodes:
                    truncated = True
                    break
                selected.append(current)
                depth = depths[current]
                if depth >= max_depth:
                    if adjacency.get(current):
                        truncated = True
                    continue
                for child in adjacency.get(current, []):
                    result_edges.append({"source": current, "target": child, "kind": "contains"})
                    if child not in visited:
                        visited.add(child)
                        depths[child] = depth + 1
                        queue.append(child)
                    if len(visited) > max_nodes:
                        truncated = True
            gaps = self._gaps(connection, roots)
            if truncated:
                gaps.append({"code": "subtree_truncated", "max_depth": max_depth,
                             "max_nodes": max_nodes})
        included = set(selected)
        edges = [{"source": source, "target": target, "kind": kind}
                 for source, target, kind in sorted({(edge["source"], edge["target"], edge["kind"])
                                                     for edge in result_edges
                                                     if edge["source"] in included and edge["target"] in included})]
        items = [nodes_by_id[key] for key in sorted(selected)]
        return dict(metadata, items=items, nodes=items, edges=edges, gaps=gaps)

    def local_write(self, project, text):
        if not isinstance(text, str):
            raise ValueError("本地事实 text 必须是字符串")
        identity = self._read_identity(project)
        path = Path(project).resolve().joinpath(*FACTS_PARTS)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = (json.dumps({"text": text}, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        descriptor = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            written = 0
            while written < len(payload):
                written += os.write(descriptor, payload[written:])
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return {"status": "written", "workflow_id": identity["workflow_id"],
                "path": str(path), "bytes": len(payload)}

    def backup(self, destination, roots):
        destination = Path(destination).resolve()
        if destination.exists():
            raise FileExistsError("备份目标已存在：{}".format(destination))
        destination.parent.mkdir(parents=True, exist_ok=True)
        source = self._connect(readonly=True)
        target = None
        try:
            descriptor = os.open(str(destination), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            target = sqlite3.connect(str(destination), isolation_level=None)
            source.backup(target, pages=8, sleep=0.001)
            target.execute("PRAGMA journal_mode=WAL")
            target.execute("PRAGMA synchronous=FULL")
            metadata = self._meta(source)
            restored = self._meta(target)
            if restored != metadata:
                raise ValueError("备份元数据核对失败")
            gaps = self._gaps(source, roots)
        except sqlite3.Error as error:
            raise ValueError("在线备份失败：{}".format(error)) from error
        finally:
            if target is not None:
                target.close()
            source.close()
        return dict(metadata, destination=str(destination), status="backup_completed", gaps=gaps)
