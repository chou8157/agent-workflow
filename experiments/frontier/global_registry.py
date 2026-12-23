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
import uuid
from collections import deque
from pathlib import Path

if __package__:
    from .sqlite_store import (change_months, check_maintenance, check_parent, parent_conflicts,
                               record_change_month, registry_guard)
    from .storage_common import validate
else:
    from sqlite_store import (change_months, check_maintenance, check_parent, parent_conflicts,
                              record_change_month, registry_guard)
    from storage_common import validate


SCHEMA_VERSION = 1
RESULT_SCHEMA = "aw-global-registry-result/1"
MAX_LIST = 100
MAX_SUBTREE_NODES = 100
MAX_SUBTREE_DEPTH = 3
IDENTITY = ".frontier-node.json"
MINIMUM_VERSION = {'registration': 7, 'relation': 7, 'migration': 7}
SUPPORTED_VERSION = 7


def select_subtree(root, adjacency, max_depth, max_nodes):
    """每层按身份排序，同一预算下查询和报告选取相同节点。"""
    depths, pending = {root: 0}, deque([root])
    while pending:
        current = pending.popleft()
        for child in adjacency.get(current, ()):
            if child not in depths:
                depths[child] = depths[current] + 1
                pending.append(child)
    ordered = sorted(depths, key=lambda key: (depths[key], key))
    eligible = [key for key in ordered if max_depth is None or depths[key] <= max_depth]
    skipped = {key: 'depth_budget' for key in ordered[len(eligible):]}
    if max_nodes is not None:
        skipped.update({key: 'node_budget' for key in eligible[max_nodes:]})
    return eligible[:max_nodes], skipped


def require_version(project, feature='relation'):
    workflow = project / '.agent-workflow'
    version = workflow / 'WORKFLOW_VERSION'
    if workflow.is_symlink() or version.is_symlink() or not version.is_file():
        raise RegistryError('项目结构版本未知或路径不安全')
    text = version.read_text(encoding='utf-8').strip()
    if text not in {str(number) for number in range(MINIMUM_VERSION[feature], SUPPORTED_VERSION + 1)}:
        raise RegistryError('工作流版本不满足当前能力要求，请检查升级计划')
    require_idle(project)
    return int(text)


def require_idle(project):
    workflow = project / '.agent-workflow'
    if workflow.is_symlink() or not workflow.is_dir():
        raise RegistryError('工作流目录异常')
    transactions = workflow / '.upgrade-transactions'
    if transactions.is_symlink() or (transactions.exists() and not transactions.is_dir()):
        raise RegistryError('项目事务目录异常')
    if transactions.exists():
        for directory in transactions.iterdir():
            journal = directory / 'journal.json'
            if directory.is_symlink() or journal.is_symlink() or not journal.is_file():
                raise RegistryError('存在未完成的项目事务')
            record = _read_json(journal)
            if (not isinstance(record, dict) or record.get('schema_version') != 1 or
                    record.get('state') not in ('committed', 'recovered')):
                raise RegistryError('存在未完成的项目事务')


@contextlib.contextmanager
def idle_project(project):
    """不创建文件，持锁期间禁止发起项目升级。锁竞争直接退出，避免与迁移逆序等待。"""
    workflow = Path(project) / '.agent-workflow'
    if workflow.is_symlink() or not workflow.is_dir():
        raise RegistryError('工作流目录异常')
    with contextlib.ExitStack() as stack:
        lock = workflow / '.upgrade-transaction.lock'
        for path in (workflow, lock):
            if path == lock and not os.path.lexists(lock):
                continue
            if path.is_symlink() or (path == lock and not path.is_file()):
                raise RegistryError('项目升级锁路径异常')
            try:
                descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
                stack.callback(os.close, descriptor)
                fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except OSError as error:
                raise RegistryError('项目升级锁不可用，请核对升级事务') from error
        require_idle(Path(project))
        yield


class RegistryError(ValueError):
    """登记簿输入、结构或权限错误。"""


def _now():
    return _datetime.datetime.now(_datetime.timezone.utc).isoformat()


def _uuid():
    return str(uuid.uuid4())


def _path(value):
    candidate = Path(os.path.abspath(str(Path(value).expanduser())))
    if candidate.is_symlink():
        raise RegistryError("拒绝符号链接路径：{}".format(candidate))
    return candidate.resolve()


def _location_exists(value):
    try:
        Path(value).lstat()
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False


def default_registry_home():
    value = os.environ.get("AGENT_WORKFLOW_REGISTRY_HOME")
    return _path(value) if value else Path.home() / ".agent-workflow" / "global-registry"


def _json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _sync_directory(path):
    descriptor = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _private_directory(path):
    if path.is_symlink():
        raise RegistryError("拒绝符号链接目录：{}".format(path))
    if not path.exists():
        _private_directory(path.parent)
        try:
            path.mkdir(mode=0o700)
        except FileExistsError:
            pass


