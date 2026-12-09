"""路线 C 专项验收；仅操作 pytest 临时目录。"""

import importlib.util
import json
import multiprocessing
import os
import shutil
import signal
import sqlite3
import time
import uuid
from pathlib import Path

import pytest


ROUTE_PATH = Path(__file__).resolve().with_name("route.py")
ROUTE_SPEC = importlib.util.spec_from_file_location("sqlite_route_specialized", ROUTE_PATH)
ROUTE_MODULE = importlib.util.module_from_spec(ROUTE_SPEC)
ROUTE_SPEC.loader.exec_module(ROUTE_MODULE)
Route = ROUTE_MODULE.Route


TIMEOUT = 30


def make_project(route, root, name, workflow_id=None):
    return route.create_project(root / name, workflow_id=workflow_id)


def db_state(path):
    connection = sqlite3.connect(str(path))
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        return {
            "integrity": connection.execute("PRAGMA integrity_check").fetchall(),
            "journal": connection.execute("PRAGMA journal_mode").fetchone()[0],
            "meta": connection.execute("SELECT * FROM meta").fetchall(),
            "workflows": connection.execute("SELECT * FROM workflows ORDER BY workflow_id").fetchall(),
            "edges": connection.execute("SELECT * FROM edges ORDER BY source,target,kind").fetchall(),
        }
    finally:
        connection.close()


def create_worker(control, project, identifier, ready, start, results):
    try:
        route = Route(Path(control))
        route.BUSY_TIMEOUT_MS = 10000
        ready.put(os.getpid())
        if not start.wait(TIMEOUT):
            raise RuntimeError("未收到启动信号")
        result = route.create_project(Path(project), workflow_id=identifier)
        results.put(("ok", result["workflow_id"], result["registry_revision"]))
    except Exception as error:
        results.put(("error", repr(error)))


def run_concurrent(control, projects, identifier=None):
    context = multiprocessing.get_context("spawn")
    ready, results, start = context.Queue(), context.Queue(), context.Event()
    processes = [context.Process(
        target=create_worker,
        args=(str(control), str(project), identifier, ready, start, results),
    ) for project in projects]
    try:
        for process in processes:
            process.start()
        for _ in processes:
            ready.get(timeout=TIMEOUT)
        start.set()
        outcomes = [results.get(timeout=TIMEOUT) for _ in processes]
        for process in processes:
            process.join(timeout=TIMEOUT)
            assert process.exitcode == 0
        assert all(item[0] == "ok" for item in outcomes), outcomes
        return outcomes
    finally:
        start.set()
        for process in processes:
            if process.is_alive():
                process.kill()
            process.join(timeout=5)
        ready.close()
        results.close()
        ready.join_thread()
        results.join_thread()


def kill_worker(control, project, stage, sender):
    route = Route(Path(control))
    original = route._commit

    def probed_commit(connection):
        if stage == "before_commit":
            sender.send({"stage": stage, "pid": os.getpid()})
            signal.pause()
        original(connection)
        if stage == "after_commit":
            sender.send({"stage": stage, "pid": os.getpid()})
            signal.pause()

    route._commit = probed_commit
    route.create_project(Path(project))


def test_initialization_discovery_registration_and_missing_local_identity(tmp_path):
    route = Route(tmp_path / "control")
    root = tmp_path / "projects"
    legacy = root / "legacy"
    (legacy / ".agent-workflow").mkdir(parents=True)
    (legacy / ".agent-workflow" / "keep.txt").write_text("保留")
    empty = route.discover([root])
    assert empty["registry_revision"] == 0
    assert empty["items"][0]["status"] == "legacy_missing_identity"
    assert route.list([root])["items"] == []
    assert not route.registry_path.exists()
    registered = route.register(legacy)
    assert registered["status"] == "registered"
    assert registered["registry_revision"] == 2
    assert (legacy / ".agent-workflow" / "keep.txt").read_text() == "保留"
    repeated = route.register(legacy)
    assert repeated["status"] == "unchanged"
    assert repeated["registry_revision"] == 2
    assert repeated["item"]["updated_in_revision"] == 2


