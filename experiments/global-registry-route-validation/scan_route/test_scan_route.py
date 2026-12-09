"""扫描路线的真实文件系统与多进程验证；只使用 pytest 临时目录。"""

import fcntl
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("scan_route_impl", str(HERE / "route.py"))
IMPL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(IMPL)
Route = IMPL.Route


def make_project(route, root, name, workflow_id=None):
    return route.create_project(root / name, workflow_id=workflow_id)


def identity_path(project):
    return project / ".agent-workflow" / "registry-identity.json"


def read_identity(project):
    return json.loads(identity_path(project).read_text(encoding="utf-8"))


def write_identity(project, identity):
    identity_path(project).write_text(
        json.dumps(identity, ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )


def tree_snapshot(root):
    snapshot = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            stat = path.stat()
            snapshot[str(path.relative_to(root))] = (
                path.read_bytes(), stat.st_mtime_ns, stat.st_size
            )
    return snapshot


def test_initialize_reinitialize_discover_and_explicit_register(tmp_path):
    route = Route(tmp_path / "control-must-not-exist")
    roots = [tmp_path / "projects"]
    created = make_project(route, roots[0], "new")
    original_bytes = identity_path(roots[0] / "new").read_bytes()

    repeated = route.create_project(roots[0] / "new", workflow_id=created["workflow_id"])
    assert repeated["status"] == "existing"
    assert repeated["workflow_id"] == created["workflow_id"]
    assert identity_path(roots[0] / "new").read_bytes() == original_bytes

    legacy = roots[0] / "legacy"
    (legacy / ".agent-workflow").mkdir(parents=True)
    (legacy / ".agent-workflow" / "local-facts.jsonl").write_text(
        '{"text":"旧事实"}\n', encoding="utf-8"
    )
    discovered = route.discover(roots)
    assert created["workflow_id"] in {item["workflow_id"] for item in discovered["items"]}
    assert any(item["path"] == str(legacy) and item["workflow_id"] is None
               for item in discovered["items"])
    assert discovered["candidates"] == [
        {"path": str(legacy), "status": "missing_identity"}
    ]
    assert (legacy / ".agent-workflow" / "registry-identity.json").exists() is False

    registered = route.register(legacy)
    assert registered["status"] == "registered"
    assert uuid.UUID(registered["workflow_id"])
    assert (legacy / ".agent-workflow" / "local-facts.jsonl").read_text(encoding="utf-8") == (
        '{"text":"旧事实"}\n'
    )
    assert len(route.list(roots)["items"]) == 2
    assert not route.control_dir.exists()


@pytest.mark.parametrize("method", ["normal", "external"])
def test_move_is_observed_without_rewriting_identity(tmp_path, method):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    old = roots[0] / "before"
    created = route.create_project(old)
    original = identity_path(old).read_bytes()
    moved = roots[0] / "after"

    # 两种迁址都只由文件系统移动完成，路线没有中央位置字段可更新。
    if method == "normal":
        shutil.move(str(old), str(moved))
    else:
        os.rename(str(old), str(moved))

    repaired = route.repair(moved)
    assert repaired["status"] == "current"
    assert repaired["changed"] is False
    assert repaired["workflow_id"] == created["workflow_id"]
    assert identity_path(moved).read_bytes() == original
    result = route.list(roots)
    assert [(item["workflow_id"], item["path"]) for item in result["items"]] == [
        (created["workflow_id"], str(moved))
    ]
    assert route.repair(moved)["workflow_id"] == created["workflow_id"]


def test_duplicate_identity_is_a_conflict_not_an_arbitrary_choice(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    first = make_project(route, roots[0], "first")
    original = roots[0] / "first"
    copied = roots[0] / "copied"
    shutil.copytree(str(original), str(copied))

    discovered = route.discover(roots)
    conflict = next(gap for gap in discovered["gaps"] if gap["code"] == "duplicate_workflow_id")
    assert conflict["workflow_id"] == first["workflow_id"]
    assert conflict["paths"] == sorted([str(original), str(copied)])
    assert discovered["items"] == []
    assert route.list(roots)["items"] == []
    with pytest.raises(ValueError, match="多个路径"):
        route.repair(original)
    with pytest.raises(ValueError, match="冲突"):
        route.archive(first["workflow_id"], roots)


def test_same_path_cannot_change_identity_and_independent_copy_gets_new_id(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    original = make_project(route, roots[0], "project")
    project = roots[0] / "project"
    before = identity_path(project).read_bytes()
    with pytest.raises(ValueError, match="拒绝改变"):
        route.create_project(project, workflow_id=str(uuid.uuid4()))
    assert identity_path(project).read_bytes() == before

    independent = roots[0] / "independent"
    independent.mkdir()
    shutil.copytree(str(project / ".agent-workflow"), str(independent / ".agent-workflow"))
    # 独立副本必须去掉继承身份后显式新建，不能由扫描器擅自换 ID。
    identity_path(independent).unlink()
    copied = route.create_project(independent)
    assert copied["workflow_id"] != original["workflow_id"]
    assert read_identity(project)["workflow_id"] == original["workflow_id"]
    assert len(route.list(roots)["items"]) == 2


def test_multi_parent_dag_related_cycle_and_contains_cycle_rejection(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    ids = {name: make_project(route, roots[0], name)["workflow_id"] for name in (
        "root", "left", "right", "leaf"
    )}
    for source, target in (("root", "left"), ("root", "right"),
                           ("left", "leaf"), ("right", "leaf")):
        assert route.add_edge(ids[source], ids[target], "contains", roots)["status"] == "created"
    assert route.add_edge(ids["left"], ids["leaf"], "contains", roots)["status"] == "existing"
    related = route.add_edge(ids["leaf"], ids["root"], "related", roots)
    assert related["status"] == "created"
    related_self = route.add_edge(ids["leaf"], ids["leaf"], "related", roots)
    assert related_self["status"] == "created"

    with pytest.raises(ValueError, match="形成环"):
        route.add_edge(ids["leaf"], ids["root"], "contains", roots)
    with pytest.raises(ValueError, match="自环"):
        route.add_edge(ids["root"], ids["root"], "contains", roots)

    subtree = route.subtree(ids["root"], roots)
    assert {node["workflow_id"] for node in subtree["nodes"]} == set(ids.values())
    assert len(subtree["nodes"]) == 4
    assert len(subtree["edges"]) == 4
    assert {edge["kind"] for edge in subtree["edges"]} == {"contains"}


def test_reader_visited_defends_against_manually_injected_cycle(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    first = make_project(route, roots[0], "a")
    second = make_project(route, roots[0], "b")
    a = read_identity(roots[0] / "a")
    b = read_identity(roots[0] / "b")
    a["out_edges"] = [{"target_id": second["workflow_id"], "kind": "contains"}]
    b["out_edges"] = [{"target_id": first["workflow_id"], "kind": "contains"}]
    write_identity(roots[0] / "a", a)
    write_identity(roots[0] / "b", b)

    result = route.subtree(first["workflow_id"], roots, max_depth=10)
    assert len(result["nodes"]) == 2
    assert len(result["edges"]) == 2


def test_pagination_is_stable_and_stale_cursor_is_rejected(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    expected = sorted(make_project(route, roots[0], "p{:02d}".format(index))["workflow_id"]
                      for index in range(7))
    pages = []
    cursor = None
    revisions = []
    while True:
        page = route.list(roots, limit=3, cursor=cursor)
        pages.extend(item["workflow_id"] for item in page["items"])
        revisions.append(page["registry_revision"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert pages == expected
    assert len(set(revisions)) == 1

    stale = route.list(roots, limit=3)["next_cursor"]
    make_project(route, roots[0], "new")
    with pytest.raises(ValueError, match="视图已经变化"):
        route.list(roots, limit=3, cursor=stale)
    with pytest.raises(ValueError):
        route.list(roots, limit=101)


def test_subtree_depth_and_node_budgets(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    projects = [make_project(route, roots[0], "n{}".format(index))["workflow_id"]
                for index in range(5)]
    for source, target in zip(projects, projects[1:]):
        route.add_edge(source, target, "contains", roots)

    depth = route.subtree(projects[0], roots, max_depth=2)
    assert len(depth["nodes"]) == 3
    assert depth["truncated"] is True
    assert any(gap["code"] == "depth_limit" for gap in depth["gaps"])
    nodes = route.subtree(projects[0], roots, max_nodes=2)
    assert len(nodes["nodes"]) == 2
    assert nodes["truncated"] is True
    assert any(gap["code"] == "node_limit" for gap in nodes["gaps"])


def test_discover_list_and_subtree_do_not_write_any_files(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    first = make_project(route, roots[0], "a")
    second = make_project(route, roots[0], "b")
    route.add_edge(first["workflow_id"], second["workflow_id"], "contains", roots)
    route.local_write(roots[0] / "a", "保留本地事实")
    before = tree_snapshot(tmp_path)

    route.discover(roots)
    first_page = route.list(roots, limit=1)
    route.list(roots, limit=1, cursor=first_page["next_cursor"])
    route.subtree(first["workflow_id"], roots)

    assert tree_snapshot(tmp_path) == before
    assert not route.control_dir.exists()


def test_corrupt_and_empty_identity_create_partial_gaps_and_local_autonomy(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    good = make_project(route, roots[0], "good")
    corrupt = roots[0] / "corrupt"
    empty = roots[0] / "empty"
    (corrupt / ".agent-workflow").mkdir(parents=True)
    (empty / ".agent-workflow").mkdir(parents=True)
    identity_path(corrupt).write_text("{broken", encoding="utf-8")
    identity_path(empty).write_bytes(b"")

    result = route.list(roots)
    assert [item["workflow_id"] for item in result["items"]] == [good["workflow_id"]]
    invalid_paths = {gap["path"] for gap in result["gaps"] if gap["code"] == "invalid_identity"}
    assert invalid_paths == {str(corrupt), str(empty)}
    assert identity_path(corrupt).read_text(encoding="utf-8") == "{broken"
    assert identity_path(empty).read_bytes() == b""

    route.local_write(corrupt, "损坏身份时仍能写")
    route.local_write(corrupt, "第二条")
    lines = (corrupt / ".agent-workflow" / "local-facts.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    assert [json.loads(line)["text"] for line in lines] == ["损坏身份时仍能写", "第二条"]
    with pytest.raises(ValueError):
        route.register(corrupt)
    assert identity_path(corrupt).read_text(encoding="utf-8") == "{broken"


def test_identity_read_oserror_is_explicit_and_does_not_block_local_write(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    project = roots[0] / "bad"
    identity_path(project).mkdir(parents=True)

    result = route.discover(roots)
    assert result["items"] == []
    assert any(gap["code"] == "invalid_identity" for gap in result["gaps"])
    route.local_write(project, "身份不可读但本地事实可写")
    assert json.loads((project / ".agent-workflow" / "local-facts.jsonl").read_text(
        encoding="utf-8"
    ))["text"] == "身份不可读但本地事实可写"
    with pytest.raises(OSError):
        route.repair(project)


def test_real_lock_conflict_is_reported_and_local_write_still_works(tmp_path):
    route = Route(tmp_path / "control")
    project = tmp_path / "locked"
    workflow = project / ".agent-workflow"
    workflow.mkdir(parents=True)
    lock_path = workflow / "registry-identity.lock"
    with lock_path.open("a+b") as held:
        fcntl.flock(held.fileno(), fcntl.LOCK_EX)
        route.lock_timeout = 0.05
        with pytest.raises(TimeoutError, match="锁被占用"):
            route.create_project(project)
        route.local_write(project, "锁冲突时本地写入")
        fcntl.flock(held.fileno(), fcntl.LOCK_UN)
    assert not identity_path(project).exists()
    assert (workflow / "local-facts.jsonl").exists()


CREATE_WORKER = r'''
import json
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from route import Route
requested = sys.argv[4] or None
result = Route(Path(sys.argv[2])).create_project(Path(sys.argv[3]), workflow_id=requested)
print(json.dumps({"workflow_id": result["workflow_id"], "status": result["status"]}))
'''


def run_create_workers(scan_dir, control, projects, workflow_ids=None):
    processes = []
    for index, project in enumerate(projects):
        requested = workflow_ids[index] if workflow_ids else ""
        processes.append(subprocess.Popen([
            sys.executable, "-c", CREATE_WORKER,
            str(scan_dir), str(control), str(project), requested,
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
    results = []
    for process in processes:
        stdout, stderr = process.communicate(timeout=20)
        assert process.returncode == 0, stderr
        results.append(json.loads(stdout))
    return results


def test_eight_real_processes_create_different_projects_without_loss(tmp_path):
    roots = [tmp_path / "roots"]
    projects = [roots[0] / "p{}".format(index) for index in range(8)]
    results = run_create_workers(HERE, tmp_path / "control", projects)
    ids = [result["workflow_id"] for result in results]
    assert len(set(ids)) == 8
    route = Route(tmp_path / "control")
    assert {item["workflow_id"] for item in route.list(roots)["items"]} == set(ids)
    assert not route.control_dir.exists()


def test_eight_real_processes_racing_one_project_keep_one_identity(tmp_path):
    project = tmp_path / "roots" / "same"
    results = run_create_workers(HERE, tmp_path / "control", [project] * 8)
    ids = {result["workflow_id"] for result in results}
    assert len(ids) == 1
    assert read_identity(project)["workflow_id"] == next(iter(ids))
    assert {result["status"] for result in results} <= {"created", "existing"}


KILL_WORKER = r'''
import os
import signal
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import route
original = route._atomic_write_json
phase = sys.argv[6]
marker = Path(sys.argv[7])
def injected(path, payload, overwrite=True):
    should_pause = Path(path).name == route.IDENTITY_NAME and payload.get("out_edges")
    if should_pause and phase == "after":
        result = original(path, payload, overwrite=overwrite)
        marker.write_text(str(os.getpid()), encoding="utf-8")
        os.kill(os.getpid(), signal.SIGSTOP)
        return result
    if should_pause:
        marker.write_text(str(os.getpid()), encoding="utf-8")
        os.kill(os.getpid(), signal.SIGSTOP)
    return original(path, payload, overwrite=overwrite)
route._atomic_write_json = injected
result = route.Route(Path(sys.argv[2])).add_edge(sys.argv[4], sys.argv[5], "contains", [Path(sys.argv[3])])
print(result)
'''


def kill_at_identity_commit(tmp_path, phase):
    route = Route(tmp_path / "control")
    root = tmp_path / "roots"
    source = route.create_project(root / "source")
    route.create_project(root / "target")
    source_identity = identity_path(root / "source")
    before = source_identity.read_bytes()
    marker = tmp_path / (phase + "-ready")
    process = subprocess.Popen([
        sys.executable, "-c", KILL_WORKER,
        str(HERE), str(tmp_path / "control"), str(root),
        source["workflow_id"],
        route.list([root])["items"][1]["workflow_id"]
        if route.list([root])["items"][1]["workflow_id"] != source["workflow_id"]
        else route.list([root])["items"][0]["workflow_id"],
        phase, str(marker),
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + 10
    while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
        time.sleep(0.01)
    if not marker.exists():
        stdout, stderr = process.communicate(timeout=2)
        raise AssertionError("子进程未到达断点：{} {} {}".format(process.returncode, stdout, stderr))
    os.kill(process.pid, signal.SIGKILL)
    process.wait(timeout=5)
    assert process.returncode == -signal.SIGKILL
    return route, root, source, before


def test_sigkill_before_atomic_replace_preserves_old_identity_and_retry(tmp_path):
    route, root, source, before = kill_at_identity_commit(tmp_path, "before")
    assert identity_path(root / "source").read_bytes() == before
    assert read_identity(root / "source")["out_edges"] == []
    target = next(item["workflow_id"] for item in route.list([root])["items"]
                  if item["workflow_id"] != source["workflow_id"])
    result = route.add_edge(source["workflow_id"], target, "contains", [root])
    assert result["status"] == "created"
    assert read_identity(root / "source")["out_edges"] == [
        {"target_id": target, "kind": "contains"}
    ]


def test_sigkill_after_commit_requires_reread_and_idempotent_retry(tmp_path):
    route, root, source, before = kill_at_identity_commit(tmp_path, "after")
    assert identity_path(root / "source").read_bytes() != before
    current = route.list([root])
    target = next(item["workflow_id"] for item in current["items"]
                  if item["workflow_id"] != source["workflow_id"])
    assert read_identity(root / "source")["out_edges"] == [
        {"target_id": target, "kind": "contains"}
    ]
    # 先重读确认已提交，再重试；重试不得复制边或换身份。
    retry = route.add_edge(source["workflow_id"], target, "contains", [root])
    assert retry["status"] == "existing"
    assert read_identity(root / "source")["out_edges"] == [
        {"target_id": target, "kind": "contains"}
    ]


def test_archive_retains_edges_and_backup_is_only_a_derived_view(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    source = make_project(route, roots[0], "source")
    target = make_project(route, roots[0], "target")
    route.add_edge(source["workflow_id"], target["workflow_id"], "contains", roots)
    route.local_write(roots[0] / "source", "不能进入派生备份的本地事实")

    archived = route.archive(target["workflow_id"], roots)
    assert archived["lifecycle"] == "archived"
    assert route.archive(target["workflow_id"], roots)["status"] == "existing"
    assert read_identity(roots[0] / "source")["out_edges"] == [
        {"target_id": target["workflow_id"], "kind": "contains"}
    ]

    destination = tmp_path / "exports" / "view.json"
    exported = route.backup(destination, roots)
    payload = json.loads(destination.read_text(encoding="utf-8"))
    assert exported["restorable"] is False
    assert payload["backup_type"] == "scan_derived_view"
    assert payload["restorable"] is False
    assert len(payload["items"]) == 2
    assert len(payload["edges"]) == 1
    assert "不能进入派生备份的本地事实" not in destination.read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        route.backup(destination, roots)


def test_100_projects_build_and_repeated_queries(tmp_path):
    route = Route(tmp_path / "control")
    roots = [tmp_path / "roots"]
    started = time.perf_counter()
    created = [make_project(route, roots[0], "p{:03d}".format(index))["workflow_id"]
               for index in range(100)]
    build_seconds = time.perf_counter() - started
    query_seconds = []
    for _ in range(20):
        query_started = time.perf_counter()
        result = route.list(roots)
        query_seconds.append(time.perf_counter() - query_started)
        assert len(result["items"]) == 100
        assert {item["workflow_id"] for item in result["items"]} == set(created)
        assert result["next_cursor"] is None
    identity_bytes = sum(identity_path(roots[0] / "p{:03d}".format(index)).stat().st_size
                         for index in range(100))
    all_file_bytes = sum(path.stat().st_size for path in roots[0].rglob("*") if path.is_file())
    metrics = {
        "projects": 100,
        "create_processes": 1,
        "build_seconds": round(build_seconds, 6),
        "repeated_queries": 20,
        "query_min_ms": round(min(query_seconds) * 1000, 3),
        "query_mean_ms": round((sum(query_seconds) / len(query_seconds)) * 1000, 3),
        "query_max_ms": round(max(query_seconds) * 1000, 3),
        "identity_bytes": identity_bytes,
        "all_project_file_bytes": all_file_bytes,
    }
    print("SCAN_ROUTE_BENCHMARK=" + json.dumps(metrics, sort_keys=True))


def spawn_create_worker(control, project, start, results):
    """与公共黑盒相同的 spawn 屏障；0 是有效屏障序号，不代表超时。"""
    try:
        start.wait(30)
        result = Route(Path(control)).create_project(Path(project))
        results.put(("ok", result["workflow_id"]))
    except Exception as error:
        results.put(("error", repr(error)))


def test_eight_spawn_processes_with_correct_barrier_result_handling(tmp_path):
    import multiprocessing

    context = multiprocessing.get_context("spawn")
    start = context.Barrier(8)
    results = context.Queue()
    root = tmp_path / "spawn-projects"
    processes = [context.Process(
        target=spawn_create_worker,
        args=(str(tmp_path / "control"), str(root / "p{}".format(index)), start, results),
    ) for index in range(8)]
    try:
        for process in processes:
            process.start()
        outcomes = [results.get(timeout=30) for _ in processes]
        for process in processes:
            process.join(timeout=30)
            assert process.exitcode == 0
        assert all(outcome[0] == "ok" for outcome in outcomes), outcomes
        items = Route(tmp_path / "control").list([root])["items"]
        assert len(items) == 8
        assert len({item["workflow_id"] for item in items}) == 8
    finally:
        for process in processes:
            if process.is_alive():
                process.kill()
            process.join(timeout=5)
        results.close()
        results.join_thread()
