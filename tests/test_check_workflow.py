"""第二阶段 2A：独立写集、正常对照和已确认的新检查契约。"""

import json
from pathlib import Path
import shutil
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent-workflow/scripts"))
import check_workflow as checker
import scaffold_workflow as scaffold
import task_context as task
import upgrade_workflow as upgrade
from test_capability_context import tree_snapshot, cli


def project(tmp_path, profile="minimum", capabilities=None):
    root = tmp_path / "project"
    scaffold.scaffold_project(root, profile=profile, capabilities=capabilities)
    return root, root / ".agent-workflow"


def remove(path):
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


@pytest.mark.parametrize("profile,missing,allowed", [
    ("minimum", "30-records/work-items/README.md", {"30-records/work-items/README.md"}),
    ("standard", "30-records/delivery", {
        "30-records/delivery", "30-records/delivery/staging", "30-records/delivery/staging/README.md",
        "30-records/delivery/published", "30-records/delivery/published/README.md",
        "30-records/delivery/archive", "30-records/delivery/archive/README.md"}),
    ("advanced", "20-gates", {"20-gates", "20-gates/quality-gates.md",
        "20-gates/task-gates.md", "20-gates/safety-gates.md"}),
])
@pytest.mark.parametrize("entry", ["api", "cli"])
def test_defect_repair_matches_enabled_paths(tmp_path, profile, missing, allowed, entry):
    root, wf = project(tmp_path, profile)
    item = task.create_work_item(root, "W-preserve", "保留历史", "任务", "")
    task.set_status(root, "W-preserve", "in_progress")
    task.set_status(root, "W-preserve", "completed")
    (item / "validation-log.md").write_text("已确认的既有证据\n", encoding="utf-8")
    (tmp_path / "邻居.md").write_text("相邻资料", encoding="utf-8")
    remove(wf / missing)
    before = tree_snapshot(tmp_path)
    issues = checker.check_project(root)
    assert any(i.path == ".agent-workflow/" + missing and i.auto_fixable for i in issues)
    if entry == "api":
        assert checker.fix_low_risk(root) is None
    else:
        result = cli("check_workflow.py", root, "--fix-low-risk", "--json")
        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads(result.stdout)["ok"] is True
    after = tree_snapshot(tmp_path)
    assert set(after) - set(before) == {"project/.agent-workflow/" + p for p in allowed}
    assert all(after[p] == value for p, value in before.items())
    assert checker.check_project(root, True) == []
    checker.fix_low_risk(root, True)
    assert tree_snapshot(tmp_path) == after


@pytest.mark.parametrize("profile", ["minimum", "standard", "advanced"])
def test_normal_profiles_check_readonly(tmp_path, profile):
    root, _ = project(tmp_path, profile)
    before = tree_snapshot(root)
    assert checker.check_project(root) == checker.check_project(root, True) == []
    assert tree_snapshot(root) == before


@pytest.mark.parametrize("caps", [None, ["core"], ["work-items"], ["delivery"], ["audit"]])
def test_defect_healthy_exact_capabilities_fix_does_not_expand(tmp_path, caps):
    root, _ = project(tmp_path, capabilities=caps)
    before = tree_snapshot(root)
    times = {str(p): p.stat().st_mtime_ns for p in [root] + list(root.rglob("*"))}
    assert checker.fix_low_risk(root) is None
    assert checker.check_project(root) == []
    assert tree_snapshot(root) == before
    assert {str(p): p.stat().st_mtime_ns for p in [root] + list(root.rglob("*"))} == times


def test_defect_missing_records_directory_only_restores_enabled_children(tmp_path):
    root, wf = project(tmp_path)
    remove(wf / "30-records")
    before = tree_snapshot(root)
    checker.fix_low_risk(root)
    after = tree_snapshot(root)
    assert set(after) - set(before) == {
        ".agent-workflow/30-records", ".agent-workflow/30-records/current-status.md",
        ".agent-workflow/30-records/work-items", ".agent-workflow/30-records/work-items/README.md"}
    assert checker.check_project(root, True) == []
    assert all(after[p] == value for p, value in before.items())


