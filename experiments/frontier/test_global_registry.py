"""P1 正式验收：仅使用隔离 HOME 和中央目录。"""

import hashlib
import json
import multiprocessing
import os
import shutil
import signal
import sqlite3
import time
from pathlib import Path

import pytest

from experiments.frontier.global_registry import GlobalRegistry, RegistryError


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(tmp_path / "central"))


def project(root, name, enabled=False):
    path = root / name
    workflow = path / ".agent-workflow"
    workflow.mkdir(parents=True)
    (workflow / "WORKFLOW_VERSION").write_text("7\n")
    (workflow / ".capabilities.json").write_text(json.dumps({
        "version": 1, "enabled": ["minimum"] + (["global-registry"] if enabled else [])}))
    return path


def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and not p.is_symlink()
            and not p.name.endswith(("-wal", "-shm"))}


@pytest.fixture
def registry():
    registry = GlobalRegistry()
    result = registry.init()
    assert result["status"] == "ok"
    return registry


def test_v09_init_explicit_private_and_no_overwrite(tmp_path):
    registry = GlobalRegistry()
    assert not registry.home.exists()
    with pytest.raises((RegistryError, FileNotFoundError)):
        registry.list_nodes()
    assert not registry.home.exists()
    result = registry.init()
    assert result["revision"] == 1
    assert registry.home.stat().st_mode & 0o777 == 0o700
    assert registry.database_path.stat().st_mode & 0o777 == 0o600
    before = hashes(registry.home)
    with pytest.raises(RegistryError):
        registry.init()
    assert hashes(registry.home) == before


def test_v05_scan_counts_visited_directories_and_missing_anchor(tmp_path):
    root = tmp_path / "projects"
    for i in range(8):
        (root / str(i)).mkdir(parents=True)
    project(root, "enabled", enabled=True)
    result = GlobalRegistry().scan([root], max_nodes=2)
    assert result["truncated"]
    assert result["visited_count"] == 2
    result = GlobalRegistry().scan([root])
    assert result["missing"][0]["path"] == str(root / "enabled")
    assert result["revision"] is None
    assert not GlobalRegistry().home.exists()


def test_v04_move_rename_content_and_independent_copy(registry, tmp_path):
    a, b = project(tmp_path, "a"), project(tmp_path, "b")
    aid, bid = registry.register(a)["workflow_id"], registry.register(b)["workflow_id"]
    registry.add_relation(aid, bid, "contains")
    copy = tmp_path / "copy"
    shutil.copytree(a, copy)
    with pytest.raises(RegistryError, match="副本"):
        registry.repair(copy)
    with pytest.raises(RegistryError):
        registry.register(copy)
    copy_identity = copy / ".frontier-node.json"
    copy_identity.unlink()
    copy_id = registry.register(copy)["workflow_id"]
    assert copy_id != aid
    moved = tmp_path / "renamed"
    a.rename(moved)
    (moved / "notes.md").write_text("普通内容已变更")
    with pytest.raises(RegistryError, match="repair"):
        registry.reconcile(moved)
    result = registry.repair(moved)
    assert result["workflow_id"] == aid
    detail = registry.show(aid)
    assert [h["path"] for h in detail["path_history"]] == [str(a), str(moved)]
    assert detail["edges"] == [{"source": aid, "target": bid, "kind": "contains"}]
    assert registry.register(moved)["revision"] == result["revision"]


