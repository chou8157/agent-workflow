"""JSON 路线真实文件、进程和故障注入验证；只使用 pytest 临时目录。"""

import fcntl
import json
import multiprocessing
import os
import shutil
import signal
import stat
import sys
import time
import uuid
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import route as route_module
from route import CommitUncertainError, RevisionConflict, Route

CONTEXT = multiprocessing.get_context("spawn")


def identity(project):
    return json.loads((project / ".agent-workflow" / "registry-identity.json").read_text(encoding="utf-8"))


def create(route, root, name):
    return route.create_project(root / name)


def _create_worker(control, project, start, results):
    try:
        if not start.wait(20):
            raise TimeoutError("未收到开始信号")
        result = Route(control).create_project(Path(project))
        results.put({"status": "ok", "workflow_id": result["workflow_id"], "revision": result["registry_revision"]})
    except Exception as exc:
        results.put({"status": "error", "error": repr(exc)})


def _hold_lock(path, ready, release):
    descriptor = os.open(str(path), os.O_RDWR)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        ready.set()
        release.wait(20)
    finally:
        os.close(descriptor)


def _crash_worker(control, source, target, stage, connection):
    real_replace = route_module.os.replace
    registry_path = str(Path(control) / "registry.json")

    def parked_replace(source_path, destination_path):
        if str(destination_path) == registry_path and stage == "before_replace":
            connection.send({"stage": stage, "pid": os.getpid()})
            signal.pause()
        real_replace(source_path, destination_path)
        if str(destination_path) == registry_path and stage == "after_replace":
            connection.send({"stage": stage, "pid": os.getpid()})
            signal.pause()

    route_module.os.replace = parked_replace
    Route(control).add_edge(source, target, "contains", [])


def _run_processes(processes):
    for process in processes:
        process.start()
    return processes


def _join_processes(processes, timeout=20):
    for process in processes:
        process.join(timeout)
        assert not process.is_alive(), "子进程未及时退出"
        assert process.exitcode == 0, "子进程异常退出：%s" % process.exitcode


def test_initialize_idempotence_discovery_and_explicit_registration(tmp_path):
    route = Route(tmp_path / "control")
    project = tmp_path / "projects" / "new"
    first = create(route, tmp_path / "projects", "new")
    original_identity = identity(project)
    registry_before = route.registry_path.read_bytes()
    second = route.create_project(project)
    assert second["workflow_id"] == first["workflow_id"]
    assert second["registry_revision"] == first["registry_revision"]
    assert identity(project) == original_identity
    assert route.registry_path.read_bytes() == registry_before

    legacy = tmp_path / "projects" / "legacy"
    (legacy / ".agent-workflow").mkdir(parents=True)
    old_bytes = route.registry_path.read_bytes()
    discovered = route.discover([tmp_path / "projects"])
    candidate = next(item for item in discovered["candidates"] if item["path"] == str(legacy))
    assert candidate["status"] == "needs_identity"
    assert not (legacy / ".agent-workflow" / "registry-identity.json").exists()
    assert route.registry_path.read_bytes() == old_bytes
    registered = route.register(legacy)
    assert registered["identity_created"] is True
    assert identity(legacy)["workflow_id"] == registered["workflow_id"]
    assert route.discover([tmp_path / "projects"])["candidates"][-1]["status"] in {"registered", "unregistered"}


def test_relocation_external_move_duplicate_identity_path_conflict_and_new_copy(tmp_path):
    route, roots = Route(tmp_path / "control"), [tmp_path / "projects"]
    original = create(route, roots[0], "original")
    moved = roots[0] / "moved"
    os.rename(str(roots[0] / "original"), str(moved))
    repaired = route.repair(moved, roots)
    assert repaired["path"] == str(moved)
    assert repaired["workflow_id"] == original["workflow_id"]

    external = roots[0] / "external"
    shutil.move(str(moved), str(external))
    assert route.repair(external, roots)["path"] == str(external)

    duplicate = roots[0] / "duplicate"
    shutil.copytree(str(external), str(duplicate))
    with pytest.raises(ValueError, match="多个活动路径"):
        route.repair(duplicate, roots)
    gaps = route.list(roots)["gaps"]
    assert "duplicate_identity" in {gap["code"] for gap in gaps}

    duplicate_identity = identity(duplicate)
    duplicate_identity["workflow_id"] = str(uuid.uuid4())
    (duplicate / ".agent-workflow" / "registry-identity.json").write_text(
        json.dumps(duplicate_identity), encoding="utf-8"
    )
    independent = route.register(duplicate)
    assert independent["workflow_id"] != original["workflow_id"]
    assert len(route.list([])["items"]) == 2

    changed = identity(external)
    changed["workflow_id"] = str(uuid.uuid4())
    (external / ".agent-workflow" / "registry-identity.json").write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="其他身份"):
        route.register(external)
    assert "path_identity_conflict" in {gap["code"] for gap in route.list(roots)["gaps"]}


