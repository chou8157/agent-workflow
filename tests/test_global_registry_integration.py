"""V01–V03：三个接入点的隔离验收，不使用真实 HOME 或登记簿。"""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "agent-workflow/scripts"
sys.path.insert(0, str(SCRIPTS))
import scaffold_workflow as scaffold
import capability_context as capability
import check_workflow as checker
import unified_upgrade
import upgrade_workflow
import task_context
from experiments.frontier import global_registry_cli, light_cli
from experiments.frontier.global_registry import GlobalRegistry


@pytest.fixture(autouse=True)
def isolation(tmp_path, monkeypatch):
    monkeypatch.delenv('AGENT_WORKFLOW_AUTO_REGISTER', raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(tmp_path / "registry"))


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("profile", ["minimum", "standard", "advanced"])
def test_v01_profiles_register_without_capability_changes(tmp_path, profile, monkeypatch):
    p = tmp_path / "project"
    written, warnings = scaffold.scaffold_project(p, profile=profile)
    assert written and not warnings
    assert "global-registry" not in capability.read_state(p)["enabled"]
    before = snapshot(p)
    assert scaffold.scaffold_project(p, profile=profile)[0] == []
    assert not any(i.code.startswith("global_registry") for i in checker.check_project(p))
    assert snapshot(p) == before
    assert GlobalRegistry().overview()['total'] == 1
    assert set(json.loads((p / '.frontier-node.json').read_text())) == {'schema_version', 'node_id'}


def test_v02_scaffold_enabled_registers_idempotently(tmp_path):
    registry = GlobalRegistry(); registry.init()
    p = tmp_path / "project"
    written, warnings = scaffold.scaffold_project(p, capabilities=["core", "work-items", "global-registry"])
    assert written and not warnings
    row = registry.list_nodes()["items"][0]
    anchor = json.loads((p / ".frontier-node.json").read_text())
    assert row["workflow_id"] == anchor["node_id"]
    assert set(anchor) == {'schema_version', 'node_id'}
    before = snapshot(p); revision = registry.list_nodes()["revision"]
    assert registry.reconcile(p)["revision"] == revision
    assert capability.enable(p, ["global-registry"]) == []
    assert snapshot(p) == before


@pytest.mark.parametrize("failure", ["missing", "empty", "corrupt", "locked"])
def test_v02_central_failures_leave_scaffold_successful_with_pending_anchor(tmp_path, failure):
    registry = GlobalRegistry()
    lock = None
    if failure != "uninitialized":
        registry.init()
        if failure == "missing": registry.database_path.unlink()
        if failure == "empty": registry.database_path.write_bytes(b"")
        if failure == "corrupt": registry.database_path.write_bytes(b"damaged")
        if failure == "locked":
            lock = sqlite3.connect(str(registry.database_path), isolation_level=None)
            lock.execute("BEGIN IMMEDIATE")
    try:
        p = tmp_path / "project"
        written, warnings = scaffold.scaffold_project(p, capabilities=["global-registry"])
        assert written and len(warnings) == 1 and "登记待补" in warnings[0]
        assert (p / "AGENTS.md").is_file()
        assert (p / ".frontier-node.json").is_file()
        assert "global-registry" in capability.read_state(p)["enabled"]
    finally:
        if lock: lock.rollback(); lock.close()