def test_v05_candidates_conflicts_budgets_and_zero_writes(registry, tmp_path):
    root = tmp_path / "projects"
    old, enabled, anchored = project(root, "old"), project(root, "enabled", True), project(root, "anchor")
    aid = registry.register(anchored)["workflow_id"]
    copy = root / "copy"
    shutil.copytree(anchored, copy)
    (root / "link").symlink_to(tmp_path, target_is_directory=True)
    before = hashes(tmp_path)
    result = registry.scan([root, anchored])
    assert result["unenabled"][0]["path"] == str(old)
    assert result["missing"][0]["path"] == str(enabled)
    assert len(result["conflicts"]) == 2
    assert {x["workflow_id"] for x in result["conflicts"]} == {aid}
    assert hashes(tmp_path) == before
    assert registry.scan([root], max_depth=0)["truncated"]
    assert registry.scan([root], max_nodes=1)["visited_count"] == 1
    identity = anchored / ".frontier-node.json"
    value = json.loads(identity.read_text()); value["node_id"] = "different"
    identity.write_text(json.dumps(value))
    assert any(x["status"] == "path_conflict" for x in registry.scan([root])["conflicts"])
    with pytest.raises(RegistryError):
        registry.register(anchored)
    with pytest.raises(RegistryError, match="符号链接"):
        registry.scan([root / "link"])


def test_v06_tombstone_single_parent_dag_related_and_projection(registry, tmp_path):
    from experiments.frontier.sqlite_store import SQLiteRegistry
    paths = [project(tmp_path, name) for name in ("a", "b", "c", "d")]
    a, b, c, d = [registry.register(p)["workflow_id"] for p in paths]
    registry.add_relation(a, c, "contains")
    with pytest.raises(RegistryError, match="父节点"):
        registry.add_relation(b, c, "contains")
    with pytest.raises(RegistryError, match="环"):
        registry.add_relation(c, a, "contains")
    for src, dst in ((a, b), (b, c), (c, a)):
        registry.add_relation(src, dst, "related")
    previous = registry.add_relation(a, b, "related")["revision"]
    assert registry.add_relation(b, a, "related")["revision"] == previous
    legacy = SQLiteRegistry(registry.database_path)
    with pytest.raises(ValueError, match='父节点'):
        legacy.apply(previous, add_edges=[{"source": b, "target": c, "kind": "contains"}])
    assert {n["workflow_id"] for n in registry.subtree(b)["items"]} == {b}
    assert {n["workflow_id"] for n in registry.subtree(a)["items"]} == {a, c}
    revision = registry.unregister(c, "保留历史")["revision"]
    assert not registry.show(c)["item"]["membership"]
    assert len(registry.show(c)["edges"]) >= 2
    assert {n["workflow_id"] for n in registry.list_nodes()["items"]} == {a, b, d}
    assert {n["id"] for n in legacy.snapshot()["nodes"]} == {a, b, d}
    assert not any(c in (e["source"], e["target"]) for e in legacy.snapshot()["edges"])
    assert registry.unregister(c)["revision"] == revision
    with pytest.raises(RegistryError, match="墓碑"):
        registry.reconcile(paths[2])
    assert registry.register(paths[2])["item"]["membership"]
    assert any(e["reason"] == "保留历史" for e in registry.show(c)["events"])


def test_v07_query_limits_sorting_readonly_and_depth(registry, tmp_path):
    ids = [registry.register(project(tmp_path, "p{:03d}".format(i)))["workflow_id"] for i in range(105)]
    for identifier in ids[1:]:
        registry.add_relation(ids[0], identifier, "contains")
    before = hashes(tmp_path)
    revision = registry.list_nodes()["revision"]
    values = registry.list_nodes()
    assert len(values["items"]) == 100 and values["truncated"] and values["gaps"]
    assert [n["path"] for n in values["items"]] == sorted(n["path"] for n in values["items"])
    tree = registry.subtree(ids[0])
    assert len(tree["items"]) == 100 and tree["truncated"]
    assert tree["items"] == registry.subtree(ids[0])["items"]
    registry.show(ids[0]); registry.doctor(); registry.relations(ids[0])
    assert registry.list_nodes()["revision"] == revision
    assert hashes(tmp_path) == before
    chain = [registry.register(project(tmp_path, "depth{}".format(i)))["workflow_id"] for i in range(5)]
    for src, dst in zip(chain, chain[1:]):
        registry.add_relation(src, dst, "contains")
    result = registry.subtree(chain[0])
    assert {n["workflow_id"] for n in result["items"]} == set(chain[:4])
    assert result["truncated"]
    with pytest.raises(RegistryError):
        registry.list_nodes(101)
    with pytest.raises(RegistryError):
        registry.subtree(chain[0], max_nodes=101)