def test_multi_parent_dag_related_cycle_pagination_budgets_and_read_only(tmp_path):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    nodes = {name: create(route, root, name) for name in ["a", "b", "c", "d", "e"]}
    for source, target in [("a", "b"), ("a", "c"), ("b", "d"), ("c", "d"), ("d", "e")]:
        route.add_edge(nodes[source]["workflow_id"], nodes[target]["workflow_id"], "contains", [root])
    with pytest.raises(ValueError, match="形成环"):
        route.add_edge(nodes["e"]["workflow_id"], nodes["a"]["workflow_id"], "contains", [root])
    with pytest.raises(ValueError, match="自环"):
        route.add_edge(nodes["a"]["workflow_id"], nodes["a"]["workflow_id"], "contains", [root])
    route.add_edge(nodes["a"]["workflow_id"], nodes["b"]["workflow_id"], "related", [root])
    route.add_edge(nodes["b"]["workflow_id"], nodes["a"]["workflow_id"], "related", [root])

    before = (route.registry_path.read_bytes(), route.registry_path.stat().st_mtime_ns)
    tree = route.subtree(nodes["a"]["workflow_id"], [root])
    assert len(tree["nodes"]) == 5
    assert len(tree["edges"]) == 5
    assert {node["workflow_id"] for node in tree["nodes"]} == {node["workflow_id"] for node in nodes.values()}
    assert route.registry_path.read_bytes() == before[0]
    assert route.registry_path.stat().st_mtime_ns == before[1]

    depth_limited = route.subtree(nodes["a"]["workflow_id"], [root], max_depth=1)
    assert len(depth_limited["nodes"]) == 3
    assert depth_limited["truncated"] is True
    node_limited = route.subtree(nodes["a"]["workflow_id"], [root], max_nodes=2)
    assert len(node_limited["nodes"]) == 2
    assert node_limited["truncated"] is True

    pages, cursor = [], None
    while True:
        result = route.list([root], limit=2, cursor=cursor)
        pages.extend(item["workflow_id"] for item in result["items"])
        cursor = result["next_cursor"]
        if cursor is None:
            break
    assert pages == sorted(node["workflow_id"] for node in nodes.values())
    assert len(pages) == len(set(pages)) == 5
    first = route.list([], limit=2)
    route.create_project(root / "f")
    with pytest.raises(ValueError, match="重新查询"):
        route.list([], limit=2, cursor=first["next_cursor"])
    with pytest.raises(ValueError):
        route.list([], limit=101)


def test_eight_real_processes_create_without_lost_registrations(tmp_path):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    create(route, root, "seed")
    start, results = CONTEXT.Event(), CONTEXT.Queue()
    processes = [CONTEXT.Process(target=_create_worker, args=(str(route.control_dir), str(root / ("p%d" % index)), start, results))
                 for index in range(8)]
    try:
        _run_processes(processes)
        start.set()
        outcomes = [results.get(timeout=30) for _ in processes]
        _join_processes(processes)
        assert all(item["status"] == "ok" for item in outcomes), outcomes
        listed = route.list([])
        assert len(listed["items"]) == 9
        assert listed["registry_revision"] == 10
        assert len({item["workflow_id"] for item in listed["items"]}) == 9
    finally:
        start.set()
        for process in processes:
            if process.is_alive():
                process.kill()
            process.join(5)
        results.close()
        results.join_thread()


def test_same_project_and_same_explicit_identity_competition(tmp_path):
    route = Route(tmp_path / "control")
    project = tmp_path / "same"
    start, results = CONTEXT.Event(), CONTEXT.Queue()
    processes = [CONTEXT.Process(target=_create_worker, args=(str(route.control_dir), str(project), start, results))
                 for _ in range(6)]
    try:
        _run_processes(processes)
        start.set()
        outcomes = [results.get(timeout=30) for _ in processes]
        _join_processes(processes)
        assert all(item["status"] == "ok" for item in outcomes), outcomes
        assert len({item["workflow_id"] for item in outcomes}) == 1
        assert len(route.list([])["items"]) == 1
        assert identity(project)["workflow_id"] == outcomes[0]["workflow_id"]
    finally:
        start.set()
        for process in processes:
            if process.is_alive():
                process.kill()
            process.join(5)
        results.close()
        results.join_thread()

    shared_id = str(uuid.uuid4())
    route.create_project(tmp_path / "one", workflow_id=shared_id)
    with pytest.raises(ValueError, match="多个活动路径"):
        route.create_project(tmp_path / "two", workflow_id=shared_id)
    assert not (tmp_path / "two" / ".agent-workflow" / "registry-identity.json").exists()