def test_moves_conflicts_path_ownership_and_independent_copy(tmp_path):
    route = Route(tmp_path / "control")
    root = tmp_path / "projects"
    original = route.create_project(root / "old")
    workflow_id = original["workflow_id"]
    shutil.move(str(root / "old"), str(root / "moved"))
    repaired = route.repair(root / "moved")
    assert repaired["repaired"] and repaired["item"]["current_path"] == str((root / "moved").resolve())

    shutil.copytree(str(root / "moved"), str(root / "duplicate"))
    with pytest.raises(ValueError, match="多个活动路径"):
        route.repair(root / "duplicate")
    assert any(gap["code"] == "identity_conflict" for gap in route.list([root])["gaps"])

    other = root / "other"
    route.create_project(other)
    identity_path = route._identity_path(other)
    identity = json.loads(identity_path.read_text())
    identity["workflow_id"] = str(uuid.uuid4())
    identity_path.write_text(json.dumps(identity))
    with pytest.raises(ValueError, match="同一路径"):
        route.register(other)

    shutil.copytree(str(root / "moved"), str(root / "independent"))
    route._identity_path(root / "independent").unlink()
    independent = route.create_project(root / "independent")
    assert independent["workflow_id"] != workflow_id
    assert len(route.list([root])["items"]) == 3


def test_dag_related_cycle_pagination_budgets_and_readonly_bytes(tmp_path):
    route = Route(tmp_path / "control")
    root = tmp_path / "projects"
    ids = {name: make_project(route, root, name)["workflow_id"] for name in "abcd"}
    for source, target in (("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")):
        route.add_edge(ids[source], ids[target], "contains", [root])
    route.add_edge(ids["d"], ids["a"], "related", [root])
    route.add_edge(ids["a"], ids["d"], "related", [root])
    with pytest.raises(ValueError, match="形成环"):
        route.add_edge(ids["d"], ids["a"], "contains", [root])
    with pytest.raises(ValueError, match="自环"):
        route.add_edge(ids["a"], ids["a"], "contains", [root])
    full = route.subtree(ids["a"], [root])
    assert {item["workflow_id"] for item in full["items"]} == set(ids.values())
    assert len(full["edges"]) == 4
    assert all(edge["kind"] == "contains" for edge in full["edges"])
    assert len(route.subtree(ids["a"], [root], max_nodes=2)["items"]) == 2
    shallow = route.subtree(ids["a"], [root], max_depth=1)
    assert ids["d"] not in {item["workflow_id"] for item in shallow["items"]}
    assert shallow["gaps"]

    pages, cursor = [], None
    while True:
        page = route.list([root], limit=2, cursor=cursor)
        pages.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert [item["workflow_id"] for item in pages] == [item["workflow_id"] for item in route.list([root])["items"]]
    first = route.list([root], limit=2)
    make_project(route, root, "e")
    with pytest.raises(ValueError, match="登记簿已变化"):
        route.list([root], limit=2, cursor=first["next_cursor"])

    before = route.registry_path.read_bytes()
    revision = route.list([root])["registry_revision"]
    route.list([root])
    route.subtree(ids["a"], [root])
    route.discover([root])
    assert route.registry_path.read_bytes() == before
    assert route.list([root])["registry_revision"] == revision


def test_unique_foreign_key_wal_and_transaction_rollback(tmp_path):
    route = Route(tmp_path / "control")
    root = tmp_path / "projects"
    one = make_project(route, root, "one")
    two = make_project(route, root, "two")
    route.add_edge(one["workflow_id"], two["workflow_id"], "contains", [root])
    connection = sqlite3.connect(str(route.registry_path))
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO edges VALUES (?,?,'contains')", (one["workflow_id"], str(uuid.uuid4())))
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO edges VALUES (?,?,'contains')", (one["workflow_id"], two["workflow_id"]))
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO workflows VALUES (?,?,?,NULL,'active',1,2)",
                               (str(uuid.uuid4()), str((root / "one").resolve()), "重复路径"))
        connection.execute("CREATE TRIGGER reject_revision BEFORE UPDATE ON meta BEGIN SELECT RAISE(ABORT,'注入提交前故障'); END")
        connection.commit()
    finally:
        connection.close()
    before = db_state(route.registry_path)
    with pytest.raises(ValueError, match="事务失败"):
        route.archive(one["workflow_id"], [root])
    after = db_state(route.registry_path)
    # 测试新增的触发器属于故障装置；业务行与 revision 不得部分落库。
    assert before["workflows"] == after["workflows"] and before["meta"] == after["meta"]