def _register_process(home, path, ready, start, results):
    ready.put(os.getpid())
    if not start.wait(20):
        return
    try:
        result = GlobalRegistry(home).register(path)
        results.put(("ok", result["workflow_id"]))
    except Exception as error:
        results.put(("error", str(error)))


@pytest.mark.parametrize("mode", ["distinct", "same_path", "same_identity"])
def test_v08_eight_real_processes(registry, tmp_path, mode):
    if mode == "distinct":
        paths = [project(tmp_path, "parallel{}".format(i)) for i in range(8)]
    else:
        path = project(tmp_path, "origin")
        if mode == "same_path":
            paths = [path] * 8
        else:
            # 同一身份的八个独立副本，中央只能选择其中一个路径。
            (path / ".frontier-node.json").write_text(json.dumps({"schema_version": 1, "node_id": "contended"}))
            paths = [path]
            for i in range(7):
                copy = tmp_path / ("copy" + str(i)); shutil.copytree(path, copy); paths.append(copy)
    ctx = multiprocessing.get_context("spawn")
    ready, results, start = ctx.Queue(), ctx.Queue(), ctx.Event()
    workers = [ctx.Process(target=_register_process, args=(str(registry.home), str(path), ready, start, results)) for path in paths]
    try:
        for worker in workers: worker.start()
        pids = {ready.get(timeout=20) for _ in workers}
        assert len(pids) == 8
        start.set()
        output = [results.get(timeout=25) for _ in workers]
        for worker in workers:
            worker.join(10)
            assert worker.exitcode == 0
        successful = [r for r in output if r[0] == "ok"]
        assert len(successful) == (1 if mode == "same_identity" else 8), output
        expected = 8 if mode == "distinct" else 1
        assert len(registry.list_nodes()["items"]) == expected
        assert registry.list_nodes()["revision"] == expected + 1
        report = registry.doctor()
        assert report['automatic']['covered']
        assert len(report['backups']) == len({row['revision'] for row in report['backups']})
        if mode == "same_path": assert len({r[1] for r in successful}) == 1
    finally:
        for worker in workers:
            if worker.is_alive(): worker.kill()
            worker.join(5)


@pytest.mark.parametrize("damage", ["missing", "empty", "corrupt", "mismatch", "future_schema"])
def test_v09_damaged_authority_never_silently_recreated(registry, tmp_path, damage):
    path = registry.database_path
    if damage == "missing": path.unlink()
    elif damage == "empty": path.write_bytes(b"")
    elif damage == "corrupt": path.write_bytes(b"damaged")
    else:
        config = json.loads(registry.config_path.read_text())
        config["registry_id" if damage == "mismatch" else "schema_version"] = "wrong"
        registry.config_path.write_text(json.dumps(config))
    before = hashes(registry.home)
    with pytest.raises((ValueError, OSError)):
        registry.register(project(tmp_path, "pending", True))
    assert registry.doctor()["status"] == "error"
    assert registry.doctor()["revision"] is None
    assert hashes(registry.home) == before
    assert registry.scan([tmp_path])["revision"] is None


def test_v09_lock_conflict_keeps_anchor_for_later_reconcile(registry, tmp_path, monkeypatch):
    path = project(tmp_path, "pending", True)
    writer = sqlite3.connect(str(registry.database_path), isolation_level=None)
    writer.execute("BEGIN IMMEDIATE")
    monkeypatch.setattr(GlobalRegistry, "BUSY_TIMEOUT_MS", 50)
    try:
        with pytest.raises(RegistryError, match="locked"):
            registry.register(path)
        assert (path / ".frontier-node.json").exists()
    finally:
        writer.rollback(); writer.close()
    assert registry.reconcile(path)["status"] == "registered"