@pytest.mark.parametrize("stage", ["before_replace", "after_replace"])
def test_real_sigkill_around_atomic_replace(tmp_path, stage):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    source, target = create(route, root, "source"), create(route, root, "target")
    old_bytes = route.registry_path.read_bytes()
    old_revision = route.list([])["registry_revision"]
    receiver, sender = CONTEXT.Pipe(duplex=False)
    process = CONTEXT.Process(target=_crash_worker, args=(
        str(route.control_dir), source["workflow_id"], target["workflow_id"], stage, sender
    ))
    process.start()
    sender.close()
    try:
        assert receiver.poll(20), "子进程未到达断点"
        assert receiver.recv()["stage"] == stage
        os.kill(process.pid, signal.SIGKILL)
        process.join(10)
        assert process.exitcode == -signal.SIGKILL
    finally:
        if process.is_alive():
            process.kill()
        process.join(5)
        receiver.close()
    if stage == "before_replace":
        assert route.registry_path.read_bytes() == old_bytes
        assert route.list([])["registry_revision"] == old_revision
    else:
        assert route.registry_path.read_bytes() != old_bytes
        current = route.list([])
        assert current["registry_revision"] == old_revision + 1
        assert route.subtree(source["workflow_id"], [])["edges"]
    committed = route.add_edge(source["workflow_id"], target["workflow_id"], "contains", [])
    assert committed["registry_revision"] == old_revision + 1
    assert len(route.subtree(source["workflow_id"], [])["edges"]) == 1


@pytest.mark.parametrize("failure", ["file_fsync", "replace"])
def test_fsync_and_replace_failure_keep_old_authority(tmp_path, monkeypatch, failure):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    source, target = create(route, root, "source"), create(route, root, "target")
    original = route.registry_path.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("模拟替换前持久化故障")

    if failure == "replace":
        monkeypatch.setattr(route_module.os, "replace", fail)
    else:
        monkeypatch.setattr(route_module.os, "fsync", fail)
    with pytest.raises(OSError, match="模拟替换前"):
        route.add_edge(source["workflow_id"], target["workflow_id"], "contains", [])
    assert route.registry_path.read_bytes() == original
    assert list(route.control_dir.glob(".registry.json.*.tmp")) == []
    assert route.list([])["registry_revision"] == 3


def test_directory_fsync_failure_is_uncertain_and_requires_reread(tmp_path, monkeypatch):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    source, target = create(route, root, "source"), create(route, root, "target")
    real_fsync = os.fsync

    def fail_directory(descriptor):
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError("模拟目录 fsync 故障")
        real_fsync(descriptor)

    monkeypatch.setattr(route_module.os, "fsync", fail_directory)
    with pytest.raises(CommitUncertainError, match="必须重读"):
        route.add_edge(source["workflow_id"], target["workflow_id"], "contains", [])
    monkeypatch.setattr(route_module.os, "fsync", real_fsync)
    current = route.list([])
    assert current["registry_revision"] == 4
    assert len(route.subtree(source["workflow_id"], [])["edges"]) == 1


def test_cas_retry_re_reads_and_commits_once(tmp_path, monkeypatch):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    source, target = create(route, root, "source"), create(route, root, "target")
    original = route._atomic_replace
    calls = []

    def retry_once(value, expected_revision):
        calls.append(expected_revision)
        if len(calls) == 1:
            raise RevisionConflict("模拟 CAS 竞争")
        return original(value, expected_revision)

    monkeypatch.setattr(route, "_atomic_replace", retry_once)
    result = route.add_edge(source["workflow_id"], target["workflow_id"], "contains", [])
    assert calls == [3, 3]
    assert result["registry_revision"] == 4
    assert len(route.subtree(source["workflow_id"], [])["edges"]) == 1