def test_contract_existing_internal_module_files_are_not_a_new_audit(tmp_path):
    root, wf = project(tmp_path, "advanced")
    (wf / "30-records/delivery/published/README.md").unlink()
    (wf / "20-gates/quality-gates.md").unlink()
    before = tree_snapshot(root)
    assert checker.check_project(root) == []
    checker.fix_low_risk(root)
    assert tree_snapshot(root) == before


def test_contract_file_appearing_after_precheck_is_never_overwritten(tmp_path, monkeypatch):
    root, wf = project(tmp_path)
    path = wf / "30-records/work-items/README.md"
    path.unlink()
    original_open = Path.open

    def concurrent_open(self, mode="r", *args, **kwargs):
        if self == path and mode == "xb":
            with original_open(path, "wb") as stream:
                stream.write(b"another-writer")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", concurrent_open)
    with pytest.raises(FileExistsError):
        checker.fix_low_risk(root)
    assert path.read_bytes() == b"another-writer"


def test_contract_checker_uses_authoritative_reader_errors(tmp_path, monkeypatch):
    root, _ = project(tmp_path)
    item = task.create_work_item(root, "W-reader", "读取异常", "任务", "")
    calls = []

    def denied(path):
        calls.append(path)
        raise PermissionError("模拟状态文件无法读取")

    monkeypatch.setattr(task, "read_state", denied)
    before = tree_snapshot(root)
    issues = checker.check_project(root)
    assert calls == [item]
    assert issues[0].code == "invalid_work_item_state" and "无法读取" in issues[0].message
    assert tree_snapshot(root) == before


def test_contract_empty_enabled_does_not_enable_core_or_strict_items(tmp_path):
    root, wf = project(tmp_path)
    (wf / ".capabilities.json").write_text('{"enabled": [], "custom": "保持"}', encoding="utf-8")
    remove(wf / "30-records/work-items")
    before = tree_snapshot(root)
    assert checker.check_project(root) == []
    strict = checker.check_project(root, True)
    assert any(i.code == "missing_work_items" and not i.auto_fixable for i in strict)
    checker.fix_low_risk(root, True)
    assert tree_snapshot(root) == before


def test_defect_missing_status_gets_neutral_complete_skeleton(tmp_path):
    root, wf = project(tmp_path)
    status = wf / "30-records/current-status.md"
    status.unlink()
    before = tree_snapshot(root)
    checker.fix_low_risk(root)
    text = status.read_text(encoding="utf-8")
    for field in ("project_status", "current_phase", "primary_work_item", "updated_at"):
        assert field + ": 待补充" in text
    assert "仅恢复结构" in text and "事实待核对" in text
    assert checker.check_project(root, True) == []
    after = tree_snapshot(root)
    assert set(after) - set(before) == {".agent-workflow/30-records/current-status.md"}
    assert all(after[p] == value for p, value in before.items())


@pytest.mark.parametrize("version", [None, "5\n", "999\n", "unknown\n", "06\n"])
def test_contract_version_requires_upgrade_and_zero_repair(tmp_path, version):
    root, wf = project(tmp_path)
    path = wf / "WORKFLOW_VERSION"
    path.unlink() if version is None else path.write_text(version, encoding="utf-8")
    (wf / "30-records/work-items/README.md").unlink()
    before = tree_snapshot(root)
    issues = checker.check_project(root)
    assert issues and not any(i.auto_fixable for i in issues)
    assert any("升级" in i.message for i in issues)
    assert checker.fix_low_risk(root) is None
    result = cli("check_workflow.py", root, "--fix-low-risk", "--json")
    assert result.returncode == 1
    assert tree_snapshot(root) == before


@pytest.mark.parametrize("absent_workflow", [False, True])
def test_contract_missing_manifest_or_workflow_cannot_be_initialized_by_fix(tmp_path, absent_workflow):
    root, wf = project(tmp_path)
    remove(wf if absent_workflow else wf / ".capabilities.json")
    before = tree_snapshot(root)
    assert not any(i.auto_fixable for i in checker.check_project(root, True))
    checker.fix_low_risk(root, True)
    assert tree_snapshot(root) == before


