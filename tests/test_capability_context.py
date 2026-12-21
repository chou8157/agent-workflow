import json
from pathlib import Path
import sys
import hashlib
import os
import subprocess

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent-workflow" / "scripts"))
import capability_context


SCRIPT = Path(__file__).parents[1] / "agent-workflow" / "scripts" / "capability_context.py"
SCRIPTS = SCRIPT.parent


def tree_snapshot(root):
    """同时观察内容、文件时间和目录/链接身份，不忽略任务或相邻资料。"""
    result = {}
    for path in sorted(root.rglob("*")):
        rel = str(path.relative_to(root))
        if path.is_symlink():
            result[rel] = ("link", os.readlink(path))
        elif path.is_dir():
            result[rel] = ("directory",)
        else:
            result[rel] = ("file", hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
    return result


def put_manifest(project, data):
    path = project / ".agent-workflow/.capabilities.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else (json.dumps(data, ensure_ascii=False) + "\n").encode())
    return path


def cli(script, project, *args):
    return subprocess.run([sys.executable, "-B", str(SCRIPTS / script), str(project), *args], capture_output=True, text=True)


BAD_MANIFESTS = [
    pytest.param({"version": 1}, id="missing-enabled"),
    pytest.param([], id="array-root"), pytest.param(None, id="null-root"),
    pytest.param({"enabled": None}, id="null-enabled"),
    pytest.param({"enabled": "core"}, id="string-enabled"),
    pytest.param({"enabled": [{}]}, id="object-element"),
    pytest.param({"enabled": [1]}, id="number-element"),
    pytest.param({"enabled": ["unknown"]}, id="unknown-element"),
    pytest.param(b"{", id="bad-json"), pytest.param(b"\xff", id="bad-utf8"),
    *[pytest.param({"version": version, "enabled": ["core", "work-items"]}, id="version-" + repr(version))
      for version in (2, True, "1", None)],
]


@pytest.mark.parametrize("data", BAD_MANIFESTS)
def test_phase1_read_rejects_invalid_configuration_without_writes(tmp_path, data):
    path = put_manifest(tmp_path, data)
    before = tree_snapshot(tmp_path)
    with pytest.raises(ValueError, match=r"\.capabilities\.json"):
        capability_context.read_state(tmp_path)
    assert tree_snapshot(tmp_path) == before
    assert path.exists()


@pytest.mark.parametrize("data", [
    {"enabled": []}, {"enabled": ["delivery", "core", "delivery"]},
    {"version": 1, "enabled": ["core"], "profile": None, "custom": {"中文": [None, 1]}},
])
def test_phase1_normal_read_preserves_legacy_shape_order_and_metadata(tmp_path, data):
    put_manifest(tmp_path, data)
    before = tree_snapshot(tmp_path)
    assert capability_context.read_state(tmp_path) == data
    assert tree_snapshot(tmp_path) == before


def test_phase1_normal_missing_manifest_read_is_not_initialization(tmp_path):
    assert capability_context.read_state(tmp_path) == {"version": 1, "enabled": []}
    assert tree_snapshot(tmp_path) == {}


@pytest.mark.parametrize("data", BAD_MANIFESTS)
@pytest.mark.parametrize("entry", ["enable", "write", "check", "fix", "list-cli", "enable-cli", "check-cli", "fix-cli", "upgrade"])
def test_phase1_invalid_configuration_is_rejected_before_any_write(tmp_path, data, entry):
    import check_workflow
    import upgrade_workflow
    put_manifest(tmp_path, data)
    (tmp_path / "用户资料.md").write_text("已有事实\n", encoding="utf-8")
    before = tree_snapshot(tmp_path)
    if entry in ("enable", "write", "fix"):
        with pytest.raises(ValueError, match=r"\.capabilities\.json"):
            if entry == "enable":
                capability_context.enable(tmp_path, ["delivery"])
            elif entry == "write":
                capability_context.write_state(tmp_path, ["core"])
            else:
                check_workflow.fix_low_risk(tmp_path)
    elif entry == "check":
        errors = [issue for issue in check_workflow.check_project(tmp_path) if issue.code == "invalid_capabilities"]
        assert len(errors) == 1 and errors[0].severity == "error" and not errors[0].auto_fixable
    elif entry in ("list-cli", "enable-cli"):
        result = cli("capability_context.py", tmp_path, *( ["list"] if entry == "list-cli" else ["enable", "delivery"]))
        assert result.returncode == 2
        assert ".capabilities.json" in result.stderr and "Traceback" not in result.stderr
    elif entry in ("check-cli", "fix-cli"):
        result = cli("check_workflow.py", tmp_path, "--json", *(["--fix-low-risk"] if entry == "fix-cli" else []))
        assert result.returncode == 1, result.stderr
        payload = json.loads(result.stdout)
        assert set(payload) == {"ok", "project", "issues"} and payload["ok"] is False
        assert any(issue["code"] == "invalid_capabilities" and not issue["auto_fixable"] for issue in payload["issues"])
    else:
        plan = upgrade_workflow.build_upgrade_plan(tmp_path)
        assert plan["conflicts"] and not plan["can_apply"]
        assert not upgrade_workflow.apply_safe_upgrade(tmp_path)["applied"]
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("has_version", [False, True])
@pytest.mark.parametrize("entry", ["enable", "write", "overwrite"])
def test_phase1_update_preserves_unowned_metadata(tmp_path, has_version, entry):
    import scaffold_workflow
    scaffold_workflow.scaffold_project(tmp_path)
    data = {"profile": {"initial": "minimum"}, "enabled": ["core", "work-items"],
            "inferred_from": "用户记录", "custom": {"中文": [1, None, {"flag": True}]}, "nullable": None}
    if has_version:
        data["version"] = 1
    manifest = put_manifest(tmp_path, data)
    expected = dict(data)
    if entry == "enable":
        capability_context.enable(tmp_path, ["delivery"])
        expected["enabled"] = ["core", "work-items", "evidence", "delivery"]
    elif entry == "write":
        capability_context.write_state(tmp_path, ["core", "evidence", "delivery"])
        expected["enabled"] = ["core", "evidence", "delivery"]
    else:
        scaffold_workflow.scaffold_project(tmp_path, overwrite=True, capabilities=["delivery"])
        expected.update(profile="minimum", enabled=["core", "evidence", "delivery"])
    assert json.loads(manifest.read_text()) == expected


def test_phase1_repeated_enable_and_direct_write_leave_manifest_untouched(tmp_path):
    capability_context.enable(tmp_path, ["delivery"])
    before = tree_snapshot(tmp_path)
    assert capability_context.enable(tmp_path, ["delivery"]) == []
    capability_context.write_state(tmp_path, ["core", "evidence", "delivery"])
    assert tree_snapshot(tmp_path) == before


# 独立预期来自定稿能力表，不调用闭包或生产路径表生成正确答案。
PROFILE_EXPECTED = {
    "minimum": {"core", "work-items"},
    "standard": {"core", "work-items", "decisions", "knowledge", "evidence", "delivery"},
    "advanced": {"core", "work-items", "decisions", "contracts", "knowledge", "evidence", "delivery", "audit", "shared-workflow"},
}
EXTRA_EXPECTED = {
    "core": {"core"}, "work-items": {"core", "work-items"}, "decisions": {"core", "decisions"},
    "contracts": {"core", "contracts"}, "knowledge": {"core", "knowledge"}, "evidence": {"core", "evidence"},
    "delivery": {"core", "evidence", "delivery"}, "audit": {"core", "evidence", "decisions", "audit"},
    "shared-workflow": {"core", "shared-workflow"},
}
OPTIONAL_PATHS = {
    "work-items": "30-records/work-items/README.md", "decisions": "30-records/decision-log.md",
    "knowledge": "10-project/overview.md", "contracts": "10-project/architecture.md",
    "evidence": "30-records/validation-log.md", "delivery": "30-records/delivery", "audit": "20-gates",
}


@pytest.mark.parametrize("profile", PROFILE_EXPECTED)
@pytest.mark.parametrize("extra", list(EXTRA_EXPECTED) + [None, "delivery+audit", "audit+audit"])
def test_phase1_cli_adds_capabilities_to_profile(tmp_path, profile, extra):
    extras = extra.split("+") if extra else []
    args = ["--profile", profile]
    expected = set(PROFILE_EXPECTED[profile])
    for name in extras:
        args += ["--capability", name]
        expected |= EXTRA_EXPECTED[name]
    result = cli("scaffold_workflow.py", tmp_path, *args)
    assert result.returncode == 0, result.stderr
    data = capability_context.read_state(tmp_path)
    assert set(data["enabled"]) == expected and len(data["enabled"]) == len(expected)
    assert data["profile"] == profile
    for cap, path in OPTIONAL_PATHS.items():
        assert (tmp_path / ".agent-workflow" / path).exists() == (cap in expected)


@pytest.mark.parametrize("profile", PROFILE_EXPECTED)
@pytest.mark.parametrize("capabilities", [None, [], ["delivery"]])
def test_phase1_normal_api_keeps_exact_nonempty_and_profile_fallback(tmp_path, profile, capabilities):
    import scaffold_workflow
    scaffold_workflow.scaffold_project(tmp_path, profile=profile, capabilities=capabilities)
    expected = {"core", "evidence", "delivery"} if capabilities else PROFILE_EXPECTED[profile]
    assert set(capability_context.read_state(tmp_path)["enabled"]) == expected


@pytest.mark.parametrize("data", BAD_MANIFESTS)
@pytest.mark.parametrize("overwrite", [False, True])
def test_phase1_scaffold_invalid_manifest_has_no_partial_writes(tmp_path, data, overwrite):
    import scaffold_workflow
    put_manifest(tmp_path, data)
    (tmp_path / "AGENTS.md").write_text("用户入口，没有工作流导航。", encoding="utf-8")
    before = tree_snapshot(tmp_path)
    with pytest.raises(ValueError, match=r"\.capabilities\.json"):
        scaffold_workflow.scaffold_project(tmp_path, overwrite=overwrite)
    result = cli("scaffold_workflow.py", tmp_path, *(["--overwrite"] if overwrite else []))
    assert result.returncode == 2 and "Traceback" not in result.stderr
    assert ".capabilities.json" in result.stderr
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("with_agents", [False, True])
@pytest.mark.parametrize("kwargs", [{"profile": "unknown"}, {"capabilities": ["unknown"]}, {"capabilities": [{}]}])
def test_phase1_bad_scaffold_arguments_reject_before_mkdir_or_suggestion(tmp_path, with_agents, kwargs):
    import scaffold_workflow
    project = tmp_path / "new"
    if with_agents:
        project.mkdir()
        (project / "AGENTS.md").write_text("用户入口", encoding="utf-8")
    before = tree_snapshot(tmp_path)
    with pytest.raises(ValueError):
        scaffold_workflow.scaffold_project(project, **kwargs)
    assert tree_snapshot(tmp_path) == before


def test_phase1_bad_cli_capability_has_no_partial_project(tmp_path):
    before = tree_snapshot(tmp_path)
    result = cli("scaffold_workflow.py", tmp_path / "new", "--capability", "unknown")
    assert result.returncode == 2 and "Traceback" not in result.stderr
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("first,next_profile,exit_code", [("minimum", "minimum", 0), ("standard", "minimum", 0), ("minimum", "standard", 2)])
def test_phase1_new_contract_existing_initialization_never_fills_or_expands(tmp_path, first, next_profile, exit_code):
    import scaffold_workflow
    scaffold_workflow.scaffold_project(tmp_path, profile=first)
    (tmp_path / ".agent-workflow/README.md").unlink()
    before = tree_snapshot(tmp_path)
    if exit_code == 0:
        written, warnings = scaffold_workflow.scaffold_project(tmp_path, profile=next_profile)
        assert written == [] and any("已初始化" in message for message in warnings)
    else:
        with pytest.raises(ValueError, match="enable"):
            scaffold_workflow.scaffold_project(tmp_path, profile=next_profile)
    result = cli("scaffold_workflow.py", tmp_path, "--profile", next_profile)
    assert result.returncode == exit_code and "已初始化" in result.stderr
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("layout", ["legacy", "residue", "root-file", "root-link", "manifest-directory", "manifest-link", "manifest-broken-link"])
def test_phase1_new_contract_nonempty_or_conflicting_workflow_is_preserved(tmp_path, layout):
    import scaffold_workflow
    project = tmp_path / "project"
    project.mkdir()
    workflow = project / ".agent-workflow"
    outside = tmp_path / "outside"
    outside.mkdir()
    if layout == "root-file":
        workflow.write_text("用户文件", encoding="utf-8")
    elif layout == "root-link":
        workflow.symlink_to(outside, target_is_directory=True)
    else:
        workflow.mkdir()
        manifest = workflow / ".capabilities.json"
        if layout == "manifest-directory":
            manifest.mkdir()
        elif layout.startswith("manifest-"):
            target = outside / "manifest.json"
            if layout == "manifest-link":
                target.write_text('{"enabled": ["core", "work-items"]}')
            manifest.symlink_to(target)
        else:
            (workflow / ("README.md" if layout == "legacy" else "unknown.txt")).write_text("保留原内容", encoding="utf-8")
    before = tree_snapshot(tmp_path)
    with pytest.raises(ValueError):
        scaffold_workflow.scaffold_project(project)
    result = cli("scaffold_workflow.py", project)
    assert result.returncode == 2 and "Traceback" not in result.stderr
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("layout", ["new", "only-agents", "empty-workflow"])
def test_phase1_normal_initialization_and_shared_branch_remain_available(tmp_path, layout):
    project = tmp_path / "new"
    if layout == "only-agents":
        project.mkdir()
        (project / "AGENTS.md").write_text("用户入口", encoding="utf-8")
    elif layout == "empty-workflow":
        (project / ".agent-workflow").mkdir(parents=True)
    assert cli("scaffold_workflow.py", project).returncode == 0
    assert capability_context.read_state(project)["enabled"] == ["core", "work-items"]
    if layout == "only-agents":
        assert (project / "AGENTS.md").read_text(encoding="utf-8") == "用户入口"
        assert (project / "AGENTS.md.agent-workflow-suggestion").is_file()
    shared = tmp_path / "shared"
    assert cli("scaffold_workflow.py", shared, "--shared", "--capability", "unknown").returncode == 0
    assert (shared / ".agent-workflow-shared").is_dir()
    assert not (shared / ".agent-workflow").exists()


@pytest.mark.parametrize("profile", PROFILE_EXPECTED)
def test_phase1_normal_task_activity_enable_check_upgrade_chain(tmp_path, profile):
    import check_workflow
    import task_context
    import upgrade_workflow
    import unified_upgrade
    from experiments.frontier import activity_closeout
    project = tmp_path / "project"
    neighbor = tmp_path / "相邻项目.md"
    neighbor.write_text("保留相邻事实", encoding="utf-8")
    assert cli("scaffold_workflow.py", project, "--profile", profile).returncode == 0
    assert cli("task_context.py", project, "create", "W-phase1", "--title", "主链测试样例").returncode == 0
    task_context.set_status(project, "W-phase1", "in_progress")
    item = project / ".agent-workflow/30-records/work-items/W-phase1"
    validation = item / "validation-log.md"
    validation.write_text("# 测试样例\n已确认任务创建成功。\n", encoding="utf-8")
    ref = activity_closeout.evidence_ref(project, str(validation.relative_to(project)), 2, 2, hash_scope="lines")
    activity_closeout.append_activity(project, "W-phase1", {
        "id": "phase1-test", "date": "2026-12-02", "summary": "测试样例任务已创建",
        "status": "completed", "evidence_refs": [ref],
    })
    task_context.set_status(project, "W-phase1", "completed")
    before = tree_snapshot(tmp_path)
    capability_context.enable(project, ["delivery", "audit"])
    after = tree_snapshot(tmp_path)
    allowed_new = {
        "project/.agent-workflow/30-records/validation-log.md", "project/.agent-workflow/30-records/risk-log.md",
        "project/.agent-workflow/30-records/decision-log.md", "project/.agent-workflow/20-gates",
        "project/.agent-workflow/20-gates/quality-gates.md", "project/.agent-workflow/20-gates/task-gates.md",
        "project/.agent-workflow/20-gates/safety-gates.md", "project/.agent-workflow/30-records/delivery",
        "project/.agent-workflow/30-records/delivery/staging", "project/.agent-workflow/30-records/delivery/staging/README.md",
        "project/.agent-workflow/30-records/delivery/published", "project/.agent-workflow/30-records/delivery/published/README.md",
        "project/.agent-workflow/30-records/delivery/archive", "project/.agent-workflow/30-records/delivery/archive/README.md",
    }
    assert set(after) - set(before) <= allowed_new
    for path, identity in before.items():
        if path != "project/.agent-workflow/.capabilities.json":
            assert after[path] == identity, path
    assert task_context.read_state(item)["activity_records"][0]["id"] == "phase1-test"
    assert check_workflow.check_project(project) == []
    assert check_workflow.check_project(project, require_work_items=True) == []
    readonly = tree_snapshot(tmp_path)
    assert cli("capability_context.py", project, "list").returncode == 0
    plan = upgrade_workflow.build_upgrade_plan(project)
    assert not any(action["action"] == "write_capabilities" for action in plan["safe_actions"])
    assert unified_upgrade.summarize(unified_upgrade.build_plan(project=project))["status"] != "blocked"
    assert tree_snapshot(tmp_path) == readonly


def test_phase2_fix_without_manifest_is_readonly_and_empty_enabled_stays_valid(tmp_path):
    import check_workflow
    project = tmp_path / "legacy"
    project.mkdir()
    before = tree_snapshot(project)
    # 第二阶段明确的新契约：缺少清单/工作流时引导初始化或升级，不盲目补结构。
    check_workflow.fix_low_risk(project)
    assert tree_snapshot(project) == before
    assert not (project / ".agent-workflow").exists()
    put_manifest(tmp_path / "empty", {"enabled": []})
    assert not any(i.code == "invalid_capabilities" for i in check_workflow.check_project(tmp_path / "empty"))


@pytest.mark.parametrize("names,profile", [(["unknown"], None), ([{}], None), ([], "unknown"), ([], "")])
def test_phase1_enable_preflights_requested_parameters(tmp_path, names, profile):
    before = tree_snapshot(tmp_path)
    with pytest.raises(ValueError):
        capability_context.enable(tmp_path / "new", names, profile)
    assert tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("enabled", [None, "core", [{}], ["unknown"]])
def test_phase1_direct_writer_rejects_bad_new_enabled_before_mkdir(tmp_path, enabled):
    before = tree_snapshot(tmp_path)
    with pytest.raises(ValueError, match="enabled"):
        capability_context.write_state(tmp_path / "new", enabled)
    assert tree_snapshot(tmp_path) == before


def test_phase1_new_contract_writer_snapshot_is_preserved_and_profile_enable_only_adds(tmp_path):
    data = {"enabled": ["core", "work-items"], "profile": "minimum", "custom": [None, {"中文": True}]}
    put_manifest(tmp_path, data)
    original = json.loads(json.dumps(data))
    capability_context.write_state(tmp_path, ["core", "work-items", "contracts"], state=data)
    assert data == original
    capability_context.enable(tmp_path, [], profile="standard")
    expected = {"core", "work-items", "contracts", "decisions", "knowledge", "evidence", "delivery"}
    updated = capability_context.read_state(tmp_path)
    assert set(updated["enabled"]) == expected
    assert updated["profile"] == "minimum" and updated["custom"] == data["custom"]
    before = tree_snapshot(tmp_path)
    with pytest.raises(ValueError):
        capability_context.write_state(tmp_path, ["core"], state={"version": 2, "enabled": []})
    assert tree_snapshot(tmp_path) == before


def test_phase1_overwrite_cli_preserves_metadata_and_selected_template_scope(tmp_path):
    import scaffold_workflow
    scaffold_workflow.scaffold_project(tmp_path)
    manifest = put_manifest(tmp_path, {"version": 1, "profile": "minimum", "enabled": ["core", "work-items"], "custom": None})
    readme = tmp_path / ".agent-workflow/README.md"
    readme.write_text("准备显式替换的模板正文", encoding="utf-8")
    other = tmp_path / ".agent-workflow/10-project/architecture.md"
    other.parent.mkdir(parents=True)
    other.write_text("不在本次请求范围", encoding="utf-8")
    outside = tmp_path / "AGENTS.md"
    before_agents = outside.read_bytes()
    result = cli("scaffold_workflow.py", tmp_path, "--overwrite", "--profile", "standard", "--capability", "audit")
    assert result.returncode == 0, result.stderr
    data = json.loads(manifest.read_text())
    assert set(data["enabled"]) == {"core", "work-items", "decisions", "knowledge", "evidence", "delivery", "audit"}
    assert data["profile"] == "standard" and data["custom"] is None and data["version"] == 1
    assert "准备显式替换" not in readme.read_text(encoding="utf-8")
    assert other.read_text(encoding="utf-8") == "不在本次请求范围"
    assert outside.read_bytes() == before_agents


def test_phase1_new_contract_manifest_only_initialization_is_success_without_repair(tmp_path):
    import scaffold_workflow
    put_manifest(tmp_path, {"enabled": ["core", "work-items"]})
    before = tree_snapshot(tmp_path)
    written, warnings = scaffold_workflow.scaffold_project(tmp_path)
    assert not written and warnings
    assert tree_snapshot(tmp_path) == before


def test_dependency_closure_and_profile():
    m = capability_context
    assert m.closure(["delivery"]) == ["core", "evidence", "delivery"]
    assert m.closure(m.PROFILES["minimum"]) == ["core", "work-items"]


def test_enable_is_non_destructive(tmp_path):
    m = capability_context
    root = tmp_path / ".agent-workflow"
    root.mkdir()
    existing = root / "README.md"
    existing.write_text("用户内容\n", encoding="utf-8")
    added = m.enable(tmp_path, ["delivery"])
    assert added == ["core", "evidence", "delivery"]
    assert existing.read_text(encoding="utf-8") == "用户内容\n"
    state = json.loads((root / ".capabilities.json").read_text(encoding="utf-8"))
    assert state["enabled"] == added


def test_unknown_capability_rejected(tmp_path):
    m = capability_context
    try:
        m.enable(tmp_path, ["unknown"])
    except ValueError as exc:
        assert "未知能力" in str(exc)
    else:
        raise AssertionError("应拒绝未知能力")


def test_scaffold_capability_includes_dependencies(tmp_path):
    import scaffold_workflow
    scaffold_workflow.scaffold_project(tmp_path, capabilities=["delivery"])
    state = json.loads((tmp_path / ".agent-workflow" / ".capabilities.json").read_text(encoding="utf-8"))
    assert state["enabled"] == ["core", "evidence", "delivery"]


def test_scaffold_and_enable_share_the_same_capability_schema(tmp_path):
    import scaffold_workflow
    assert capability_context.CAPABILITIES.keys() == scaffold_workflow.CAPABILITY_PATHS.keys()
    assert capability_context.CAPABILITIES["evidence"]["paths"] == scaffold_workflow.CAPABILITY_PATHS["evidence"]
    scaffold_workflow.scaffold_project(tmp_path, capabilities=["evidence"])
    capability_context.enable(tmp_path, ["delivery"])
    root = tmp_path / ".agent-workflow"
    assert (root / "30-records" / "validation-log.md").is_file()
    assert (root / "30-records" / "delivery").is_dir()


def test_advanced_project_remains_recognized_by_upgrade_and_check(tmp_path):
    import check_workflow
    import scaffold_workflow
    import upgrade_workflow
    scaffold_workflow.scaffold_project(tmp_path, profile="advanced")
    manifest = tmp_path / ".agent-workflow" / ".capabilities.json"
    original = manifest.read_bytes()
    (tmp_path / ".agent-workflow" / "WORKFLOW_VERSION").write_text("5\n", encoding="utf-8")
    upgraded = upgrade_workflow.apply_safe_upgrade(tmp_path)
    assert upgraded["runtime_ready"] is True
    assert manifest.read_bytes() == original
    assert not check_workflow.check_project(tmp_path, require_work_items=True)


def test_global_registry_enable_contract_and_cli_warning(tmp_path, monkeypatch):
    import scaffold_workflow
    from experiments.frontier.global_registry import GlobalRegistry
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(tmp_path / "central"))
    GlobalRegistry().home.mkdir()
    orphan = GlobalRegistry().database_path
    orphan.write_bytes(b"orphan")
    project = tmp_path / "project"; scaffold_workflow.scaffold_project(project)
    warnings = []
    assert capability_context.enable(project, ["global-registry"], warnings=warnings) == ["global-registry"]
    assert warnings and "登记待补" in warnings[0]
    assert orphan.read_bytes() == b"orphan" and not GlobalRegistry().config_path.exists()
    before = tree_snapshot(project)
    assert capability_context.enable(project, ["global-registry"], warnings=[]) == []
    assert tree_snapshot(project) == before
    another = tmp_path / "another"; scaffold_workflow.scaffold_project(another)
    result = cli("capability_context.py", another, "enable", "global-registry")
    assert result.returncode == 0 and "已启用" in result.stdout and "登记待补" in result.stderr