def _kill_registration(home, path, phase, ready, release):
    import contextlib
    registry = GlobalRegistry(home)
    if phase == "before":
        original = registry._bump
        def bump(connection):
            value = original(connection)
            ready.set(); release.wait(30)
            return value
        registry._bump = bump
    else:
        original = registry._transaction
        @contextlib.contextmanager
        def transaction(readonly=False):
            with original(readonly) as connection:
                yield connection
            ready.set(); release.wait(30)
        registry._transaction = transaction
    registry.register(path)


@pytest.mark.parametrize("phase", ["before", "after"])
def test_v09_sigkill_before_and_after_commit(registry, tmp_path, phase):
    path = project(tmp_path, "killed", True)
    ctx = multiprocessing.get_context("spawn")
    ready, release = ctx.Event(), ctx.Event()
    process = ctx.Process(target=_kill_registration, args=(str(registry.home), str(path), phase, ready, release))
    try:
        process.start()
        assert ready.wait(20)
        os.kill(process.pid, signal.SIGKILL)
        process.join(10)
        assert process.exitcode == -signal.SIGKILL
        result = registry.list_nodes()
        assert len(result["items"]) == (0 if phase == "before" else 1)
        assert result["revision"] == (1 if phase == "before" else 2)
        recovered = registry.reconcile(path)
        assert recovered["revision"] == 2
        assert registry.doctor()["integrity_check"] == "ok"
    finally:
        if process.is_alive(): process.kill()
        process.join(5)


def test_v10_backup_restore_identity_tombstones_export_and_missing_database(registry, tmp_path):
    p, q = project(tmp_path, "p"), project(tmp_path, "q")
    a, b = registry.register(p)["workflow_id"], registry.register(q)["workflow_id"]
    registry.add_relation(a, b, "contains")
    registry.unregister(b, "历史注销")
    backup = registry.backup()
    assert backup["registry_id"] == registry.list_nodes()["registry_id"]
    registry.register(q)
    revision = registry.list_nodes()["revision"]
    restored = registry.restore(backup["destination"])
    assert restored["revision"] > revision
    assert not registry.show(b)["item"]["membership"]
    assert registry.show(a)["edges"]
    assert list(Path(restored["protected_target"]).iterdir())
    before = hashes(registry.home)
    with pytest.raises(RegistryError): registry.export(registry.config_path)
    with pytest.raises(RegistryError): registry.backup(registry.database_path)
    assert hashes(registry.home) == before
    exported = json.loads(Path(registry.export()["destination"]).read_text())
    assert exported["schema"] == "aw-global-registry-export/1"
    assert exported["events"] and exported["path_history"]
    registry.database_path.unlink()
    registry.restore(backup["destination"])
    assert registry.show(b)["item"]["tombstone_reason"] == "历史注销"
    other = GlobalRegistry(tmp_path / "other"); other.init()
    with pytest.raises(RegistryError, match="身份"):
        other.restore(backup["destination"])


def test_v10_corrupt_target_protected_and_invalid_backup_refused(registry, tmp_path):
    registry.register(project(tmp_path, "p"))
    backup = registry.backup()["destination"]
    registry.database_path.write_bytes(b"broken authority")
    restored = registry.restore(backup)
    preserved = Path(restored["protected_target"]) / "registry.sqlite3"
    assert preserved.read_bytes() == b"broken authority"
    bad = tmp_path / "bad.sqlite"; bad.write_bytes(b"bad backup")
    before = hashes(registry.home)
    with pytest.raises((ValueError, sqlite3.Error)): registry.restore(bad)
    assert hashes(registry.home) == before