def test_eight_processes_create_distinct_projects_without_lost_updates(tmp_path):
    control, root = tmp_path / "control", tmp_path / "projects"
    run_concurrent(control, [root / "p{}".format(index) for index in range(8)])
    route = Route(control)
    items = route.list([root])["items"]
    assert len(items) == len({item["workflow_id"] for item in items}) == 8
    assert route.list([root])["registry_revision"] == 9


def test_eight_processes_compete_for_same_identity_without_double_identity(tmp_path):
    control, project = tmp_path / "control", tmp_path / "project"
    identifier = str(uuid.uuid4())
    outcomes = run_concurrent(control, [project] * 8, identifier)
    assert {item[1] for item in outcomes} == {identifier}
    route = Route(control)
    assert len(route.list([tmp_path])["items"]) == 1
    assert route.list([tmp_path])["registry_revision"] == 2
    assert json.loads(route._identity_path(project).read_text())["workflow_id"] == identifier


@pytest.mark.parametrize("stage", ("before_commit", "after_commit"))
def test_real_sigkill_at_commit_boundaries_and_safe_recovery(tmp_path, stage):
    control, root = tmp_path / "control", tmp_path / "projects"
    route = Route(control)
    existing = make_project(route, root, "existing")
    before = db_state(route.registry_path)
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=kill_worker, args=(str(control), str(root / "victim"), stage, sender))
    process.start()
    sender.close()
    try:
        marker = receiver.recv()
        assert marker["stage"] == stage and marker["pid"] == process.pid
        os.kill(process.pid, signal.SIGKILL)
        process.join(timeout=TIMEOUT)
        assert process.exitcode == -signal.SIGKILL
        recovered = db_state(route.registry_path)
        if stage == "before_commit":
            assert recovered["workflows"] == before["workflows"]
            assert recovered["meta"] == before["meta"]
        else:
            assert recovered["meta"] != before["meta"]
            assert len(recovered["workflows"]) == 2
        # 不假设 killed 调用的返回值；先重读，再显式幂等重试。
        visible = route.list([root])["items"]
        assert (len(visible) == 2) == (stage == "after_commit")
        retried = route.create_project(root / "victim")
        assert retried["workflow_id"] != existing["workflow_id"]
        assert route.create_project(root / "victim")["status"] == "unchanged"
        assert len(route.list([root])["items"]) == 2
    finally:
        if process.is_alive():
            process.kill()
        process.join(timeout=5)
        receiver.close()


@pytest.mark.parametrize("damage", ("missing", "empty", "corrupt"))
def test_missing_empty_corrupt_authority_is_explicit_and_local_write_survives(tmp_path, damage):
    route = Route(tmp_path / "control")
    root = tmp_path / "projects"
    project = root / "one"
    route.create_project(project)
    if damage == "missing":
        route.registry_path.unlink()
    elif damage == "empty":
        route.registry_path.write_bytes(b"")
    else:
        route.registry_path.write_bytes(b"not a sqlite authority")
    with pytest.raises((ValueError, OSError)):
        route.list([root])
    with pytest.raises((ValueError, OSError)):
        route.create_project(root / "two")
    if damage == "missing":
        assert not route.registry_path.exists()
    route.local_write(project, "中央{}时本地事实仍保存".format(damage))
    assert damage in (project / ".agent-workflow" / "local-facts.jsonl").read_text()


