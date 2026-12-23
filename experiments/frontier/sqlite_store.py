"""SQLite 关系权威原型；只在显式初始化时创建数据库。"""

import os
import contextlib
import fcntl
import sqlite3
import threading
import time
from pathlib import Path

if __package__:
    from .storage_common import RevisionConflict, mutated, normalize, validate
else:
    from storage_common import RevisionConflict, mutated, normalize, validate


def is_central(connection):
    return any(row[1] == 'registry_id' for row in connection.execute('PRAGMA table_info(meta)'))


def record_change_month(connection):
    """同业务事务只记 UTC 月份，提交后快照中断也能查出缺口。"""
    connection.execute('CREATE TABLE IF NOT EXISTS backup_change_months (month TEXT PRIMARY KEY) WITHOUT ROWID')
    connection.execute("INSERT OR IGNORE INTO backup_change_months VALUES (strftime('%Y-%m','now'))")


def change_months(connection):
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='backup_change_months'").fetchone():
        return set()
    return {row[0] for row in connection.execute('SELECT month FROM backup_change_months')}


def check_maintenance(path):
    path = Path(path)
    if os.path.lexists(str(path) + '.aw-migration') or (path.name == 'registry.sqlite3' and
            os.path.lexists(str(path.parent / '.migration-pending.json'))):
        raise ValueError('关系库正在迁移或已封存，请核对迁移状态')


def parent_conflicts(connection):
    return [row[0] for row in connection.execute(
        "SELECT target FROM edges WHERE kind='contains' GROUP BY target HAVING count(*)>1 ORDER BY target")]


def check_parent(connection, source, target):
    if connection.execute("SELECT 1 FROM edges WHERE kind='contains' AND target=? AND source<>?",
                          (target, source)).fetchone():
        raise ValueError('包含关系只允许一个父节点，请显式换父')