def _atomic_json(path, value, mode=0o600, overwrite=True):
    path = Path(path)
    _private_directory(path.parent)
    temporary = path.parent / ("." + path.name + ".{}.tmp".format(uuid.uuid4()))
    descriptor = os.open(str(temporary), os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(_json_bytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(str(temporary), str(path))
        else:
            os.link(str(temporary), str(path))
        _sync_directory(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()


def _read_json(path):
    try:
        if Path(path).is_symlink():
            raise RegistryError("拒绝符号链接文件：{}".format(path))
        if not Path(path).is_file():
            raise RegistryError('需要普通文件：{}'.format(path))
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
        self.pending_path = self.home / ".restore-pending.json"
        self.policy_path = self.home / 'policy.json'
        if __package__:
            from .registry_backup import RecoveryPoints
        else:
            from registry_backup import RecoveryPoints
        self.recovery_points = RecoveryPoints(self)

    def policy(self):
        if not os.path.lexists(self.policy_path):
            return dict(version=1, enabled=True, excluded=[])
        value = _read_json(self.policy_path)
        if (not isinstance(value, dict) or value.get('version') != 1 or type(value.get('enabled')) is not bool
                or not isinstance(value.get('excluded'), list) or not all(isinstance(key, str) for key in value['excluded'])):
            raise RegistryError('登记策略异常，停止自动登记')
        return value

    def set_policy(self, action, project=None):
        if action == 'show':
            return self.policy()
        if action not in ('on', 'off', 'exclude', 'include') or (action in ('exclude', 'include')) != (project is not None):
            raise RegistryError('仅 exclude 和 include 需要指定项目')
        _private_directory(self.home)
        descriptor = os.open(self.home, os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            policy = self.policy()
            if project is None:
                policy['enabled'] = action == 'on'
            else:
                project = _path(project)
                keys = {'path:' + str(project)}
                if (project / IDENTITY).is_file():
                    keys.add('id:' + self._read_identity(project)['node_id'])
                excluded = set(policy['excluded'])
                policy['excluded'] = sorted(excluded | keys if action == 'exclude' else excluded - keys)
            _atomic_json(self.policy_path, policy)
            return policy
        finally:
            os.close(descriptor)

    def automatic(self, project):
        project = _path(project)
        policy = self.policy()
        if not policy['enabled'] or 'path:' + str(project) in policy['excluded']:
            return dict(status='skipped', reason='已关闭或排除')
        if (project / '.frontier-backup.json').exists():
            return dict(status='skipped', reason='备份')
        try:
            require_version(project, 'registration')
        except RegistryError as error:
            return dict(status='skipped', reason=str(error))
        if os.path.lexists(project / IDENTITY):
            identity = self._read_identity(project)
            if 'id:' + identity['node_id'] in policy['excluded'] or identity.get('network_enabled') is False:
                return dict(status='skipped', reason='项目已退出或排除')
            if identity.get('registry') and (identity.get('backend') != 'sqlite' or _path(identity['registry']) != self.database_path):
                return dict(status='skipped', reason='独立网络')
        if not self.config_path.exists():
            _private_directory(self.home)
            descriptor = os.open(self.home, os.O_RDONLY)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX)
                if not self.config_path.exists():
                    if any(path not in (self.policy_path, self.recovery_points.policy_path) for path in self.home.iterdir()):
                        raise RegistryError('中央目录已有数据但配置缺失，拒绝自动初始化')
                    self.init()
            finally:
                os.close(descriptor)
        return self._register(project, automatic=True)

    # ---------- central lifecycle ----------
    def _config(self, require_database=True, allow_pending=False):
        if self.pending_path.exists() and not allow_pending:
            raise RegistryError("上次恢复尚未完成；停止写入并重新执行 restore，现场保留在 quarantine")
        if not self.config_path.is_file():
            if self.database_path.exists():
                raise RegistryError("中央登记簿缺少 config.json，拒绝继续写入")
            raise FileNotFoundError("全局登记簿尚未初始化：{}".format(self.home))
        value = _read_json(self.config_path)
        if (not isinstance(value, dict) or type(value.get("schema_version")) is not int or value.get("schema_version") != SCHEMA_VERSION or
                not isinstance(value.get("registry_id"), str) or not value.get("registry_id") or
                value.get("database") != "registry.sqlite3"):
            raise RegistryError("全局登记簿配置无效")
        if require_database and not self.database_path.is_file():
            raise RegistryError("配置存在但中央数据库缺失，拒绝静默创建空库")
        return value

    @staticmethod
    def _create_schema(connection, registry_id):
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
        connection.execute("CREATE TABLE lifecycle_events (sequence INTEGER PRIMARY KEY, workflow_id TEXT NOT NULL REFERENCES nodes(id), "
                           "event TEXT NOT NULL, observed_at TEXT NOT NULL, reason TEXT, path TEXT NOT NULL)")
        connection.execute("INSERT INTO meta VALUES (1,1,1,?)", (registry_id,))
        # 旧 SQLiteRegistry.remove_nodes() 不得绕过注销语义。
        connection.execute(
            "CREATE TRIGGER reject_global_node_delete BEFORE DELETE ON nodes "
            "BEGIN SELECT RAISE(ABORT,'全局登记簿禁止硬删除节点，请使用 unregister'); END"
        )
        connection.execute(
            "CREATE TRIGGER reject_contains_cycle BEFORE INSERT ON edges WHEN NEW.kind='contains' "
            "BEGIN SELECT RAISE(ABORT,'contains 会形成环') WHERE NEW.source=NEW.target OR EXISTS ("
            "WITH RECURSIVE descendants(id) AS (SELECT target FROM edges WHERE source=NEW.target AND kind='contains' "
            "UNION SELECT e.target FROM edges e JOIN descendants d ON e.source=d.id WHERE e.kind='contains') "
            "SELECT 1 FROM descendants WHERE id=NEW.source); END"
        )

    def _prepare_home(self):
        for directory in (self.home, self.backups_dir, self.exports_dir, self.quarantine_dir):
            _private_directory(directory)
        try:
            descriptor = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            return
        os.close(descriptor)

    def init(self):
        self._prepare_home()
        with registry_guard(self.database_path, exclusive=True):
            try:
                if any(os.path.lexists(str(path)) for path in (self.config_path, self.database_path, self.pending_path)):
                    self._config()
                    raise RegistryError("全局登记簿已存在，拒绝覆盖")
                registry_id = _uuid()
                descriptor = os.open(str(self.database_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(descriptor)
                connection = sqlite3.connect(str(self.database_path), isolation_level=None)
                try:
                    connection.execute("PRAGMA journal_mode=WAL")
                    connection.execute("PRAGMA foreign_keys=ON")
                    connection.execute("PRAGMA synchronous=FULL")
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
            except sqlite3.Error as error:
                raise RegistryError("初始化失败，现场已保留：{}".format(error)) from error
        return self.doctor()

    def _connect(self, readonly=False):
        config = self._config()
        mode = "ro" if readonly else "rw"
        connection = None
        try:
            if self.database_path.is_symlink():
                raise RegistryError("拒绝符号链接数据库")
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
            connection.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
            self._validate_database(connection, config["registry_id"])
            return connection
        except Exception as error:
            if connection is not None:
                connection.close()
            if isinstance(error, sqlite3.Error):
                raise RegistryError("SQLite 中央登记簿不可用：{}".format(error)) from error
            raise

    @classmethod
    def _validate_database(cls, connection, registry_id=None):
        rows = connection.execute("SELECT singleton,revision,schema_version,registry_id FROM meta").fetchall()
        if (len(rows) != 1 or rows[0][0] != 1 or rows[0][2] != SCHEMA_VERSION or
                not isinstance(rows[0][3], str) or not rows[0][3] or
                (registry_id is not None and rows[0][3] != registry_id)):
            raise RegistryError("中央登记簿身份或 schema 不匹配")
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RegistryError("SQLite 完整性检查失败")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise RegistryError("SQLite 存在悬空引用")
        required = {"reject_global_node_delete", "reject_contains_cycle", "nodes_active_path"}
        installed = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type IN ('trigger','index')")}
        if not required <= installed:
            raise RegistryError("全局库约束缺失，拒绝降级写入")
        connection.execute("SELECT {} FROM nodes LIMIT 0".format(cls._NODE_COLUMNS))
        connection.execute("SELECT workflow_id,path,first_seen,last_seen FROM path_history LIMIT 0")
        connection.execute("SELECT sequence,workflow_id,event,observed_at,reason,path FROM lifecycle_events LIMIT 0")
        validate({"revision": rows[0][1],
                  "nodes": [{"id": row[0], "locator": row[1]} for row in connection.execute("SELECT id,locator FROM nodes")],
                  "edges": [{"source": row[0], "target": row[1], "kind": row[2]} for row in connection.execute("SELECT source,target,kind FROM edges")]})
        return cls._meta(connection)

    def _cold_stamp(self):
        # 部分系统 SQLite 无法只读打开没有辅助文件的 WAL 库。只对完全静止的主库回退。
        path = self.database_path
        if any(os.path.lexists(str(path) + suffix) for suffix in ('-wal', '-shm', '-journal')):
            raise RegistryError('登记簿存在辅助文件，请先核对数据库状态，禁止忽略日志')
        if not path.is_file() or path.is_symlink():
            raise RegistryError('登记簿主库不可用')
        with path.open('rb') as stream:
            info = os.fstat(stream.fileno())
            header = stream.read(20)
            if header[:16] != b'SQLite format 3\x00' or header[18:20] != b'\x02\x02':
                raise RegistryError('中央登记簿未使用 WAL 持久化模式')
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    @contextlib.contextmanager
    def _guarded_connection(self, readonly, *, before_open=contextlib.nullcontext):
        timeout = self.BUSY_TIMEOUT_MS / 1000
        with registry_guard(self.database_path, timeout=timeout), before_open():
            try:
                connection = self._connect(readonly=readonly)
            except RegistryError as error:
                cause = error.__cause__
                if not (readonly and isinstance(cause, sqlite3.OperationalError)
                        and 'unable to open database file' in str(cause)):
                    raise
            else:
                with contextlib.closing(connection):
                    yield connection
                return
        # 释放共享锁再独占。重新核实配置、文件头及身份，不对写事务或活动日志使用 immutable。
        with registry_guard(self.database_path, exclusive=True, timeout=timeout), before_open():
            config = self._config()
            stamp = self._cold_stamp()
            uri = self.database_path.as_uri() + '?mode=ro&immutable=1'
            try:
                with contextlib.closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as connection:
                    connection.execute('PRAGMA query_only=ON')
                    connection.execute('BEGIN')
                    self._validate_database(connection, config['registry_id'])
                    yield connection
                if self._cold_stamp() != stamp:
                    raise RegistryError('登记簿在只读核对期间变化，请重新检查')
            except sqlite3.Error as error:
                raise RegistryError('SQLite 中央登记簿不可用：{}'.format(error)) from error

    @contextlib.contextmanager
    def _transaction(self, readonly=False, protect=False):
        if self.config_path.exists() and not self.lock_path.is_file():
            raise RegistryError("中央维护锁缺失；请先诊断并从备份恢复")
        with self._guarded_connection(readonly) as connection:
            try:
                if not readonly:
                    self._checked_generation(connection)
                before = None if readonly else self._meta(connection)['revision']
                yield connection
                changed = not readonly and self._meta(connection)['revision'] != before
                connection.commit()
            except Exception as error:
                connection.rollback()
                if isinstance(error, sqlite3.Error):
                    raise RegistryError("SQLite 事务失败：{}".format(error)) from error
                raise
        if changed:
            self.recovery_points.committed(protected=protect)

    @staticmethod
    def _database_generation(connection):
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                                  "AND name='backup_generation'").fetchone():
            return 'initial'
        row = connection.execute('SELECT generation FROM backup_generation WHERE singleton=1').fetchone()
        if not row or not isinstance(row[0], str) or not row[0].strip():
            raise RegistryError('数据库恢复代次异常，请核对备份')
        return row[0]

    def _checked_generation(self, connection):
        generation = self._database_generation(connection)
        if self._config().get('generation', 'initial') != generation:
            raise RegistryError('配置与主库恢复代次不一致，请停写，核对同源备份后用当前版本恢复')
        return generation

    @staticmethod
    def _meta(connection):
        row = connection.execute("SELECT schema_version,registry_id,revision FROM meta WHERE singleton=1").fetchone()
        if row is None:
            raise RegistryError("中央登记簿元数据缺失")
        return {"schema_version": row[0], "registry_id": row[1], "revision": row[2]}

    @staticmethod
    def _bump(connection):
        connection.execute("UPDATE meta SET revision=revision+1 WHERE singleton=1")
        record_change_month(connection)
        return connection.execute("SELECT revision FROM meta WHERE singleton=1").fetchone()[0]

    @staticmethod
    def _row(row):
        return {
            "workflow_id": row[0], "path": row[1], "current_path": row[1],
            "display_name": row[2], "workflow_version": row[3], "lifecycle": row[4],
            "membership": row[4] == "active", "created_at": row[6], "updated_at": row[7],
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
        if (not isinstance(value, dict) or type(value.get("schema_version")) is not int or value.get("schema_version") != 1 or
                not isinstance(value.get("node_id"), str) or not value["node_id"].strip()):
            raise RegistryError("项目身份锚点无效：{}".format(path))
        if (('network_enabled' in value and type(value['network_enabled']) is not bool) or
                (value.get('registry') is not None and not isinstance(value['registry'], str)) or
                (value.get('network_enabled') and not value.get('registry'))):
            raise RegistryError('项目网络配置无效')
        return value

    @staticmethod
    def enabled(project):
        path = Path(project) / ".agent-workflow" / ".capabilities.json"
        if not path.exists():
            return False
        value = _read_json(path)
        if not isinstance(value, dict) or not isinstance(value.get("enabled"), list):
            raise RegistryError("项目能力清单无效")
        if value.get("version", 1) != 1:
            raise RegistryError("项目能力清单版本不支持")
        return "global-registry" in value["enabled"]

    def _ensure_identity(self, project, display_name=None):
        identity_path = self._identity_path(project)
        if (project / ".frontier-backup.json").exists():
            raise RegistryError("备份不能作为活动项目登记")
        if identity_path.exists() or identity_path.is_symlink():
            value = self._read_identity(project)
            if value.get('network_enabled') is False or ('registry' in value and not value['registry']):
                raise RegistryError('节点已退出或尚未绑定，请先明确恢复原网络')
            if value.get("registry") and (value.get("backend", "file") != "sqlite" or
                    _path(value["registry"]) != self.database_path):
                raise RegistryError("已有独立 frontier 网络，P1 不自动迁移或双写；请继续使用原网络")
            created = False
        else:
            value = {"schema_version": 1, "node_id": _uuid()}
            created = True
        return value, created

    @contextlib.contextmanager
    def _registration_transaction(self, project, identity, created):
        opened = False
        try:
            with self._transaction() as connection:
                opened = True
                yield connection
        except (OSError, ValueError, sqlite3.Error):
            if created and not opened and not self.pending_path.exists() and not (self.home / '.migration-pending.json').exists():
                _atomic_json(project / IDENTITY, identity, overwrite=False)
            raise

    @contextlib.contextmanager
    def _project_guard(self, project):
        # 锁目录 inode，避免创建另一份身份锚点；扫描和查询不加写锁。
        if not project.is_dir() or not (project / ".agent-workflow").is_dir():
            raise RegistryError("项目必须已存在 .agent-workflow 工作流目录：{}".format(project))
        if (project / ".agent-workflow").is_symlink():
            raise RegistryError("工作流目录不能是符号链接")
        descriptor = os.open(str(project), os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)

    # ---------- registration ----------
    def register(self, project, display_name=None):
        return self._register(project, display_name, revive=True)

    def register_checked(self, project, name=None, confirmation=None):
        return self._register(project, name, revive=True, confirmation=confirmation, preview=True)

    def _register(self, project, display_name=None, revive=False, repairing=False, confirmation=None, preview=False, automatic=False):
        project = _path(project)
        with self._project_guard(project), idle_project(project):
            check_maintenance(self.database_path)
            if not automatic and not revive and not (project / IDENTITY).exists() and not self.enabled(project):
                raise RegistryError("项目未启用且没有锚点；请显式 register")
            if repairing and not (project / IDENTITY).exists():
                raise RegistryError("迁址修复需要已有身份锚点")
            identity, identity_created = self._ensure_identity(project, display_name)
            workflow_id = identity["node_id"]
            if automatic or (not revive and not repairing):
                policy = self.policy()
                if not policy['enabled'] or {'path:' + str(project), 'id:' + workflow_id}.intersection(policy['excluded']):
                    if automatic:
                        return dict(status='skipped', reason='已关闭或排除')
                    raise RegistryError('自动登记已关闭或项目已排除，跳过补账')
            if automatic:
                require_version(project, 'registration')
            version_path = project / ".agent-workflow" / "WORKFLOW_VERSION"
            if version_path.is_symlink() or (version_path.exists() and not version_path.is_file()):
                raise RegistryError('项目结构版本路径不安全')
            version = version_path.read_text(encoding="utf-8").strip() if version_path.is_file() else None
            if version is not None and version not in {str(n) for n in range(1, SUPPORTED_VERSION + 1)}:
                raise RegistryError('项目结构版本不受支持')
            now = _now()
            with self._registration_transaction(project, identity, identity_created) as connection:
                owner = connection.execute("SELECT id FROM nodes WHERE lifecycle='active' AND locator=?", (str(project),)).fetchone()
                if owner and owner[0] != workflow_id:
                    raise RegistryError("同一路径已登记其他身份")
                row = connection.execute("SELECT {} FROM nodes WHERE id=?".format(self._NODE_COLUMNS), (workflow_id,)).fetchone()
                if identity_created and row:
                    raise RegistryError('新身份已被占用')
                if not identity_created and self._read_identity(project) != identity:
                    raise RegistryError('登记期间项目身份已变化')
                display_name = display_name or (self._row(row)['display_name'] if row else identity.get('display_name')) or project.name
                if row:
                    previous = self._row(row)
                    if previous["lifecycle"] == "tombstone" and not revive:
                        raise RegistryError("该身份已有墓碑，只有显式 register 可以重新登记")
                    if previous['lifecycle'] == 'tombstone' and preview and confirmation != self._meta(connection)['revision']:
                        edges = [dict(source=source, target=target, kind=kind) for source, target, kind in connection.execute(
                            'SELECT source,target,kind FROM edges WHERE source=? OR target=? ORDER BY source,target,kind', (workflow_id, workflow_id))]
                        return dict(self._meta(connection), status='partial', edges=edges, item=previous,
                                    gaps=[dict(code='confirmation_required', message='核对保留关系后使用 --confirm-revive {}'.format(self._meta(connection)['revision']))])
                    if previous['lifecycle'] == 'tombstone' and parent_conflicts(connection):
                        raise RegistryError('存在多个父节点，先处理保留关系')
                    if previous["path"] != str(project):
                        if _location_exists(previous["path"]):
                            raise RegistryError("相同身份原定位仍存在，拒绝把独立副本当作迁址")
                        if previous["lifecycle"] == "active" and not repairing:
                            raise RegistryError("身份路径已改变，请显式 repair 修复迁址")
                    changed = (previous["path"] != str(project) or previous["display_name"] != display_name or
                               previous["lifecycle"] != "active" or previous["workflow_version"] != version)
                    if not changed:
                        return dict(self._meta(connection), status="unchanged", identity_created=identity_created,
                                    workflow_id=workflow_id, item=previous)
                    revision = self._bump(connection)
                    connection.execute("UPDATE nodes SET locator=?,display_name=?,workflow_version=?,lifecycle='active',"
                                       "reachable=1,updated_at=?,updated_in_revision=?,tombstone_at=NULL,tombstone_reason=NULL WHERE id=?",
                                       (str(project), display_name, version, now, revision, workflow_id))
                    status = "re-registered" if previous["lifecycle"] == "tombstone" else "updated"
                else:
                    if repairing:
                        raise RegistryError("中央无此身份，请使用 reconcile；关系、墓碑及历史无备份不可恢复")
                    if identity_created:
                        _atomic_json(project / IDENTITY, identity, overwrite=False)
                    revision = self._bump(connection)
                    connection.execute("INSERT INTO nodes ({}) VALUES (?,?,?,?,?,?,?,?,?,?,?)".format(self._NODE_COLUMNS),
                                       (workflow_id, str(project), display_name, version, "active", 1, now, now, revision, None, None))
                    status = "registered"
                connection.execute("INSERT INTO path_history VALUES (?,?,?,?) ON CONFLICT(workflow_id,path) "
                                   "DO UPDATE SET last_seen=excluded.last_seen", (workflow_id, str(project), now, now))
                connection.execute("INSERT INTO lifecycle_events(workflow_id,event,observed_at,reason,path) VALUES (?,?,?,?,?)",
                                   (workflow_id, status, now, None, str(project)))
                current = connection.execute("SELECT {} FROM nodes WHERE id=?".format(self._NODE_COLUMNS), (workflow_id,)).fetchone()
                return dict(self._meta(connection), status=status, identity_created=identity_created,
                            workflow_id=workflow_id, item=self._row(current))

    def reconcile(self, project):
        project = _path(project)
        if not (project / IDENTITY).exists() and not self.enabled(project):
            result = self.automatic(project)
            if result['status'] == 'skipped':
                raise RegistryError(result['reason'])
            return result
        return self._register(project)

    def repair(self, project):
        return self._register(project, repairing=True)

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
        roots = self._roots(roots)
        if not roots:
            raise RegistryError("扫描必须指定根目录")
        candidates, gaps, visited = [], [], set()
        queue = deque((root, 0) for root in sorted(set(roots)))
        scheduled = {root for root, _ in queue}
        truncated = False
        while queue:
            current, depth = queue.popleft()
            if current in visited:
                continue
            if len(visited) >= max_nodes:
                truncated = True
                break
            visited.add(current)
            if current.is_symlink() or not current.is_dir():
                gaps.append({"code": "root_unavailable", "path": str(current)})
                continue
            try:
                if (current / '.frontier-backup.json').exists():
                    gaps.append(dict(code='skipped_backup', path=str(current)))
                    continue
                workflow = current / ".agent-workflow"
                if workflow.is_dir() and not workflow.is_symlink():
                    candidate = {"project": str(current), "path": str(current), "workflow_id": None,
                                 "enabled": False, "status": "unenabled"}
                    try:
                        candidate["enabled"] = self.enabled(current)
                        version = workflow / 'WORKFLOW_VERSION'
                        candidate['workflow_version'] = (version.read_text(encoding='utf-8').strip()
                                                         if not version.is_symlink() and version.is_file() else None)
                        anchor = current / IDENTITY
                        if anchor.exists() or anchor.is_symlink():
                            identity = self._read_identity(current)
                            candidate.update(workflow_id=identity["node_id"], display_name=identity.get("display_name") or current.name)
                            if identity.get('network_enabled') is False:
                                candidate['status'] = 'detached'
                            elif identity.get("registry") and (identity.get("backend", "file") != "sqlite" or
                                    identity["registry"] != str(self.database_path)):
                                candidate["status"] = "independent_network"
                                candidate['backend'] = identity.get('backend', 'file')
                        elif candidate["enabled"]:
                            candidate["status"] = "unregistered"
                    except (ValueError, OSError) as error:
                        candidate.update(status="invalid_identity", error=str(error))
                        gaps.append({"code": "invalid_identity", "path": str(current), "message": str(error)})
                    candidates.append(candidate)
                children = []
                for child in sorted(current.iterdir()):
                    if child.name in ('.git', '.agent-workflow'):
                        continue
                    if child.is_symlink():
                        gaps.append({'code': 'skipped_link', 'path': str(child)})
                    elif child.is_dir():
                        if child.name in ('.cache', '.venv', 'node_modules', '__pycache__', 'backups', 'vendor') or (child / '.frontier-backup.json').exists():
                            gaps.append({'code': 'skipped_directory', 'path': str(child)})
                        else:
                            children.append(child)
            except OSError as error:
                gaps.append({"code": "scan_error", "path": str(current), "message": str(error)})
                continue
            if depth >= max_depth:
                if children:
                    truncated = True
                    gaps.append({"code": "depth_limit", "path": str(current), "max_depth": max_depth})
                continue
            for child in children:
                if child not in scheduled:
                    if len(scheduled) >= max_nodes:
                        truncated = True
                        break
                    scheduled.add(child)
                    queue.append((child, depth + 1))
        if truncated:
            gaps.append({"code": "scan_truncated", "max_nodes": max_nodes, "max_depth": max_depth})
        return sorted(candidates, key=lambda item: item["project"]), gaps, len(visited), truncated

    @staticmethod
    def _classify(candidates, rows):
        by_id = {row[0]: row[1:] for row in rows}
        by_path = {row[1]: row[0] for row in rows if row[2] == "active"}
        occurrences = {}
        for candidate in candidates:
            if candidate.get("workflow_id"):
                occurrences.setdefault(candidate["workflow_id"], []).append(candidate["project"])
        for candidate in candidates:
            identifier, project = candidate.get("workflow_id"), candidate["project"]
            candidate['binding'] = 'independent' if candidate['status'] == 'independent_network' else 'unconfirmed'
            if candidate["status"] in ('invalid_identity', 'detached'):
                continue
            if project in by_path and by_path[project] != identifier:
                candidate["status"] = "path_conflict"
            elif not identifier:
                continue
            elif len(occurrences[identifier]) > 1:
                candidate["status"] = "identity_conflict"
            elif identifier not in by_id and candidate['binding'] == 'independent':
                continue
            elif identifier not in by_id:
                candidate["status"] = "unregistered"
            elif by_id[identifier][1] == "tombstone":
                candidate["status"] = "tombstoned_candidate"
            elif by_id[identifier][0] == project:
                if candidate['binding'] != 'independent':
                    candidate.update(status='registered', binding='central')
            else:
                candidate["status"] = "moved_candidate"
                candidate['previous_location'] = 'unknown'

    def scan(self, roots, max_depth=5, max_nodes=1000):
        candidates, gaps, visited_count, truncated = self._scan(roots, max_depth, max_nodes)
        try:
            with self._transaction(readonly=True) as connection:
                metadata = self._meta(connection)
                rows = connection.execute("SELECT id,locator,lifecycle FROM nodes").fetchall()
        except (ValueError, OSError) as error:
            metadata = {"schema_version": SCHEMA_VERSION, "registry_id": None, "revision": None}
            rows = []
            gaps.append({"code": "registry_unavailable", "message": str(error),
                         "recovery": "锚点可补身份/当前路径；人工关系、墓碑及历史无备份不可恢复"})
        self._classify(candidates, rows)
        active = {row[0]: row[1:] for row in rows}
        for candidate in candidates:
            registered = active.get(candidate.get('workflow_id'))
            candidate['central_status'] = ('unknown' if metadata['revision'] is None else
                                           registered[1] if registered else 'unregistered')
        unenabled = [item for item in candidates if item["status"] == "unenabled"]
        missing = [item for item in candidates if item["status"] in ("unregistered", "moved_candidate")]
        conflicts = [item for item in candidates if item["status"] in
                     ("identity_conflict", "path_conflict", "tombstoned_candidate", "invalid_identity", "independent_network", "detached")]
        gaps.extend({"code": item["status"], "path": item["path"]} for item in conflicts)
        return dict(metadata, candidates=candidates, unenabled=unenabled, missing=missing,
                    conflicts=conflicts, gaps=gaps, truncated=truncated, visited_count=visited_count, observed_at=_now())

    def overview(self, limit=MAX_LIST, offset=0, revision=None, *, registry_only=False):
        # 保留普通概览的数字偏移。中央只读续页携带范围，漏传参数时先拒绝再打开数据库。
        if isinstance(offset, str) and offset.startswith('registry-only-'):
            if not registry_only:
                raise RegistryError('仅查询中央登记信息的续页必须保留 --registry-only')
            offset = offset[len('registry-only-'):]
        if isinstance(offset, str) and offset.isascii() and offset.isdigit():
            offset = int(offset)
        if type(offset) is not int or not 1 <= limit <= MAX_LIST or offset < 0 or (offset and revision is None):
            raise RegistryError('分页须指定有效上限、偏移量及首次查询的 revision')
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            if revision is not None and revision != metadata['revision']:
                raise RegistryError('登记簿版本已变化，请重新查询')
            rows = connection.execute("SELECT {} FROM nodes WHERE lifecycle='active' ORDER BY locator,id".format(self._NODE_COLUMNS)).fetchall()
            active = {row[0] for row in rows}
            page = rows[offset:offset + limit]
            listed = {row[0] for row in page}
            edges, connected, parents = [], set(), {}
            for source, target, kind in connection.execute('SELECT source,target,kind FROM edges ORDER BY source,target,kind'):
                if source not in active or target not in active:
                    continue
                connected.update((source, target))
                if kind == 'contains':
                    parents.setdefault(target, []).append(source)
                if source in listed:
                    edges.append(dict(source=source, target=target, kind=kind))
            gaps = [dict(code='multiple_parents', workflow_id=target) for target in parent_conflicts(connection)]
        items = [dict(self._row(row), parents=parents.get(row[0], []), independent=row[0] not in connected) for row in page]
        following = offset + len(items)
        more = following < len(rows)
        if registry_only and more:
            following = 'registry-only-{}'.format(following)
        return dict(metadata, items=items, edges=edges, total=len(rows), listed=len(items),
                    independent_count=len(active - connected), observed_at=_now(), truncated=more,
                    next_offset=following if more else None, **self._query_checks(items, gaps, registry_only))

    def rename(self, workflow_id, name):
        if not name.strip():
            raise RegistryError('展示名不能为空')
        with self._transaction() as connection:
            row = connection.execute("SELECT display_name FROM nodes WHERE id=? AND lifecycle='active'", (workflow_id,)).fetchone()
            if not row:
                raise RegistryError('未找到活动项目')
            if row[0] == name:
                return dict(self._meta(connection), status='unchanged')
            revision = self._bump(connection)
            connection.execute('UPDATE nodes SET display_name=?,updated_at=?,updated_in_revision=? WHERE id=?',
                               (name, _now(), revision, workflow_id))
            return dict(self._meta(connection), status='updated', workflow_id=workflow_id, display_name=name)

    def reparent(self, target, expected, replacement):
        with contextlib.ExitStack() as guards, self._transaction() as connection:
            parents = connection.execute("SELECT source FROM edges WHERE target=? AND kind='contains'", (target,)).fetchall()
            if parents != [(expected,)]:
                raise RegistryError('原父节点已变化或存在多父关系，请重新核对')
            if expected == replacement:
                return dict(self._meta(connection), status='unchanged')
            for identifier in (target, expected, replacement):
                self._require_ready(connection, identifier, guards)
            connection.execute("DELETE FROM edges WHERE target=? AND kind='contains'", (target,))
            connection.execute("INSERT INTO edges VALUES (?,?,'contains')", (replacement, target))
            self._bump(connection)
            return dict(self._meta(connection), status='updated', source=replacement, target=target)

    def _require_ready(self, connection, identifier, guards):
        row = connection.execute("SELECT locator FROM nodes WHERE id=? AND lifecycle='active'", (identifier,)).fetchone()
        if not row or str(_path(row[0])) != row[0]:
            raise RegistryError('未找到活动项目或路径已变化')
        guards.enter_context(idle_project(row[0]))
        identity, created = self._ensure_identity(Path(row[0]))
        if created or identity['node_id'] != identifier:
            raise RegistryError('未找到活动项目或身份不匹配')
        require_version(Path(row[0]))

    def add_relation(self, source, target, kind):
        if not isinstance(source, str) or not isinstance(target, str) or not source or not target:
            raise RegistryError("关系端点不能为空")
        if kind not in ("contains", "related"):
            raise RegistryError("关系类型必须是 contains 或 related")
        if source == target and kind == "contains":
            raise RegistryError("contains 禁止自环")
        if kind == "related":
            source, target = sorted((source, target))
        with contextlib.ExitStack() as guards, self._transaction() as connection:
            count = connection.execute("SELECT COUNT(*) FROM nodes WHERE id IN (?,?) AND lifecycle='active'", (source, target)).fetchone()[0]
            if count != 2:
                raise RegistryError("关系端点必须是活动登记项目")
            existing = connection.execute("SELECT 1 FROM edges WHERE source=? AND target=? AND kind=?", (source, target, kind)).fetchone()
            if existing:
                return dict(self._meta(connection), status="unchanged", edge={"source": source, "target": target, "kind": kind})
            for identifier in (source, target):
                self._require_ready(connection, identifier, guards)
            if kind == "contains":
                try:
                    check_parent(connection, source, target)
                except ValueError as error:
                    raise RegistryError(str(error)) from error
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
        if kind not in ("contains", "related"):
            raise RegistryError("关系类型必须是 contains 或 related")
        if kind == "related":
            source, target = sorted((source, target))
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
    def list_nodes(self, limit=MAX_LIST, *, registry_only=False):
        if type(limit) is not int or limit < 1 or limit > MAX_LIST:
            raise RegistryError("limit 必须是 1..{} 的整数".format(MAX_LIST))
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            rows = connection.execute("SELECT {} FROM nodes WHERE lifecycle='active' ORDER BY locator,id LIMIT ?".format(self._NODE_COLUMNS), (limit + 1,)).fetchall()
        items = [self._row(row) for row in rows[:limit]]
        truncated = len(rows) > limit
        gaps = [{"code": "list_truncated", "limit": limit}] if truncated else []
        return dict(metadata, items=items, truncated=truncated, **self._query_checks(items, gaps, registry_only), observed_at=_now())

    def locate(self, project):
        """只核对指定目录，不遍历、不登记，也不自动打开独立网络。"""
        project = _path(project)
        if (project / '.frontier-backup.json').exists():
            raise RegistryError('备份不可作为活动项目')
        identity = self._read_identity(project)
        key = identity['node_id']
        if identity.get('network_enabled') is False:
            raise RegistryError('该目录已退出关联，请核对原网络')
        if identity.get('registry') and (identity.get('backend') != 'sqlite' or
                                         _path(identity['registry']) != self.database_path):
            message = ('独立 SQLite 网络，授权读取来源库后使用 migrate plan 预览整库'
                       if identity.get('backend') == 'sqlite' else '独立网络，请沿用原有关系库')
            return dict(workflow_id=key, gaps=[dict(code='independent_network', workflow_id=key, message=message)])
        with self._transaction(readonly=True) as connection:
            row = connection.execute('SELECT {} FROM nodes WHERE id=?'.format(self._NODE_COLUMNS), (key,)).fetchone()
            if row is None or row[1] != str(project) or row[4] != 'active':
                raise RegistryError('未找到同址活动登记，请核对身份、补账或迁址')
            return dict(self._meta(connection), workflow_id=key, item=self._row(row))

    def show(self, workflow_id, *, registry_only=False):
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            row = connection.execute("SELECT {} FROM nodes WHERE id=?".format(self._NODE_COLUMNS), (workflow_id,)).fetchone()
            if row is None:
                raise RegistryError("工作流尚未登记：{}".format(workflow_id))
            history = [{"path": value[0], "first_seen": value[1], "last_seen": value[2]}
                       for value in connection.execute("SELECT path,first_seen,last_seen FROM path_history WHERE workflow_id=? ORDER BY path", (workflow_id,))]
            edges = [{"source": value[0], "target": value[1], "kind": value[2]}
                     for value in connection.execute("SELECT source,target,kind FROM edges WHERE source=? OR target=? ORDER BY source,target,kind", (workflow_id, workflow_id))]
            events = [dict(zip(("sequence", "event", "observed_at", "reason", "path"), value))
                      for value in connection.execute("SELECT sequence,event,observed_at,reason,path FROM lifecycle_events WHERE workflow_id=? ORDER BY sequence", (workflow_id,))]
        return dict(metadata, item=self._row(row), path_history=history, events=events, edges=edges,
                    truncated=False, **self._query_checks([self._row(row)], [], registry_only), observed_at=_now())

    @classmethod
    def _query_checks(cls, items, gaps, registry_only):
        if registry_only:
            return dict(gaps=gaps, project_reachability='not_checked')
        return dict(gaps=gaps + cls._reachability(items))

    @classmethod
    def _reachability(cls, items):
        gaps = []
        for item in items:
            if item["lifecycle"] != "active":
                continue
            try:
                if cls._read_identity(item["path"])["node_id"] != item["workflow_id"]:
                    raise RegistryError("定位与身份锚点不一致")
            except (ValueError, OSError) as error:
                gaps.append({"code": "project_unavailable", "workflow_id": item["workflow_id"], "path": item["path"], "message": str(error)})
        return gaps

    def subtree(self, workflow_id, max_depth=MAX_SUBTREE_DEPTH, max_nodes=MAX_SUBTREE_NODES,
                *, page_size=None, cursor=None, registry_only=False):
        paged = page_size is not None
        if paged and (type(page_size) is not int or not 1 <= page_size <= MAX_SUBTREE_NODES):
            raise RegistryError('每页节点数必须在 1 到 100 之间')
        if not paged and cursor is not None:
            raise RegistryError('续查须指定原分页大小')
        if type(max_depth) is not int or max_depth < 0 or (not paged and max_depth > MAX_SUBTREE_DEPTH):
            raise RegistryError('max_depth 必须是非负整数，超过 3 层请显式分页')
        if type(max_nodes) is not int or max_nodes < 1 or (not paged and max_nodes > MAX_SUBTREE_NODES):
            raise RegistryError('max_nodes 必须是正整数，超过 100 项请显式分页')
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            rows = connection.execute("SELECT {} FROM nodes WHERE lifecycle='active'".format(self._NODE_COLUMNS)).fetchall()
            nodes = {row[0]: self._row(row) for row in rows}
            if workflow_id not in nodes:
                raise RegistryError("工作流未登记或已注销")
            adjacency, parents = {}, {}
            for source, target in connection.execute("SELECT source,target FROM edges WHERE kind='contains' ORDER BY source,target"):
                if source in nodes and target in nodes:
                    adjacency.setdefault(source, []).append(target)
                    parents.setdefault(target, []).append(source)
            selected, skipped = select_subtree(workflow_id, adjacency, max_depth, max_nodes)
        selected_set = set(selected)
        offset, next_cursor = 0, None
        if paged:
            # 游标只校验续页范围。它不能替代目录或项目授权。
            scope = hashlib.sha256(_json_bytes([nodes, adjacency])).hexdigest()

            def token(index):
                key = [metadata, scope, workflow_id, max_depth, max_nodes, page_size, index]
                if registry_only:
                    key.append('registry-only')
                return str(index) + '-' + hashlib.sha256(_json_bytes(key)).hexdigest()

            if cursor is not None:
                raw = cursor.partition('-')[0] if isinstance(cursor, str) else ''
                if not raw.isascii() or not raw.isdigit() or len(raw) > 16:
                    raise RegistryError('子树游标无效')
                offset = int(raw)
                if not 0 < offset < len(selected) or offset % page_size or cursor != token(offset):
                    raise RegistryError('子树版本、范围或游标变化，请从首页重新查询')
            keys = selected[offset:offset + page_size]
            if offset + page_size < len(selected):
                next_cursor = token(offset + page_size)
        else:
            keys = selected
        items = [nodes[key] for key in keys]
        edges = [dict(source=parent, target=key, kind='contains') for key in keys
                 for parent in parents.get(key, ()) if parent in selected_set]
        gaps = [dict(code='subtree_truncated', max_depth=max_depth, max_nodes=max_nodes,
                     depth_budget=sum(reason == 'depth_budget' for reason in skipped.values()),
                     node_budget=sum(reason == 'node_budget' for reason in skipped.values()))] if skipped else []
        gaps.extend(dict(code='multiple_parents', workflow_id=key) for key in keys if len(parents.get(key, ())) > 1)
        return dict(metadata, items=items, nodes=items, edges=edges, truncated=bool(skipped),
                    total=len(selected) + len(skipped), selected_count=len(selected), next_cursor=next_cursor,
                    **self._query_checks(items, gaps, registry_only), observed_at=_now())

    # ---------- lifecycle and recovery ----------
    def unregister(self, workflow_id, reason=""):
        now = _now()
        with self._transaction(protect=True) as connection:
            row = connection.execute("SELECT lifecycle FROM nodes WHERE id=?", (workflow_id,)).fetchone()
            if row is None:
                raise RegistryError("工作流尚未登记：{}".format(workflow_id))
            if row[0] == "tombstone":
                return dict(self._meta(connection), status="unchanged", workflow_id=workflow_id)
            self.recovery_points.create(protected=True)
            revision = self._bump(connection)
            connection.execute("UPDATE nodes SET lifecycle='tombstone',reachable=0,updated_at=?,updated_in_revision=?,tombstone_at=?,tombstone_reason=? WHERE id=?",
                               (now, revision, now, reason or None, workflow_id))
            path = connection.execute("SELECT locator FROM nodes WHERE id=?", (workflow_id,)).fetchone()[0]
            connection.execute("INSERT INTO lifecycle_events(workflow_id,event,observed_at,reason,path) VALUES (?,?,?,?,?)",
                               (workflow_id, "unregistered", now, reason, path))
            return dict(self._meta(connection), status="unregistered", workflow_id=workflow_id)

    def doctor(self):
        result = {"status": "ok", "home": str(self.home), "registry_id": None, "revision": None,
                  "warnings": [], "gaps": [], "backups": [], "observed_at": _now(),
                  "checked_layers": [],
                  "omitted_layers": ["project_workflow_records", "work_items",
                                     "historical_evidence_content", "report_date_window"],
                  "conclusion_level": "central_registry_only"}
        try:
            with self._transaction(readonly=True) as connection:
                result.update(self._meta(connection), integrity_check="ok")
                changed = change_months(connection)
                generation = self._database_generation(connection)
                result["checked_layers"].append("central_registry")
                result['gaps'].extend({'code': 'multiple_parents', 'workflow_id': target,
                                       'message': '存在多个父节点，请核对并解除多余关系'}
                                      for target in parent_conflicts(connection))
            result["checked_layers"].append("relations")
            directories = (self.home, self.backups_dir, self.exports_dir, self.quarantine_dir)
            files = [self.config_path, self.database_path, self.lock_path]
            for directory in directories[1:]:
                if directory.is_dir() and not directory.is_symlink():
                    files.extend(p for p in directory.rglob("*") if p.is_file())
            for path in list(directories) + files:
                if path.is_symlink():
                    result["gaps"].append({"code": "symlink", "path": str(path)})
                    continue
                if not path.exists():
                    result["gaps"].append({"code": "missing_path", "path": str(path)})
                    continue
                mode = path.stat().st_mode & 0o777
                expected = 0o700 if path.is_dir() else 0o600
                if mode != expected:
                    result["warnings"].append({"code": "permission", "path": str(path), "mode": oct(mode)})
            result["checked_layers"].append("permissions")
            for path in sorted(self.backups_dir.glob("*.sqlite3")):
                try:
                    with self._backup_reader(path, result["registry_id"]) as connection:
                        backup = dict(self._meta(connection), path=str(path), usable=True)
                        manual = self._database_generation(connection)
                        if manual != 'initial':
                            backup['manual_generation'] = manual
                    result["backups"].append(backup)
                except (ValueError, OSError, sqlite3.Error) as error:
                    result["backups"].append({"path": str(path), "usable": False})
                    result["gaps"].append({"code": "invalid_backup", "path": str(path), "message": str(error)})
            try:
                self.recovery_points.inspect(result, changed)
            except (OSError, ValueError, sqlite3.Error) as error:
                result['gaps'].append(dict(code='backup_catalog_unavailable', message=str(error)))
                result['status'] = 'partial'
                result['omitted_layers'].append('backups')
                return result
            result["checked_layers"].append("backups")
            latest = max((b for b in result['backups'] if b['usable'] and
                          b.get('generation', b.get('manual_generation', 'initial')) == generation),
                         key=lambda b: b['revision'], default=None)
            if generation != result['automatic']['generation']:
                result['automatic'].update(covered=False, latest_revision=None)
                result['gaps'].append(dict(code='generation_mismatch', message=
                    '配置与主库恢复代次不一致，请停写，核对同源备份后用当前版本恢复'))
            elif latest and latest['revision'] < result['revision']:
                result['warnings'].append(dict(
                    code='stale_backup', path=latest['path'], current_revision=result['revision'],
                    backup_revision=latest['revision'], revision_lag=result['revision'] - latest['revision'],
                    message='最新可用备份修订号为 {}，当前登记簿为 {}，恢复前请核对差异。'.format(
                        latest['revision'], result['revision'])))
            if not result["backups"]:
                result["recovery"] = "尚无备份；人工关系、墓碑及历史在中央丢失后不可恢复"
            if result["gaps"] or any(warning.get("code") != "stale_backup" for warning in result["warnings"]):
                result["status"] = "partial"
        except (OSError, ValueError, sqlite3.Error) as error:
            result.update(status="error", registry_id=None, revision=None)
            result['omitted_layers'].extend(layer for layer in ('central_registry', 'relations', 'permissions', 'backups')
                                            if layer not in result['checked_layers'])
            result["gaps"].append({"code": "registry_unavailable", "message": str(error),
                                   "recovery": "锚点仅能补身份/当前路径；中央与项目双丢失且无备份则不可恢复"})
        return result

    @contextlib.contextmanager
    def _backup_reader(self, path, registry_id=None):
        path = _path(path)
        if not path.is_file():
            raise RegistryError("备份文件不存在：{}".format(path))
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, isolation_level=None)
        try:
            connection.execute("BEGIN")
            self._validate_database(connection, registry_id)
            if parent_conflicts(connection):
                raise RegistryError('备份存在多个父节点，拒绝恢复')
            yield connection
        finally:
            connection.close()

    def _destination(self, destination, directory, suffix):
        if destination is None:
            destination = directory / ("registry-{}{}".format(_uuid(), suffix))
        destination = _path(destination)
        protected = {self.database_path, self.config_path, self.lock_path, self.pending_path,
                     Path(str(self.database_path) + "-wal"), Path(str(self.database_path) + "-shm")}
        if destination in protected or os.path.lexists(str(destination)):
            raise RegistryError("输出目标已存在或属于登记簿受保护文件：{}".format(destination))
        _private_directory(destination.parent)
        return destination

    @classmethod
    def _copy_database(cls, source, destination):
        descriptor = os.open(str(destination), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        target = sqlite3.connect(str(destination), isolation_level=None)
        try:
            # 仅新建的独立副本使用独占连接。避免从 WAL 切回 DELETE 时，
            # 部分系统 SQLite 在快照旁遗留 -shm，导致独立恢复点校验失败。
            target.execute("PRAGMA locking_mode=EXCLUSIVE")
            source.backup(target, pages=8, sleep=0.001)
            target.execute("PRAGMA journal_mode=DELETE")
            target.execute("PRAGMA synchronous=FULL")
            metadata = cls._validate_database(target)
        finally:
            target.close()
        with destination.open("rb") as stream:
            os.fsync(stream.fileno())
        _sync_directory(destination.parent)
        return metadata

    def backup(self, destination=None):
        with self._transaction(readonly=True) as source:
            destination = self._destination(destination, self.backups_dir, ".sqlite3")
            metadata = self._copy_database(source, destination)
        return dict(metadata, status="backup_completed", destination=str(destination))

    def restore(self, source):
        source = _path(source)
        if source in (self.database_path, self.config_path, self.pending_path) or (
                source.is_file() and self.database_path.is_file() and os.path.samefile(str(source), str(self.database_path))):
            raise RegistryError("恢复来源不能是当前权威文件")
        # 先验证来源，再创建目录；恢复只能由显式命令触发。
        with self._backup_reader(source) as connection:
            self.recovery_points.verify_restore_source(source, self._meta(connection))
        self._prepare_home()
        with registry_guard(self.database_path, exclusive=True, timeout=self.BUSY_TIMEOUT_MS / 1000):
            config = self._config(require_database=False, allow_pending=True) if self.config_path.exists() else None
            if config is None and self.database_path.exists():
                raise RegistryError("孤儿数据库缺少配置，拒绝猜测恢复身份")
            with self._backup_reader(source, config["registry_id"] if config else None) as connection:
                source_meta = self._meta(connection)
                self.recovery_points.verify_restore_source(source, source_meta)
                current_revision = source_meta["revision"]
                if self.database_path.exists() and not self.pending_path.exists():
                    try:
                        current = self._connect(readonly=False)
                        try:
                            current_revision = max(current_revision, self._meta(current)["revision"])
                        finally:
                            current.close()
                    except (ValueError, OSError, sqlite3.Error) as error:
                        if "locked" in str(error) or "busy" in str(error):
                            raise RegistryError("中央存在其他写入，停止写入后再恢复") from error
                        # 损坏目标仍按原字节留证，不能据此推断原 revision。
                        pass
                if self.pending_path.exists():
                    pending = _read_json(self.pending_path)
                    current_revision = max(current_revision, pending.get("target_revision", current_revision))
                temporary = self.home / (".registry-restore-{}.tmp".format(_uuid()))
                self._copy_database(connection, temporary)
                self.recovery_points.verify_restore_source(source, source_meta)
            generation = _uuid()
            stage = sqlite3.connect(str(temporary), isolation_level=None)
            try:
                stage.execute("PRAGMA locking_mode=EXCLUSIVE")
                stage.execute("PRAGMA journal_mode=WAL")
                stage.execute("PRAGMA synchronous=FULL")
                stage.execute('BEGIN IMMEDIATE')
                stage.execute("UPDATE meta SET revision=?", (current_revision + 1,))
                # 与新修订一起落盘，之后的整库手动快照也能证明来源代次。
                stage.execute('CREATE TABLE IF NOT EXISTS backup_generation ('
                              'singleton INTEGER PRIMARY KEY CHECK(singleton=1), generation TEXT NOT NULL)')
                stage.execute('INSERT OR REPLACE INTO backup_generation VALUES (1, ?)', (generation,))
                record_change_month(stage)
                stage.commit()
                if stage.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0] != 0:
                    raise RegistryError('恢复副本日志未合并，已停止切换')
            finally:
                stage.close()
            quarantine = self.quarantine_dir / _uuid()
            quarantine.mkdir(mode=0o700)
            for path in (self.config_path, self.database_path, Path(str(self.database_path) + "-wal"),
                         Path(str(self.database_path) + "-shm"), self.pending_path):
                if path.is_symlink():
                    raise RegistryError("恢复目标包含符号链接，拒绝覆盖")
                if path.exists():
                    preserved = quarantine / path.name
                    with path.open("rb") as src, os.fdopen(os.open(str(preserved), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as dst:
                        shutil.copyfileobj(src, dst)
                        dst.flush()
                        os.fsync(dst.fileno())
                    if preserved.stat().st_size != path.stat().st_size:
                        raise RegistryError('恢复前现场副本不完整，拒绝切换')
            _sync_directory(quarantine)
            _atomic_json(self.pending_path, {"source": str(source), "registry_id": source_meta["registry_id"],
                                            "target_revision": current_revision + 1, "quarantine": str(quarantine)})
            # 本包全部 SQLite 入口共享维护锁。旧版本/raw SQL 操作需按文档停写。
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(self.database_path) + suffix)
                if sidecar.exists():
                    sidecar.unlink()
            os.replace(str(temporary), str(self.database_path))
            _sync_directory(self.home)
            config = config or {"schema_version": SCHEMA_VERSION, "registry_id": source_meta["registry_id"],
                                "database": "registry.sqlite3", "initialized_at": _now()}
            # 系统 SQLite 的只读连接不能在恢复后的新路径首次创建 WAL 辅助文件。
            # 在维护锁内用可写连接核验落盘的库和修订，失败时保留恢复标记。
            with contextlib.closing(sqlite3.connect(self.database_path.as_uri() + '?mode=rw',
                                                    uri=True, isolation_level=None)) as restored:
                meta = self._validate_database(restored, source_meta['registry_id'])
                if meta['revision'] != current_revision + 1:
                    raise RegistryError('恢复后修订不符，请保留现场核对')
            _atomic_json(self.config_path, dict(config, generation=generation))
            self.pending_path.unlink()
            _sync_directory(self.home)
        self.recovery_points.committed(protected=True)
        return dict(source_meta, status="restored", source=str(source), revision=current_revision + 1,
                        source_revision=source_meta["revision"], protected_target=str(quarantine))

    def export(self, destination=None):
        with self._transaction(readonly=True) as connection:
            metadata = self._meta(connection)
            nodes = [self._row(row) for row in connection.execute("SELECT {} FROM nodes ORDER BY id".format(self._NODE_COLUMNS))]
            edges = [{"source": row[0], "target": row[1], "kind": row[2]} for row in connection.execute("SELECT source,target,kind FROM edges ORDER BY source,target,kind")]
            history = [dict(zip(("workflow_id", "path", "first_seen", "last_seen"), row)) for row in connection.execute("SELECT * FROM path_history ORDER BY workflow_id,path")]
            events = [dict(zip(("sequence", "workflow_id", "event", "observed_at", "reason", "path"), row)) for row in connection.execute("SELECT * FROM lifecycle_events ORDER BY sequence")]
        payload = dict(metadata, schema="aw-global-registry-export/1", exported_at=_now(),
                       nodes=nodes, edges=edges, path_history=history, events=events)
        destination = self._destination(destination, self.exports_dir, ".json")
        _atomic_json(destination, payload, overwrite=False)
        return dict(metadata, status="exported", destination=str(destination))


def result_envelope(command, data=None, status="ok", registry_id=None, revision=None, warnings=None, truncated=False, gaps=None):
    return {"schema": RESULT_SCHEMA, "command": command, "status": status, "registry_id": registry_id,
            "revision": revision, "data": data or {}, "warnings": warnings or [], "truncated": bool(truncated), "gaps": gaps or []}