def test_permission_and_lock_conflict_are_explicit_and_retryable(tmp_path):
    route = Route(tmp_path / "control")
    root = tmp_path / "projects"
    project = root / "one"
    route.create_project(project)
    route.registry_path.chmod(0)
    try:
        with pytest.raises((ValueError, OSError)):
            route.list([root])
        route.local_write(project, "权限故障仍写本地")
    finally:
        route.registry_path.chmod(0o600)

    blocker = sqlite3.connect(str(route.registry_path), isolation_level=None)
    try:
        blocker.execute("BEGIN IMMEDIATE")
        route.BUSY_TIMEOUT_MS = 50
        with pytest.raises(ValueError, match="事务失败"):
            route.create_project(root / "locked")
        route.local_write(project, "锁冲突仍写本地")
    finally:
        blocker.rollback()
        blocker.close()
    route.BUSY_TIMEOUT_MS = 5000
    assert route.create_project(root / "locked")["status"] == "registered"
    facts = (project / ".agent-workflow" / "local-facts.jsonl").read_text()
    assert "权限故障" in facts and "锁冲突" in facts


def backup_writer(control, root, ready, start):
    route = Route(Path(control))
    ready.put(os.getpid())
    start.wait(TIMEOUT)
    for index in range(12):
        route.create_project(Path(root) / "online-{:02d}".format(index))


def test_online_backup_restore_preserves_identity_edges_and_revision(tmp_path):
    control, root = tmp_path / "control", tmp_path / "projects"
    route = Route(control)
    one = make_project(route, root, "one")
    two = make_project(route, root, "two")
    route.add_edge(one["workflow_id"], two["workflow_id"], "contains", [root])
    route.add_edge(two["workflow_id"], one["workflow_id"], "related", [root])
    route.archive(two["workflow_id"], [root])

    context = multiprocessing.get_context("spawn")
    ready, start = context.Queue(), context.Event()
    process = context.Process(target=backup_writer, args=(str(control), str(root), ready, start))
    process.start()
    try:
        ready.get(timeout=TIMEOUT)
        start.set()
        destination = tmp_path / "backup" / "registry.backup"
        result = route.backup(destination, [root])
        backed_up = db_state(destination)
        assert backed_up["integrity"] == [("ok",)]
        assert backed_up["meta"][0][-1] == result["registry_revision"]
        process.join(timeout=TIMEOUT)
        assert process.exitcode == 0

        restored_control = tmp_path / "restored-control"
        restored_control.mkdir()
        restored_path = restored_control / "registry.sqlite"
        shutil.copyfile(str(destination), str(restored_path))
        restored = db_state(restored_path)
        assert restored == backed_up
        restored_route = Route(restored_control)
        assert restored_route.list([root])["registry_revision"] == result["registry_revision"]
        assert {item["workflow_id"] for item in restored_route.list([root])["items"]} == {
            item[0] for item in backed_up["workflows"]
        }
        assert len(restored_route.subtree(one["workflow_id"], [root])["items"]) == 2
        assert backed_up["meta"][0][-1] < route.list([root])["registry_revision"]
    finally:
        start.set()
        if process.is_alive():
            process.kill()
        process.join(timeout=5)
        ready.close()
        ready.join_thread()


def test_one_hundred_projects_and_repeated_queries(tmp_path):
    route = Route(tmp_path / "control")
    root = tmp_path / "projects"
    started = time.perf_counter()
    ids = [route.create_project(root / "p{:03d}".format(index))["workflow_id"] for index in range(100)]
    build_seconds = time.perf_counter() - started
    list_times, subtree_times = [], []
    for _ in range(10):
        started = time.perf_counter()
        result = route.list([root], limit=100)
        list_times.append(time.perf_counter() - started)
        assert len(result["items"]) == 100
        started = time.perf_counter()
        assert len(route.subtree(ids[0], [root])["items"]) == 1
        subtree_times.append(time.perf_counter() - started)
    print("ROUTE_C_100_PROJECTS=" + json.dumps({
        "build_seconds": build_seconds,
        "list_mean_seconds": sum(list_times) / len(list_times),
        "subtree_mean_seconds": sum(subtree_times) / len(subtree_times),
        "registry_bytes": route.registry_path.stat().st_size,
        "queries": 20,
    }, sort_keys=True))