def test_v10_t3b_anchor_rebuild_has_explicit_unrecoverable_boundary(registry, tmp_path):
    a, b = project(tmp_path, "a", True), project(tmp_path, "b", True)
    aid, bid = registry.register(a)["workflow_id"], registry.register(b)["workflow_id"]
    registry.add_relation(aid, bid, "contains"); registry.unregister(bid)
    registry_id = registry.list_nodes()["registry_id"]
    shutil.rmtree(registry.home)  # 仅删除此测试创建的临时权威。
    scan = registry.scan([a, b])
    assert scan["registry_id"] is None
    assert "不可恢复" in scan["gaps"][0]["recovery"]
    registry.init()
    assert registry.reconcile(a)["workflow_id"] == aid
    # 旧墓碑已丢失，不能假装知道；显式补账也不能重建历史。
    registry.reconcile(b)
    assert registry.list_nodes()["registry_id"] != registry_id
    assert registry.relations()["edges"] == []
    assert len(registry.show(aid)["path_history"]) == 1
    shutil.rmtree(registry.home); shutil.rmtree(a); shutil.rmtree(b)
    assert "不可恢复" in registry.doctor()["gaps"][0]["recovery"]


def test_v10_permission_diagnostics_never_chmod_existing(registry):
    registry.home.chmod(0o755); registry.database_path.chmod(0o644)
    assert registry.doctor()["status"] == "partial"
    with pytest.raises(RegistryError): registry.init()
    assert registry.home.stat().st_mode & 0o777 == 0o755
    assert registry.database_path.stat().st_mode & 0o777 == 0o644


def test_reconcile_enabled_without_anchor_and_independent_network_boundary(registry, tmp_path):
    enabled = project(tmp_path, "enabled", True)
    assert registry.reconcile(enabled)["identity_created"]
    old = project(tmp_path, "old")
    (old / ".agent-workflow/WORKFLOW_VERSION").write_text("6\n")
    with pytest.raises(RegistryError): registry.reconcile(old)
    assert not (old / ".frontier-node.json").exists()
    anchor = old / ".frontier-node.json"
    anchor.write_text(json.dumps({"schema_version": 1, "node_id": "legacy", "network_enabled": True,
                                  "backend": "file", "registry": str(tmp_path / "old.json")}))
    before = hashes(old)
    with pytest.raises(RegistryError, match="独立"):
        registry.register(old)
    assert hashes(old) == before


def test_v10_restore_rejects_writer_and_interrupted_restore_fails_closed(registry, tmp_path, monkeypatch):
    path = project(tmp_path, "p"); identifier = registry.register(path)["workflow_id"]
    backup = registry.backup()["destination"]
    writer = sqlite3.connect(str(registry.database_path), isolation_level=None)
    writer.execute("BEGIN IMMEDIATE")
    monkeypatch.setattr(GlobalRegistry, "BUSY_TIMEOUT_MS", 40)
    try:
        with pytest.raises(RegistryError, match="其他写入"): registry.restore(backup)
    finally:
        writer.rollback(); writer.close()
    from experiments.frontier import global_registry as module
    original = module.os.replace
    def fail_replace(source, destination):
        if Path(destination) == registry.database_path:
            raise OSError("模拟恢复切换中断")
        return original(source, destination)
    monkeypatch.setattr(module.os, "replace", fail_replace)
    with pytest.raises(OSError, match="模拟"): registry.restore(backup)
    assert registry.pending_path.exists()
    assert registry.doctor()["status"] == "error"
    with pytest.raises(RegistryError, match="恢复"): registry.register(path)
    monkeypatch.setattr(module.os, "replace", original)
    registry.restore(backup)
    assert not registry.pending_path.exists()
    assert registry.show(identifier)["item"]["membership"]