@contextlib.contextmanager
def registry_guard(path, exclusive=False, timeout=5):
    """全局库恢复互斥；普通独立库无此锁，读取不创建任何文件。"""
    path = Path(path)
    lock = path.parent / ".registry-init.lock"
    if path.name != "registry.sqlite3" or not lock.exists():
        check_maintenance(path)
        yield
        return
    if lock.is_symlink():
        raise ValueError("登记簿锁不能是符号链接")
    with lock.open("rb") as stream:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(stream.fileno(), (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ValueError("登记簿正在恢复或被锁定，请稍后重试")
                time.sleep(0.01)
        try:
            check_maintenance(path)
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class SQLiteRegistry:
    BUSY_TIMEOUT_MS = 5000

    def __init__(self, path):
        self.path = Path(path).resolve()
        self._lock = threading.RLock()
        self._closed = False

    def _check_open(self):
        if self._closed:
            raise ValueError("关系库实例已关闭")

    def _connect(self, readonly=False, initializing=False):
        self._check_open()
        if self.path.name == "registry.sqlite3" and (self.path.parent / ".restore-pending.json").exists():
            raise ValueError("全局登记簿恢复未完成，请使用全局 restore")
        if not self.path.is_file():
            raise FileNotFoundError("关系权威不存在：{}".format(self.path))
        mode = "ro" if readonly else "rw"
        connection = sqlite3.connect(
            self.path.as_uri() + "?mode=" + mode,
            uri=True,
            isolation_level=None,
            timeout=self.BUSY_TIMEOUT_MS / 1000,
        )
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout={}".format(self.BUSY_TIMEOUT_MS))
            connection.execute("PRAGMA synchronous=FULL")
            if initializing:
                journal = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            else:
                journal = connection.execute("PRAGMA journal_mode").fetchone()[0]
            if journal.lower() != "wal":
                raise ValueError("关系库未使用已约定的 WAL 持久化模式")
            return connection
        except Exception:
            connection.close()
            raise

    @staticmethod
    def _read_snapshot(connection):
        metadata = connection.execute("SELECT singleton, revision, schema_version FROM meta").fetchall()
        if len(metadata) != 1 or metadata[0][0] != 1 or metadata[0][2] != 1:
            raise ValueError("关系权威元数据缺失或版本不受支持")
        snapshot = {
            "revision": metadata[0][1],
            "nodes": [{"id": row[0], "locator": row[1]} for row in connection.execute(
                "SELECT id, locator FROM nodes ORDER BY id"
            )],
            "edges": [{"source": row[0], "target": row[1], "kind": row[2]} for row in connection.execute(
                "SELECT source, target, kind FROM edges ORDER BY source, target, kind"
            )],
        }
        if is_central(connection):
            active = {row[0] for row in connection.execute("SELECT id FROM nodes WHERE lifecycle='active'")}
            snapshot["nodes"] = [node for node in snapshot["nodes"] if node["id"] in active]
            snapshot["edges"] = [edge for edge in snapshot["edges"]
                                 if edge["source"] in active and edge["target"] in active]
        validate(snapshot)
        return snapshot

    def initialize(self, nodes, edges):
        initial = {"revision": 1, "nodes": nodes, "edges": edges}
        validate(initial)
        initial = normalize(initial)
        with self._lock:
            self._check_open()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                descriptor = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError as error:
                raise ValueError("关系权威已存在，拒绝覆盖") from error
            os.close(descriptor)
            connection = None
            try:
                connection = self._connect(initializing=True)
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE meta (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
                    "revision INTEGER NOT NULL CHECK(revision>=1), "
                    "schema_version INTEGER NOT NULL CHECK(schema_version=1))"
                )
                connection.execute(
                    "CREATE TABLE nodes (id TEXT PRIMARY KEY NOT NULL CHECK(length(id)>0), "
                    "locator TEXT NOT NULL CHECK(length(locator)>0)) WITHOUT ROWID"
                )
                connection.execute(
                    "CREATE TABLE edges (source TEXT NOT NULL REFERENCES nodes(id), "
                    "target TEXT NOT NULL REFERENCES nodes(id), "
                    "kind TEXT NOT NULL CHECK(kind IN ('contains','related')), "
                    "PRIMARY KEY(source,target,kind)) WITHOUT ROWID"
                )
                connection.execute("CREATE INDEX edges_target ON edges(target)")
                connection.execute("INSERT INTO meta VALUES (1,1,1)")
                connection.executemany("INSERT INTO nodes(id,locator) VALUES (?,?)", [
                    (node["id"], node["locator"]) for node in initial["nodes"]
                ])
                connection.executemany("INSERT INTO edges(source,target,kind) VALUES (?,?,?)", [
                    (edge["source"], edge["target"], edge["kind"]) for edge in initial["edges"]
                ])
                connection.commit()
            except Exception:
                if connection is not None:
                    connection.rollback()
                # 保留失败初始化文件作为显式故障，不把空文件当作可覆盖权威。
                raise
            finally:
                if connection is not None:
                    connection.close()

    @contextlib.contextmanager
    def _snapshot_reader(self):
        with registry_guard(self.path, timeout=self.BUSY_TIMEOUT_MS / 1000):
            try:
                connection = self._connect(readonly=True)
            except sqlite3.OperationalError as error:
                if (self.path.name != 'registry.sqlite3' or 'unable to open database file' not in str(error)
                        or not (self.path.parent / '.registry-init.lock').is_file()):
                    raise
            else:
                with contextlib.closing(connection):
                    connection.execute('BEGIN')
                    yield connection
                    connection.commit()
                return
        # 必须先释放共享锁。中央关系快照与 doctor 共用同一套独占冷读和身份校验。
        if __package__:
            from .global_registry import GlobalRegistry
        else:
            from global_registry import GlobalRegistry
        with GlobalRegistry(self.path.parent)._transaction(readonly=True) as reader:
            yield reader

    def snapshot(self, *, include_labels=False):
        try:
            with self._lock, self._snapshot_reader() as connection:
                value = self._read_snapshot(connection)
                if include_labels and is_central(connection):
                    value['labels'] = dict(connection.execute(
                        "SELECT id,display_name FROM nodes WHERE lifecycle='active'"))
                return value
        except sqlite3.Error as error:
            raise ValueError("SQLite 关系权威读取失败：{}".format(error)) from error

    def apply(self, expected_revision, upsert_nodes=None, add_edges=None,
              remove_edges=None, remove_nodes=None):
        with self._lock, contextlib.ExitStack() as guards, registry_guard(self.path, timeout=self.BUSY_TIMEOUT_MS / 1000):
            connection = None
            try:
                connection = self._connect()
                connection.execute("BEGIN IMMEDIATE")
                check_maintenance(self.path)
                previous = self._read_snapshot(connection)
                updated = mutated(previous, expected_revision, upsert_nodes, add_edges,
                                  remove_edges, remove_nodes)
                old_nodes = {node["id"]: node["locator"] for node in previous["nodes"]}
                new_nodes = {node["id"]: node["locator"] for node in updated["nodes"]}
                old_edges = {(edge["source"], edge["target"], edge["kind"]) for edge in previous["edges"]}
                new_edges = {(edge["source"], edge["target"], edge["kind"]) for edge in updated["edges"]}
                central = is_central(connection)
                if central:
                    if __package__:
                        from .global_registry import GlobalRegistry
                    else:
                        from global_registry import GlobalRegistry
                    registry = GlobalRegistry(self.path.parent)
                    registry._checked_generation(connection)
                    for source, target, kind in new_edges - old_edges:
                        for identifier in (source, target):
                            registry._require_ready(connection, identifier, guards)
                        if kind == 'contains':
                            check_parent(connection, source, target)
                    if old_nodes != new_nodes:
                        raise ValueError('全局登记簿禁止硬删除或直接改动节点，请使用登记、迁址或注销命令')
                    if old_edges == new_edges:
                        # 版本校验已经由 mutated 完成。空操作不能令已有恢复点失效。
                        connection.commit()
                        return previous['revision']
                # 先移除边，再更新节点，最后添加边，保持每条 SQL 的外键约束成立。
                connection.executemany("DELETE FROM edges WHERE source=? AND target=? AND kind=?",
                                       sorted(old_edges - new_edges))
                connection.executemany("DELETE FROM nodes WHERE id=?",
                                       [(key,) for key in sorted(old_nodes.keys() - new_nodes.keys())])
                connection.executemany("INSERT INTO nodes(id,locator) VALUES (?,?)", [
                    (key, new_nodes[key]) for key in sorted(new_nodes.keys() - old_nodes.keys())
                ])
                connection.executemany("UPDATE nodes SET locator=? WHERE id=?", [
                    (new_nodes[key], key) for key in sorted(new_nodes.keys() & old_nodes.keys())
                    if new_nodes[key] != old_nodes[key]
                ])
                connection.executemany("INSERT INTO edges(source,target,kind) VALUES (?,?,?)",
                                       sorted(new_edges - old_edges))
                if central and new_edges - old_edges and parent_conflicts(connection):
                    raise ValueError('存在多个父节点，拒绝新增关系')
                changed = connection.execute(
                    "UPDATE meta SET revision=? WHERE singleton=1 AND revision=?",
                    (updated["revision"], expected_revision),
                )
                if changed.rowcount != 1:
                    raise RevisionConflict("关系版本已变化，请重新读取后重试")
                if central:
                    record_change_month(connection)
                connection.commit()
            except Exception as error:
                if connection is not None:
                    connection.rollback()
                if isinstance(error, sqlite3.Error):
                    raise ValueError("SQLite 关系更新失败：{}".format(error)) from error
                raise
            finally:
                if connection is not None:
                    connection.close()

        if central:
            registry.recovery_points.committed()
            import sys
            result = registry.recovery_points.last_result or {}
            if result.get('notice'):
                print(result['notice'], file=sys.stderr)
            for notice in registry.recovery_points.warnings:
                print(notice['message'], file=sys.stderr)
        return updated['revision']

    def close(self):
        with self._lock:
            self._closed = True
