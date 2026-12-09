"""三条登记路线的统一黑盒验收；只操作 pytest 临时目录。"""

import hashlib
import importlib.util
import json
import multiprocessing
import shutil
import sys
import uuid
from pathlib import Path

import pytest


EXPERIMENT_ROOT = Path(__file__).resolve().parents[1]
ROUTE_NAMES = ("scan_route", "json_route", "sqlite_route")
PROCESS_TIMEOUT = 30


def load_route(route_name):
    path = EXPERIMENT_ROOT / route_name / "route.py"
    spec = importlib.util.spec_from_file_location("registry_experiment_" + route_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.Route


def identity(project):
    return json.loads((project / ".agent-workflow" / "registry-identity.json").read_text())


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def authority_hashes(route_name, route, roots):
    paths = []
    if route_name == "json_route":
        paths.append(Path(route.control_dir) / "registry.json")
    elif route_name == "sqlite_route":
        paths.append(Path(route.control_dir) / "registry.sqlite")
    for root in roots:
        paths.extend(root.glob("*/.agent-workflow/registry-identity.json"))
    return {str(path): file_hash(path) for path in paths if path.exists()}


def create(route, root, name):
    return route.create_project(root / name)


def create_network(route, root):
    result = {name: create(route, root, name)["workflow_id"] for name in ("a", "b", "c", "d")}
    route.add_edge(result["a"], result["c"], "contains", [root])
    route.add_edge(result["b"], result["c"], "contains", [root])
    route.add_edge(result["c"], result["d"], "contains", [root])
    return result


def concurrent_create(route_name, control, project, start, results):
    try:
        route = load_route(route_name)(Path(control))
        # multiprocessing.Barrier.wait 返回本进程序号 0..n-1，不是成功布尔值。
        # 超时时由 Barrier 抛出 BrokenBarrierError；序号 0 也是成功。
        start.wait(PROCESS_TIMEOUT)
        value = route.create_project(Path(project))
        results.put(("ok", value["workflow_id"]))
    except Exception as error:
        results.put(("error", repr(error)))


@pytest.mark.parametrize("route_name", ROUTE_NAMES)
def test_initialize_idempotent_and_identity_is_uuid(route_name, tmp_path):
    route = load_route(route_name)(tmp_path / "control")
    project = tmp_path / "projects" / "one"
    first = route.create_project(project)
    before = file_hash(project / ".agent-workflow" / "registry-identity.json")
    second = route.create_project(project)
    assert first["workflow_id"] == second["workflow_id"]
    assert str(uuid.UUID(first["workflow_id"])) == first["workflow_id"]
    assert before == file_hash(project / ".agent-workflow" / "registry-identity.json")
    assert len(route.list([tmp_path / "projects"])["items"]) == 1


@pytest.mark.parametrize("route_name", ROUTE_NAMES)
def test_discovery_is_read_only_and_registration_is_explicit(route_name, tmp_path):
    route = load_route(route_name)(tmp_path / "control")
    root = tmp_path / "projects"
    legacy = root / "legacy"
    (legacy / ".agent-workflow").mkdir(parents=True)
    (legacy / ".agent-workflow" / "existing.txt").write_text("保留旧事实")
    before = file_hash(legacy / ".agent-workflow" / "existing.txt")
    found = route.discover([root])
    assert any(Path(item["path"]) == legacy for item in found["items"])
    assert not (legacy / ".agent-workflow" / "registry-identity.json").exists()
    assert file_hash(legacy / ".agent-workflow" / "existing.txt") == before
    if route_name != "scan_route":
        assert route.list([root])["items"] == []
    route.register(legacy)
    assert len(route.list([root])["items"]) == 1
    assert (legacy / ".agent-workflow" / "existing.txt").read_text() == "保留旧事实"


@pytest.mark.parametrize("route_name", ROUTE_NAMES)
def test_external_move_repair_and_duplicate_identity_conflict(route_name, tmp_path):
    route = load_route(route_name)(tmp_path / "control")
    root = tmp_path / "projects"
    project = root / "old"
    workflow_id = route.create_project(project)["workflow_id"]
    moved = root / "new"
    shutil.move(str(project), str(moved))
    route.repair(moved)
    current = route.list([root])
    item = next(item for item in current["items"] if item["workflow_id"] == workflow_id)
    assert Path(item["current_path"]) == moved
    duplicate = root / "copy"
    shutil.copytree(moved, duplicate)
    with pytest.raises(ValueError):
        route.repair(duplicate)
    view = route.list([root])
    assert view["gaps"] or any(item["reachability"] == "identity_conflict" for item in view["items"])


@pytest.mark.parametrize("route_name", ROUTE_NAMES)
def test_contains_dag_related_cycle_and_cycle_defense(route_name, tmp_path):
    route = load_route(route_name)(tmp_path / "control")
    root = tmp_path / "projects"
    ids = create_network(route, root)
    route.add_edge(ids["c"], ids["a"], "related", [root])
    route.add_edge(ids["a"], ids["c"], "related", [root])
    with pytest.raises(ValueError):
        route.add_edge(ids["d"], ids["a"], "contains", [root])
    result = route.subtree(ids["a"], [root])
    selected = {item["workflow_id"] for item in result["items"]}
    assert selected == {ids["a"], ids["c"], ids["d"]}
    assert ids["b"] not in selected


@pytest.mark.parametrize("route_name", ROUTE_NAMES)
def test_stable_pagination_and_bounded_subtree(route_name, tmp_path):
    route = load_route(route_name)(tmp_path / "control")
    root = tmp_path / "projects"
    for index in range(5):
        create(route, root, "p{}".format(index))
    complete = route.list([root], limit=100)
    pages, cursor = [], None
    while True:
        page = route.list([root], limit=2, cursor=cursor)
        pages.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert [item["workflow_id"] for item in pages] == [item["workflow_id"] for item in complete["items"]]
    ids = create_network(route, root)
    limited = route.subtree(ids["a"], [root], max_depth=3, max_nodes=2)
    assert len(limited["items"]) <= 2
    assert limited["gaps"]
    shallow = route.subtree(ids["a"], [root], max_depth=1, max_nodes=100)
    assert ids["d"] not in {item["workflow_id"] for item in shallow["items"]}
    assert shallow["gaps"]


@pytest.mark.parametrize("route_name", ROUTE_NAMES)
def test_queries_do_not_change_authority_bytes(route_name, tmp_path):
    route = load_route(route_name)(tmp_path / "control")
    root = tmp_path / "projects"
    ids = create_network(route, root)
    before = authority_hashes(route_name, route, [root])
    first = route.list([root])
    second = route.list([root])
    route.subtree(ids["a"], [root])
    assert first == second
    assert before == authority_hashes(route_name, route, [root])


@pytest.mark.parametrize("route_name", ROUTE_NAMES)
def test_eight_real_processes_do_not_lose_projects(route_name, tmp_path):
    control = tmp_path / "control"
    root = tmp_path / "projects"
    context = multiprocessing.get_context("spawn")
    start = context.Barrier(8)
    results = context.Queue()
    processes = [context.Process(
        target=concurrent_create,
        args=(route_name, str(control), str(root / "p{}".format(index)), start, results),
    ) for index in range(8)]
    try:
        for process in processes:
            process.start()
        outcomes = [results.get(timeout=PROCESS_TIMEOUT) for _ in processes]
        for process in processes:
            process.join(timeout=PROCESS_TIMEOUT)
            assert process.exitcode == 0
        assert all(outcome[0] == "ok" for outcome in outcomes), outcomes
        route = load_route(route_name)(control)
        items = route.list([root], limit=100)["items"]
        assert len(items) == 8
        assert len({item["workflow_id"] for item in items}) == 8
    finally:
        for process in processes:
            if process.is_alive():
                process.kill()
            process.join(timeout=5)
        results.close()
        results.join_thread()


@pytest.mark.parametrize("route_name", ROUTE_NAMES)
def test_backup_creates_consistent_nonempty_artifact(route_name, tmp_path):
    route = load_route(route_name)(tmp_path / "control")
    root = tmp_path / "projects"
    ids = create_network(route, root)
    destination = tmp_path / "backup" / ("view.json" if route_name == "scan_route" else "registry.backup")
    result = route.backup(destination, [root])
    assert Path(result.get("path", destination)).is_file()
    assert destination.stat().st_size > 0
    assert len(route.list([root])["items"]) == 4


@pytest.mark.parametrize("route_name", ("json_route", "sqlite_route"))
def test_central_corruption_is_explicit_and_local_fact_survives(route_name, tmp_path):
    route = load_route(route_name)(tmp_path / "control")
    root = tmp_path / "projects"
    project = root / "one"
    create(route, root, "one")
    authority = Path(route.control_dir) / ("registry.json" if route_name == "json_route" else "registry.sqlite")
    authority.write_bytes(b"broken-authority")
    with pytest.raises((ValueError, OSError)):
        route.list([root])
    assert authority.read_bytes() == b"broken-authority"
    route.local_write(project, "登记簿损坏时仍保存本地事实")
    assert "登记簿损坏时仍保存本地事实" in (project / ".agent-workflow" / "local-facts.jsonl").read_text()


def test_scan_corruption_reports_gap_and_other_local_fact_survives(tmp_path):
    route = load_route("scan_route")(tmp_path / "control")
    root = tmp_path / "projects"
    one = create(route, root, "one")
    two = create(route, root, "two")
    (root / "one" / ".agent-workflow" / "registry-identity.json").write_text("broken")
    result = route.list([root])
    assert result["gaps"]
    assert two["workflow_id"] in {item["workflow_id"] for item in result["items"]}
    route.local_write(root / "two", "其他项目保持自治")
    assert "其他项目保持自治" in (root / "two" / ".agent-workflow" / "local-facts.jsonl").read_text()