def test_v09_tombstone_decision_is_in_the_write_transaction(registry, tmp_path, monkeypatch):
    path = project(tmp_path, "p", True)
    identifier = registry.register(path)["workflow_id"]
    original = registry._ensure_identity
    def unregister_between_local_and_central(*args, **kwargs):
        result = original(*args, **kwargs)
        registry.unregister(identifier)
        return result
    monkeypatch.setattr(registry, "_ensure_identity", unregister_between_local_and_central)
    with pytest.raises(RegistryError, match="墓碑"): registry.reconcile(path)
    assert registry.show(identifier)["item"]["lifecycle"] == "tombstone"


def test_doctor_warns_when_usable_backup_is_stale_without_blocking_readonly(registry, tmp_path):
    registry.recovery_points.policy('off')  # 明确构造手动备份滞后
    registry.register(project(tmp_path, "before"))
    backup = registry.backup()
    registry.register(project(tmp_path, "after"))

    result = registry.doctor()

    warnings = [warning for warning in result["warnings"] if warning["code"] == "stale_backup"]
    assert len(warnings) == 1
    warning = warnings[0]
    assert warning["path"] == backup["destination"]
    assert warning["current_revision"] == result["revision"]
    assert warning["backup_revision"] == backup["revision"]
    assert warning["revision_lag"] == result["revision"] - backup["revision"]
    assert result["status"] == "ok"
    assert registry.list_nodes()["revision"] == result["revision"]


def test_v10_backup_portable_without_config_and_damaged_backup_doctor(registry, tmp_path):
    identifier = registry.register(project(tmp_path, "p"))["workflow_id"]
    backup = registry.backup()["destination"]
    recovered = GlobalRegistry(tmp_path / "recovered")
    recovered.restore(backup)
    assert recovered.show(identifier)["item"]["membership"]
    assert recovered.doctor()["status"] == "ok"
    (registry.backups_dir / "damaged.sqlite3").write_bytes(b"broken")
    result = registry.doctor()
    assert result["status"] == "partial"
    assert any(gap["code"] == "invalid_backup" for gap in result["gaps"])


def test_global_missing_lock_refuses_operations_and_restore_rejects_database_alias(registry, tmp_path):
    alias = tmp_path / "alias.sqlite3"
    os.link(str(registry.database_path), str(alias))
    with pytest.raises(RegistryError, match="权威"): registry.restore(alias)
    registry.lock_path.unlink()
    before = hashes(registry.home)
    assert registry.doctor()["status"] == "error"
    with pytest.raises(RegistryError, match="维护锁"): registry.list_nodes()
    assert hashes(registry.home) == before


def test_v06_retained_parent_edge_requires_explicit_removal(registry, tmp_path):
    a, b, child = [registry.register(project(tmp_path, n))["workflow_id"] for n in ("a", "b", "child")]
    registry.add_relation(a, child, "contains"); registry.unregister(a)
    with pytest.raises(RegistryError, match="父节点"): registry.add_relation(b, child, "contains")
    registry.remove_relation(a, child, "contains")
    assert registry.add_relation(b, child, "contains")["status"] == "added"


def test_v04_inaccessible_previous_location_never_assumes_move(registry, tmp_path, monkeypatch):
    from experiments.frontier import global_registry as module
    p = project(tmp_path, "p"); identifier = registry.register(p)["workflow_id"]
    copy = tmp_path / "copy"; shutil.copytree(p, copy)
    def inaccessible(path): raise PermissionError("无法判断原路径是否存在")
    monkeypatch.setattr(module, "_location_exists", inaccessible)
    with pytest.raises(PermissionError): registry.repair(copy)
    assert registry.show(identifier)["item"]["path"] == str(p)


def test_doctor_declares_central_scope_without_claiming_project_health(registry):
    result = registry.doctor()
    assert result['checked_layers'] == ['central_registry', 'relations', 'permissions', 'backups']
    assert 'project_workflow_records' in result['omitted_layers']
    assert 'historical_evidence_content' in result['omitted_layers']
    assert result['conclusion_level'] == 'central_registry_only'