@pytest.mark.parametrize("kind", ["file-as-directory", "directory-as-file", "link-ancestor", "dangling-link"])
@pytest.mark.parametrize("root_alias", [False, True])
def test_defect_unsafe_path_blocks_entire_repair(tmp_path, kind, root_alias):
    root, wf = project(tmp_path, "standard")
    entry_root = root
    if root_alias:
        entry_root = tmp_path / "project-alias"
        entry_root.symlink_to(root, target_is_directory=True)
    missing = wf / "README.md"
    missing.unlink()
    if kind == "file-as-directory":
        path = wf / "30-records/delivery"
        remove(path)
        path.write_text("用户内容", encoding="utf-8")
    elif kind == "directory-as-file":
        path = wf / "30-records/current-status.md"
        path.unlink()
        path.mkdir()
    else:
        path = wf / "00-core"
        remove(path)
        target = tmp_path / "outside"
        if kind == "link-ancestor":
            target.mkdir()
            (target / "用户.md").write_text("外部资料", encoding="utf-8")
        path.symlink_to(target, target_is_directory=True)
    before = tree_snapshot(tmp_path)
    issues = checker.check_project(entry_root)
    assert any(i.code in ("unsafe_workflow_path", "workflow_path_conflict") and str(path.relative_to(root)) in i.path for i in issues)
    assert not any(i.auto_fixable for i in issues)
    with pytest.raises(ValueError):
        checker.fix_low_risk(entry_root)
    result = cli("check_workflow.py", entry_root, "--fix-low-risk", "--json")
    assert result.returncode == 1 and "Traceback" not in result.stderr
    assert tree_snapshot(tmp_path) == before


def test_bug08_project_root_symlink_is_resolved_before_api_check(tmp_path):
    root, wf = project(tmp_path)
    (wf / "README.md").unlink()
    item = task.create_work_item(root, "W-legacy", "旧工作项", "任务", "")
    (item / ".state.json").unlink()
    alias = tmp_path / "project-alias"
    alias.symlink_to(root, target_is_directory=True)
    before = tree_snapshot(tmp_path)

    issues = checker.check_project(alias)
    assert {issue.code for issue in issues} == {"missing_core_file", "missing_work_item_state"}
    assert any(issue.code == "missing_core_file" and issue.path == ".agent-workflow/README.md" for issue in issues)
    assert not any(issue.code == "unsafe_workflow_path" for issue in issues)

    result = cli("check_workflow.py", alias, "--json")
    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert any(issue["code"] == "missing_core_file" for issue in payload["issues"])
    assert any(issue["code"] == "missing_work_item_state" for issue in payload["issues"])
    assert not any(issue["code"] == "unsafe_workflow_path" for issue in payload["issues"])
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("entry", ["plan", "fix"])
def test_bug08_project_root_alias_allows_structure_plan_and_repair(tmp_path, entry):
    root, wf = project(tmp_path)
    missing = wf / "README.md"
    original = missing.read_bytes()
    missing.unlink()
    alias = tmp_path / "project-alias"
    alias.symlink_to(root, target_is_directory=True)
    before = tree_snapshot(tmp_path)

    if entry == "plan":
        issues, actions, _, blocked = checker.structure_plan(alias)
        assert blocked is None
        assert [(issue.code, issue.path) for issue in issues] == [("missing_core_file", ".agent-workflow/README.md")]
        assert [(path, kind) for path, kind, _ in actions] == [(missing, "file")]
        assert tree_snapshot(tmp_path) == before
    else:
        assert checker.fix_low_risk(alias) is None
        assert missing.read_bytes() == original
        assert checker.check_project(alias, True) == []
        after = tree_snapshot(tmp_path)
        assert set(after) - set(before) == {"project/.agent-workflow/README.md"}
        assert all(after[path] == value for path, value in before.items())
        checker.fix_low_risk(alias)
        assert tree_snapshot(tmp_path) == after


@pytest.mark.parametrize("resource", ["missing", "wrong-kind"])
def test_defect_missing_template_is_not_auto_fixable(tmp_path, monkeypatch, resource):
    root, wf = project(tmp_path)
    (wf / "30-records/work-items/README.md").unlink()
    templates = tmp_path / "templates"
    shutil.copytree(scaffold.TEMPLATE_ROOT, templates)
    (templates / ".agent-workflow/30-records/work-items/README.md").unlink()
    if resource == "wrong-kind":
        (templates / ".agent-workflow/30-records/work-items/README.md").mkdir()
    monkeypatch.setattr(scaffold, "TEMPLATE_ROOT", templates)
    before = tree_snapshot(root)
    issues = checker.check_project(root)
    assert any(i.code == "missing_core_file" and not i.auto_fixable and "模板" in i.message for i in issues)
    checker.fix_low_risk(root)
    assert tree_snapshot(root) == before