def test_v02_plain_base_package_warns_when_frontier_missing(tmp_path):
    base = tmp_path / "base"
    shutil.copytree(SCRIPTS.parent, base, ignore=shutil.ignore_patterns("__pycache__"))
    result = subprocess.run([sys.executable, "-B", str(base / "scripts/scaffold_workflow.py"),
                             str(tmp_path / "project"), "--capability", "global-registry"],
                            cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0 and "完整组合包" in result.stderr
    assert (tmp_path / "project/.agent-workflow/.capabilities.json").is_file()
    assert not GlobalRegistry().home.exists()


def test_v03_enable_keeps_existing_network_and_does_not_dual_write(tmp_path, monkeypatch):
    registry = GlobalRegistry(); registry.init()
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    p = tmp_path / "project"; scaffold.scaffold_project(p)
    monkeypatch.delenv('AGENT_WORKFLOW_AUTO_REGISTER')
    anchor = p / ".frontier-node.json"
    anchor.write_text(json.dumps({"schema_version": 1, "node_id": "old", "network_enabled": True,
                                 "registry": str(tmp_path / "independent.sqlite"), "backend": "sqlite"}))
    before = anchor.read_bytes(); warnings = []
    assert capability.enable(p, ["global-registry"], warnings=warnings) == ["global-registry"]
    assert not warnings and anchor.read_bytes() == before
    assert registry.list_nodes()["items"] == []


def test_v03_upgrade_plan_readonly_direct_apply_does_not_register(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    p = tmp_path / "old"; scaffold.scaffold_project(p)
    monkeypatch.delenv('AGENT_WORKFLOW_AUTO_REGISTER')
    state = capability.read_state(p); state["enabled"].append("global-registry")
    capability.write_state(p, state["enabled"])
    (p / ".agent-workflow/WORKFLOW_VERSION").write_text("5\n")
    before = snapshot(p)
    unified_upgrade.build_plan(project=p)
    assert snapshot(p) == before
    assert not (p / ".frontier-node.json").exists()
    upgrade_workflow.apply_safe_upgrade(p)
    assert not (p / ".frontier-node.json").exists()
    assert not GlobalRegistry().home.exists()


def test_v03_unified_upgrade_waits_for_commit_and_warnings_do_not_rollback(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    p = tmp_path / "old"; scaffold.scaffold_project(p)
    monkeypatch.delenv('AGENT_WORKFLOW_AUTO_REGISTER')
    state = capability.read_state(p); state["enabled"].append("global-registry")
    capability.write_state(p, state["enabled"])
    (p / ".agent-workflow/WORKFLOW_VERSION").write_text("5\n")
    original = scaffold.reconcile_global_registry
    def after_commit(project, warnings):
        journals = list((project / ".agent-workflow/.upgrade-transactions").glob("*/journal.json"))
        assert journals and json.loads(journals[-1].read_text())["state"] == "committed"
        assert (project / ".agent-workflow/WORKFLOW_VERSION").read_text().strip() == "7"
        original(project, warnings)
    monkeypatch.setattr(scaffold, "reconcile_global_registry", after_commit)
    plan = unified_upgrade.build_plan(project=p)
    result = unified_upgrade.apply_plan(plan, p, None, None, False, True, False)
    assert result["results"]["project"]["transaction_status"] == "committed"
    assert 'registration_warnings' not in result['results'] and result['status'] != 'failed'
    assert (p / ".frontier-node.json").exists()
    registry = GlobalRegistry()
    assert registry.reconcile(p)["status"] == "unchanged"
    registry.unregister(json.loads((p / ".frontier-node.json").read_text())["node_id"])
    # 再次产生真实升级写集，才能验证已提交后登记受阻不会回滚项目。
    (p / '.agent-workflow/WORKFLOW_VERSION').write_text('6\n')
    plan = unified_upgrade.build_plan(project=p)
    result = unified_upgrade.apply_plan(plan, p, None, None, False, True, False)
    assert "墓碑" in result["results"]["registration_warnings"][0]
    assert registry.list_nodes()["items"] == []


def test_v03_failed_local_upgrade_never_registers(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    p = tmp_path / "old"; scaffold.scaffold_project(p)
    monkeypatch.delenv('AGENT_WORKFLOW_AUTO_REGISTER')
    state = capability.read_state(p); state["enabled"].append("global-registry")
    capability.write_state(p, state["enabled"])
    (p / '.agent-workflow/WORKFLOW_VERSION').write_text('6\n')
    plan = unified_upgrade.build_plan(project=p)
    assert unified_upgrade.project_upgrade_transaction.planned_files(plan['project']['transaction'])
    def fail(*args): raise ValueError("模拟本地失败")
    monkeypatch.setattr(unified_upgrade.project_upgrade_transaction, "apply", fail)
    result = unified_upgrade.apply_plan(plan, p, None, None, False, True, False)
    assert result["status"] == "failed"
    assert not (p / ".frontier-node.json").exists()
    assert not GlobalRegistry().home.exists()


def test_policy_retries_on_local_writes_without_reviving(tmp_path, capsys):
    registry = GlobalRegistry()
    project = tmp_path / 'example'
    registry.set_policy('off')
    scaffold.scaffold_project(project)
    registry.set_policy('exclude', project)
    registry.set_policy('on')
    item = task_context.create_work_item(project, 'W-demo', '示例', '需求', '')
    assert not registry.database_path.exists() and not (project / '.frontier-node.json').exists()
    with pytest.raises(ValueError, match='排除'):
        registry.reconcile(project)
    registry.set_policy('include', project)
    task_context.list_work_items(project)
    assert not registry.database_path.exists()
    task_context.set_status(project, item.name, 'in_progress')
    identifier = registry.overview()['items'][0]['workflow_id']
    registry.set_policy('exclude', project)
    assert registry.overview()['total'] == 1
    registry.set_policy('include', project)
    registry.unregister(identifier)
    task_context.set_status(project, item.name, 'completed')
    assert '墓碑' in capsys.readouterr().err and registry.overview()['total'] == 0


def test_first_activity_retries_after_central_failure(tmp_path, capsys):
    project = tmp_path / 'example'
    registry = GlobalRegistry()
    registry.set_policy('off')
    scaffold.scaffold_project(project)
    item = task_context.create_work_item(project, 'W-demo', '示例', '需求', '')
    registry.set_policy('on')
    orphan = registry.home / 'unexpected'
    orphan.write_text('未确认的旧数据')
    task_context.set_status(project, item.name, 'in_progress')
    assert '登记待补' in capsys.readouterr().err and not registry.database_path.exists()
    orphan.rename(tmp_path / 'preserved')
    evidence = item / 'work-item.md'
    light_cli.record(project, item.name, '2026-12-12', '进展', 'in_progress', evidence.relative_to(project), 1, 1)
    assert registry.overview()['total'] == 1


def test_concurrent_clean_first_use_and_partial_adoption(tmp_path, monkeypatch, capsys):
    registry = GlobalRegistry()
    projects = [tmp_path / ('example-' + str(index)) for index in range(5)]
    with monkeypatch.context() as context:
        context.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
        for project in projects:
            scaffold.scaffold_project(project)
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert all(result['status'] == 'registered' for result in executor.map(registry.automatic, projects[:2]))
    (projects[3] / '.agent-workflow/WORKFLOW_VERSION').write_text('6\n')
    assert global_registry_cli.main(['--json', 'adopt', *map(str, projects[2:4])]) == 1
    result = json.loads(capsys.readouterr().out)
    assert len(result['gaps']) == 1 and registry.overview()['total'] == 3
    assert all(not (project / '.frontier-node.json').exists() for project in projects[3:])


def test_v03_unchanged_explicit_upgrade_does_not_register(tmp_path, monkeypatch):
    p = tmp_path / '已启用但未登记'
    with monkeypatch.context() as patch:
        patch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
        scaffold.scaffold_project(p, capabilities=['core', 'work-items', 'global-registry'])
    before = snapshot(p)
    plan = unified_upgrade.build_plan(project=p)
    result = unified_upgrade.apply_plan(plan, p, None, None, False, True, False)
    assert result['results']['project']['transaction_status'] == 'unchanged'
    assert snapshot(p) == before
    assert not GlobalRegistry().home.exists()