@pytest.mark.parametrize("damage", ["missing", "empty", "corrupt", "invalid_schema"])
def test_missing_or_damaged_registry_never_silently_rebuilt_and_local_autonomy(tmp_path, damage):
    route, project = Route(tmp_path / "control"), tmp_path / "project"
    created = route.create_project(project)
    route.local_write(project, "故障前")
    if damage == "missing":
        route.registry_path.unlink()
    elif damage == "empty":
        route.registry_path.write_bytes(b"")
    elif damage == "corrupt":
        route.registry_path.write_bytes(b"{not-json")
    else:
        route.registry_path.write_text(json.dumps({"schema_version": 1}), encoding="utf-8")
    damaged_bytes = route.registry_path.read_bytes() if route.registry_path.exists() else None
    with pytest.raises((ValueError, OSError)):
        route.list([])
    with pytest.raises((ValueError, OSError)):
        route.create_project(tmp_path / "other")
    assert (route.registry_path.read_bytes() if route.registry_path.exists() else None) == damaged_bytes
    route.local_write(project, "中央不可用时仍写入")
    lines = (project / ".agent-workflow" / "local-facts.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["text"] for line in lines] == ["故障前", "中央不可用时仍写入"]
    assert identity(project)["workflow_id"] == created["workflow_id"]


def test_real_lock_conflict_and_local_write_autonomy(tmp_path):
    route, project = Route(tmp_path / "control", lock_timeout=0.1), tmp_path / "project"
    route.create_project(project)
    ready, release = CONTEXT.Event(), CONTEXT.Event()
    process = CONTEXT.Process(target=_hold_lock, args=(str(route.lock_path), ready, release))
    process.start()
    try:
        assert ready.wait(10)
        with pytest.raises(TimeoutError):
            route.list([])
        route.local_write(project, "锁冲突不影响本地事实")
        assert json.loads((project / ".agent-workflow" / "local-facts.jsonl").read_text(encoding="utf-8"))["text"] == "锁冲突不影响本地事实"
    finally:
        release.set()
        process.join(10)
        if process.is_alive():
            process.kill()
        process.join(5)
    assert process.exitcode == 0
    assert len(route.list([])["items"]) == 1


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root 不受普通文件权限位约束")
def test_real_permission_failure_and_local_write_autonomy(tmp_path):
    route, project = Route(tmp_path / "control"), tmp_path / "project"
    route.create_project(project)
    original_mode = route.registry_path.stat().st_mode
    route.registry_path.chmod(0)
    try:
        with pytest.raises(OSError):
            route.list([])
        route.local_write(project, "权限故障本地可写")
        assert (project / ".agent-workflow" / "local-facts.jsonl").exists()
    finally:
        route.registry_path.chmod(original_mode)
    assert len(route.list([])["items"]) == 1


def test_backup_restore_preserves_identity_edges_revision_and_explicit_replace(tmp_path):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    source, target = create(route, root, "source"), create(route, root, "target")
    route.add_edge(source["workflow_id"], target["workflow_id"], "contains", [])
    route.archive(target["workflow_id"], [])
    original = json.loads(route.registry_path.read_text(encoding="utf-8"))
    backup = route.backup(tmp_path / "backup.json", [])
    assert backup["registry_revision"] == original["revision"]

    restored = Route(tmp_path / "restored")
    result = restored.restore(tmp_path / "backup.json")
    assert result["registry_revision"] == original["revision"]
    assert json.loads(restored.registry_path.read_text(encoding="utf-8")) == original
    assert restored.list([])["items"] == route.list([])["items"]
    assert restored.subtree(source["workflow_id"], [])["edges"] == route.subtree(source["workflow_id"], [])["edges"]
    with pytest.raises(FileExistsError):
        restored.restore(tmp_path / "backup.json")
    restored.registry_path.write_bytes(b"corrupt")
    restored.restore(tmp_path / "backup.json", replace=True)
    assert json.loads(restored.registry_path.read_text(encoding="utf-8")) == original

    artifact = json.loads((tmp_path / "backup.json").read_text(encoding="utf-8"))
    artifact["registry"]["projects"][0]["display_name"] = "被篡改"
    (tmp_path / "backup.json").write_text(json.dumps(artifact), encoding="utf-8")
    with pytest.raises(ValueError, match="摘要"):
        Route(tmp_path / "other").restore(tmp_path / "backup.json")


def test_archive_and_unreachable_gap_are_idempotent_and_read_only(tmp_path):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    project = route.create_project(root / "gone")
    first = route.archive(project["workflow_id"], [])
    revision = first["registry_revision"]
    assert route.archive(project["workflow_id"], [])["registry_revision"] == revision
    shutil.rmtree(root / "gone")
    before = route.registry_path.read_bytes()
    result = route.list([root])
    assert {gap["code"] for gap in result["gaps"]} == {"unreachable"}
    assert result["items"][0]["lifecycle"] == "archived"
    assert route.registry_path.read_bytes() == before


def test_one_hundred_projects_build_and_repeated_queries(tmp_path):
    route, root = Route(tmp_path / "control"), tmp_path / "projects"
    started = time.perf_counter()
    for index in range(100):
        route.create_project(root / ("project-%03d" % index))
    build_seconds = time.perf_counter() - started
    query_started = time.perf_counter()
    for _ in range(10):
        result = route.list([root], limit=100)
        assert len(result["items"]) == 100
        assert result["next_cursor"] is None
        assert result["gaps"] == []
    query_seconds = time.perf_counter() - query_started
    metrics = {
        "projects": 100,
        "build_seconds": round(build_seconds, 6),
        "ten_query_seconds": round(query_seconds, 6),
        "registry_bytes": route.registry_path.stat().st_size,
        "registry_revision": result["registry_revision"],
    }
    print("JSON_ROUTE_100 " + json.dumps(metrics, ensure_ascii=False, sort_keys=True))
    assert result["registry_revision"] == 101