@pytest.mark.parametrize("field,value", [
    ("updated_at", "not-a-date"), ("parent", 12), ("title", ""), ("created_at", []),
    ("status", []), ("id", "W-wrong"), ("type", None),
])
def test_defect_state_reader_and_checker_reject_same_invalid_fields(tmp_path, field, value):
    root, _ = project(tmp_path)
    item = task.create_work_item(root, "W-state", "状态校验", "任务", "")
    path = item / ".state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    state[field] = value
    path.write_text(json.dumps(state), encoding="utf-8")
    before = tree_snapshot(root)
    with pytest.raises((ValueError, TypeError)):
        task.read_state(item)
    issues = checker.check_project(root)
    assert len(issues) == 1 and issues[0].code == "invalid_work_item_state"
    assert issues[0].path == str(path.relative_to(root))
    assert tree_snapshot(root) == before


@pytest.mark.parametrize("raw", [b"[]", b"null", b"{", b"\xff"])
def test_defect_state_bad_format_is_diagnostic_not_traceback(tmp_path, raw):
    root, _ = project(tmp_path)
    item = task.create_work_item(root, "W-state", "状态校验", "任务", "")
    (item / ".state.json").write_bytes(raw)
    before = tree_snapshot(root)
    with pytest.raises((ValueError, UnicodeError)):
        task.read_state(item)
    result = cli("check_workflow.py", root, "--json")
    assert result.returncode == 1 and "Traceback" not in result.stderr
    assert json.loads(result.stdout)["issues"][0]["code"] == "invalid_work_item_state"
    assert tree_snapshot(root) == before


def test_normal_legacy_unknown_dates_timezone_extensions_are_readonly(tmp_path):
    root, _ = project(tmp_path)
    item = task.create_work_item(root, "W-history", "历史事实", "任务", "")
    path = item / ".state.json"
    state = dict(json.loads(path.read_text(encoding="utf-8")), status="completed", created_at=None,
                 completed_at=None, completed_at_unknown=True, updated_at="2026-10-01T11:12:13+08:00",
                 parent=None, custom={"保留": [1, None]})
    path.write_text(json.dumps(state), encoding="utf-8")
    before = tree_snapshot(root)
    assert task.read_state(item) == state
    assert checker.check_project(root, True) == []
    assert tree_snapshot(root) == before


@pytest.mark.parametrize("manifest", ["enabled", "disabled", "absent"])
@pytest.mark.parametrize("readme", [True, False])
@pytest.mark.parametrize("strict", [False, True])
def test_contract_migration_notice_has_precise_scope(tmp_path, manifest, readme, strict):
    root, wf = project(tmp_path)
    item = task.create_work_item(root, "W-legacy", "旧记录", "任务", "")
    (item / ".state.json").unlink()
    (item / "work-item.md").write_text("# 旧记录\n- 状态：planned\n", encoding="utf-8")
    (wf / "30-records/current-status.md").write_text("# 自定义旧正文\n", encoding="utf-8")
    if manifest == "disabled":
        (wf / ".capabilities.json").write_text('{"enabled":["core"]}', encoding="utf-8")
    elif manifest == "absent":
        (wf / ".capabilities.json").unlink()
    if not readme:
        (wf / "30-records/work-items/README.md").unlink()
    before = tree_snapshot(root)
    issues = checker.check_project(root, strict)
    notices = [i for i in issues if i.code == "missing_work_item_state"]
    assert bool(notices) == (strict or manifest == "enabled")
    if notices:
        assert notices[0].severity == "warning" and not notices[0].auto_fixable
        assert "待迁移" in notices[0].message and "migration-check" in notices[0].message
        assert "旧记录" in notices[0].message
    assert any(i.code == "missing_project_state" for i in issues) == strict
    result = cli("check_workflow.py", root, "--json", *(["--require-work-items"] if strict else []))
    assert json.loads(result.stdout)["ok"] == (not issues)
    assert result.returncode == (1 if issues else 0)
    assert tree_snapshot(root) == before


@pytest.mark.parametrize("legacy_status", ["planned", "completed", "blocked"])
def test_normal_migration_preflight_apply_and_task_chain_preserve_text(tmp_path, legacy_status):
    root, wf = project(tmp_path)
    item = task.create_work_item(root, "W-legacy", "历史任务", "任务", "")
    (item / ".state.json").unlink()
    p = item / "work-item.md"
    text = p.read_text(encoding="utf-8").replace("- 父工作项：无", "- 状态：" + legacy_status + "\n- 父工作项：无")
    if legacy_status == "blocked":
        text += "\n- 阻塞原因：等待已有依赖\n"
    p.write_text(text, encoding="utf-8")
    before = tree_snapshot(root)
    findings = task.migration_report(root)
    assert findings[0]["status"] == legacy_status
    assert tree_snapshot(root) == before
    task.migrate_legacy_items(root)
    state = task.read_state(item)
    assert state["status"] == legacy_status and state["created_at"] is None
    if legacy_status == "completed":
        assert state["completed_at"] is None and state["completed_at_unknown"]
    assert checker.check_project(root, True) == []
    assert cli("task_context.py", root, "show", "W-legacy").returncode == 0
    task.set_status(root, "W-legacy", "in_progress")
    after = tree_snapshot(root)
    assert all(after[p] == identity for p, identity in before.items())


@pytest.mark.parametrize("gap", ["version", "manifest"])
def test_contract_old_structure_can_use_existing_upgrade_path(tmp_path, gap):
    root, wf = project(tmp_path)
    (wf / ("WORKFLOW_VERSION" if gap == "version" else ".capabilities.json")).unlink()
    before = tree_snapshot(root)
    plan = upgrade.build_upgrade_plan(root)
    assert plan["can_apply"]
    assert tree_snapshot(root) == before
    result = upgrade.apply_safe_upgrade(root)
    assert result["applied"]
    assert checker.check_project(root, True) == []
    after = tree_snapshot(root)
    assert all(after[p] == identity for p, identity in before.items())


def test_contract_cli_repairs_structure_but_still_reports_unmigrated_task(tmp_path):
    root, wf = project(tmp_path)
    item = task.create_work_item(root, "W-legacy", "待核对旧任务", "任务", "")
    state = item / ".state.json"
    state.unlink()
    (wf / "30-records/work-items/README.md").unlink()
    before = tree_snapshot(root)
    result = cli("check_workflow.py", root, "--fix-low-risk", "--json")
    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert [i["code"] for i in payload["issues"]] == ["missing_work_item_state"]
    assert not state.exists()
    after = tree_snapshot(root)
    assert set(after) - set(before) == {".agent-workflow/30-records/work-items/README.md"}
    assert all(after[p] == identity for p, identity in before.items())


def test_global_registry_local_anchor_check_does_not_repair_or_read_central(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_WORKFLOW_AUTO_REGISTER", "0")
    import scaffold_workflow
    import check_workflow
    import json
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    central = tmp_path / "central"
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(central))
    project = tmp_path / "project"; scaffold_workflow.scaffold_project(project)
    manifest = project / ".agent-workflow/.capabilities.json"
    value = json.loads(manifest.read_text()); value["enabled"].append("global-registry")
    manifest.write_text(json.dumps(value))
    before = {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()}
    issues = check_workflow.check_project(project)
    gap = next(i for i in issues if i.code == "global_registry_identity_gap")
    assert gap.auto_fixable is False
    check_workflow.fix_low_risk(project)
    assert {str(p.relative_to(project)): p.read_bytes() for p in project.rglob("*") if p.is_file()} == before
    assert not central.exists()
    anchor = project / ".frontier-node.json"
    anchor.write_text(json.dumps({"schema_version": 1, "node_id": "known", "backend": "sqlite", "registry": str(central / "registry.sqlite3")}))
    assert not any(i.code == "global_registry_identity_gap" for i in check_workflow.check_project(project))
    assert not central.exists()
