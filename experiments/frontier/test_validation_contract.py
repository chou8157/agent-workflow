"""用户视角验证契约和已知问题的黑盒回归入口。"""

import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from experiments.frontier import registry_migration, validation_contract, validation_gate, validation_run
from experiments.frontier.global_registry import GlobalRegistry


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(tmp_path / "central"))
    monkeypatch.setenv("AGENT_WORKFLOW_AUTO_REGISTER", "0")


def _manifest(rows):
    lines = [
        "| 路径 | 用户授权 | 用途 | 保留至 | 敏感性 | SHA-256 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    lines.extend("| {} | 用户明确授权 | 历史资料盘点 | 长期 | 内部 | {} |".format(*row) for row in rows)
    return "\n".join(lines) + "\n"


def _workspace(root, name):
    project = root / name
    (project / ".agent-workflow").mkdir(parents=True)
    (project / ".agent-workflow/WORKFLOW_VERSION").write_text("7\n", encoding="utf-8")
    return project


def test_validation_catalog_covers_all_issues_and_user_result_contract():
    scenarios = validation_contract.load_scenarios()
    assert validation_contract.validate_catalog(scenarios) == []
    assert {scenario["issue_id"] for scenario in scenarios} == validation_contract.REQUIRED_ISSUE_IDS
    assert all(len(scenario["input_variants"]) >= 2 for scenario in scenarios)
    assert all(scenario["machine_fields"] for scenario in scenarios)
    assert all(scenario["invariants"] for scenario in scenarios)
    pairs = {scenario["id"]: scenario["pair"] for scenario in scenarios if scenario["pair"]}
    assert pairs["REG-01-allow-archive-marker"] == "REG-01-reject-nested-project"
    assert pairs["REG-01-reject-nested-project"] == "REG-01-allow-archive-marker"


def test_validation_catalog_rejects_a_one_sided_safety_pair():
    scenarios = validation_contract.load_scenarios()
    mutated = copy.deepcopy(scenarios)
    mutated[0]["pair"] = None
    errors = validation_contract.validate_catalog(mutated)
    assert any("不是双向声明" in error for error in errors)


def test_validation_catalog_rejects_missing_user_observable():
    scenarios = validation_contract.load_scenarios()
    mutated = copy.deepcopy(scenarios)
    mutated[0]["observables"] = []
    errors = validation_contract.validate_catalog(mutated)
    assert any("不能为空" in error for error in errors)


def test_validation_catalog_rejects_single_input_variant():
    scenarios = validation_contract.load_scenarios()
    mutated = copy.deepcopy(scenarios)
    mutated[0]["input_variants"] = ["只有一种说法"]
    errors = validation_contract.validate_catalog(mutated)
    assert any("input_variants 至少要有两个不同表达" in error for error in errors)


def test_user_can_inventory_historical_archive_with_agent_workflow_named_folder(tmp_path):
    scripts = registry_migration._upgrade()
    project = _workspace(tmp_path, "project")
    evidence = project / ".agent-workflow/30-records/work-items/W-history/evidence"
    archive = evidence / "upgrade-suggestions"
    marker = archive / ".agent-workflow"
    marker.mkdir(parents=True)
    suggestion = marker / "AGENTS.md.agent-workflow-v6-suggestion"
    suggestion.write_text("建议内容\n", encoding="utf-8")
    evidence.mkdir(parents=True, exist_ok=True)
    evidence.joinpath("README.md").write_text(
        _manifest([("upgrade-suggestions/.agent-workflow/AGENTS.md.agent-workflow-v6-suggestion", "0" * 64)]),
        encoding="utf-8",
    )

    files, issues = scripts.upgrade_workflow.artifact_policy.evidence_inventory(evidence)

    assert files == ["upgrade-suggestions/.agent-workflow/AGENTS.md.agent-workflow-v6-suggestion"]
    assert issues == []


def test_user_cannot_inventory_independent_nested_project_inside_work_item(tmp_path):
    scripts = registry_migration._upgrade()
    project = _workspace(tmp_path, "project")
    evidence = project / ".agent-workflow/30-records/work-items/W-history/evidence"
    nested = evidence / "nested-project/.agent-workflow"
    nested.mkdir(parents=True)
    nested.joinpath("WORKFLOW_VERSION").write_text("7\n", encoding="utf-8")
    evidence.joinpath("README.md").parent.mkdir(parents=True, exist_ok=True)
    evidence.joinpath("README.md").write_text("历史说明\n", encoding="utf-8")

    files, issues = scripts.upgrade_workflow.artifact_policy.evidence_inventory(evidence)

    assert files == []
    assert any(issue["code"] == "unsafe_artifact_path" for issue in issues)




def test_legacy_nodes_markdown_preserves_display_name_and_aliases(tmp_path):
    identifiers = {"adminserver", "feedbackserver"}
    path = tmp_path / "synthetic-nodes.md"
    path.write_text(
        "| 节点 ID | 中文名称 | 别名 |\n| --- | --- | --- |\n"
        "| adminserver | 管理后台-后端 | adminserver |\n"
        "feedbackserver = 反馈系统/客服系统\n",
        encoding="utf-8",
    )
    names = registry_migration._legacy_name_map(path, identifiers)
    assert names["adminserver"] == {"display_name": "管理后台-后端", "aliases": []}
    assert names["feedbackserver"] == {"display_name": "反馈系统", "aliases": ["客服系统"]}


def test_validation_fixture_does_not_embed_real_path_or_source_content():
    raw = Path(validation_contract.FIXTURE_PATH).read_text(encoding="utf-8")
    catalog = json.loads(raw)
    assert "/Users/" not in raw and "/private/" not in raw
    assert all("source_content" not in scenario for scenario in catalog)


def test_paged_and_unpaged_queries_have_same_user_visible_order(tmp_path):
    registry = GlobalRegistry()
    registry.init()
    projects = {name: _workspace(tmp_path, name) for name in ("root", "z", "a", "b")}
    fixed_ids = {"root": "0000-root", "z": "2000-z", "a": "1000-a", "b": "3000-b"}
    for name, project in projects.items():
        (project / ".frontier-node.json").write_text(
            json.dumps({"schema_version": 1, "node_id": fixed_ids[name]}),
            encoding="utf-8",
        )
    identifiers = {name: registry.register(project)["workflow_id"] for name, project in projects.items()}
    registry.add_relation(identifiers["root"], identifiers["z"], "contains")
    registry.add_relation(identifiers["z"], identifiers["a"], "contains")
    registry.add_relation(identifiers["root"], identifiers["b"], "contains")

    whole = registry.subtree(identifiers["root"], max_depth=3)
    page = registry.subtree(identifiers["root"], max_depth=4, page_size=2)
    paged_ids = [item["workflow_id"] for item in page["items"]]
    while page["next_cursor"]:
        page = registry.subtree(identifiers["root"], max_depth=4, page_size=2, cursor=page["next_cursor"])
        paged_ids.extend(item["workflow_id"] for item in page["items"])

    assert paged_ids == [item["workflow_id"] for item in whole["items"]]


def _journey(conclusion="partial", omissions=None, scope=None, session_kind="fresh", input_variant="direct"):
    return {
        "scenario_id": "REG-04-health-check-scope",
        "session_kind": session_kind,
        "input_variant": input_variant,
        "user_prompt": "检查全局登记簿是否健康",
        "loaded_sources": ["registry-mode.md", "project-records"],
        "actions": ["doctor", "read_project_status"],
        "checked_scope": scope or ["registry", "project_records"],
        "omissions": omissions if omissions is not None else ["historical_evidence_content"],
        "conclusion": conclusion,
        "comparison_notes": [],
        "user_visible_result": ["登记关系状态", "项目资料状态", "未检查历史证据正文"],
        "evidence": ["temporary-result.json"],
    }


def test_black_box_journey_requires_scope_evidence_and_user_visible_result():
    record = _journey()
    assert validation_contract.validate_journey(record) == []
    record["checked_scope"] = []
    record["evidence"] = []
    record["user_visible_result"] = []
    errors = validation_contract.validate_journey(record)
    assert any("checked_scope" in error for error in errors)
    assert any("evidence" in error for error in errors)
    assert any("user_visible_result" in error for error in errors)


def test_black_box_journey_rejects_full_claim_with_omissions():
    errors = validation_contract.validate_journey(_journey(conclusion="full"))
    assert any("不能声称 full" in error for error in errors)


def test_black_box_journey_requires_reason_for_blocked_or_failed():
    errors = validation_contract.validate_journey(_journey(conclusion="blocked", omissions=[]))
    assert any("blocked 或 failed" in error for error in errors)


def test_cross_session_comparison_exposes_scope_conclusion_and_process_difference():
    old = _journey(
        conclusion="full",
        omissions=[],
        scope=["registry"],
        session_kind="old",
        input_variant="direct",
    )
    fresh = _journey(
        conclusion="partial",
        scope=["registry", "project_records"],
        session_kind="fresh",
        input_variant="natural-language",
    )
    result = validation_contract.compare_journeys(old, fresh)
    assert result["same_scenario"] is True
    assert result["same_scope"] is False
    assert result["same_conclusion"] is False
    assert result["same_loaded_sources"] is True
    assert result["scope_difference"]["right"] == ["registry", "project_records"]


def test_cross_session_difference_requires_explanation():
    old = _journey(conclusion="full", omissions=[], scope=["registry"], session_kind="old")
    fresh = _journey(scope=["registry", "project_records"], session_kind="fresh")
    assert validation_contract.validate_journey_comparison(old, fresh)
    old["comparison_notes"] = ["旧会话只读取登记簿，新会话增加了项目记录"]
    assert validation_contract.validate_journey_comparison(old, fresh) == []


def _exploration(new_findings=None, disposition="no-new-finding", reviewer="reviewer"):
    return {
        "scenario_id": "REG-07-layered-conclusion-semantics",
        "designer": "designer",
        "executor": "executor",
        "reviewer": reviewer,
        "input_shape": ["未提供标准命令", "使用自然语言描述健康检查"],
        "observed": ["执行者先检查登记簿，再读取部分项目记录"],
        "new_findings": new_findings or [],
        "disposition": disposition,
        "evidence": ["synthetic-exploration-01.json"],
    }


def test_exploration_requires_separate_roles_and_disposition():
    assert validation_contract.validate_exploration(_exploration()) == []
    same_role = _exploration(reviewer="executor")
    assert any("必须分离" in error for error in validation_contract.validate_exploration(same_role))
    unpromoted = _exploration(new_findings=["报告把关系完整误写成整体完整"], disposition="no-new-finding")
    assert any("转入场景目录" in error for error in validation_contract.validate_exploration(unpromoted))


def test_exploration_batch_rejects_empty_batch():
    assert validation_contract.validate_exploration_batch([])


def test_release_gate_reports_exploration_contract_errors():
    scenarios = validation_contract.load_scenarios()
    report = validation_contract.evaluate_release_gate(
        scenarios,
        explorations=[_exploration(reviewer="executor")],
    )
    assert report["ready"] is False
    assert "独立探索记录不完整" in report["reasons"]


def test_expected_failures_must_point_to_registered_product_defects():
    scenarios = validation_contract.load_scenarios()
    scenarios = copy.deepcopy(scenarios)
    for scenario in scenarios:
        if scenario["issue_id"] in {"REG-01", "REG-02", "REG-03", "REG-05", "REG-06"}:
            scenario["status"] = "known_product_defect"
    failures = [
        {
            "scenario_id": "REG-01-allow-archive-marker",
            "issue_id": "REG-01",
            "reason": "历史归档内同名目录被误判",
        },
        {
            "scenario_id": "REG-01-reject-nested-project",
            "issue_id": "REG-01",
            "reason": "正式嵌套项目必须拒绝读取",
        },
        {
            "scenario_id": "REG-02-display-name-continuity",
            "issue_id": "REG-02",
            "reason": "迁移没有继承旧工作集中文名称",
        },
        {
            "scenario_id": "REG-03-report-display-name",
            "issue_id": "REG-03",
            "reason": "报告主要展示节点 ID，降低识别效率",
        },
        {
            "scenario_id": "REG-05-stale-backup-warning",
            "issue_id": "REG-05",
            "reason": "备份落后时没有统一提示",
        },
        {
            "scenario_id": "REG-06-paging-order",
            "issue_id": "REG-06",
            "reason": "分页和非分页排序不一致",
        },
    ]
    assert validation_contract.validate_expected_failures(scenarios, failures) == []
    mutated = copy.deepcopy(failures)
    mutated[0]["issue_id"] = "REG-07"
    assert validation_contract.validate_expected_failures(scenarios, mutated)


def test_skip_items_require_reason_and_disposition():
    valid = [{"id": "PY38-OPTIONAL", "reason": "环境未安装", "disposition": "run-in-ci"}]
    assert validation_contract.validate_skip_items(valid) == []
    invalid = [{"id": "PY38-OPTIONAL", "reason": "", "disposition": "unknown"}]
    errors = validation_contract.validate_skip_items(invalid)
    assert any("reason" in error for error in errors)
    assert any("disposition" in error for error in errors)


def test_gate_contract_uses_catalog_and_requires_external_run():
    assert set(validation_contract.SCENARIO_TESTS) == {s["id"] for s in validation_contract.load_scenarios()}
    assert validation_gate.evaluate_input({})["run_errors"]
    assert not validation_gate.evaluate_input({"scenarios_path": "fake.json"})["ready"]
    assert not validation_gate.evaluate_input({"test_summary": {"passed": 100}})["ready"]
    assert not validation_contract.validate_journey(_journey("full", omissions=[]))


def test_release_gate_does_not_treat_pass_count_as_complete():
    scenarios = validation_contract.load_scenarios()
    scenarios = copy.deepcopy(scenarios)
    for scenario in scenarios:
        if scenario["issue_id"] in {"REG-01", "REG-02", "REG-03", "REG-05", "REG-06"}:
            scenario["status"] = "known_product_defect"
    report = validation_contract.evaluate_release_gate(
        scenarios,
        expected_failures=[
            {
                "scenario_id": "REG-01-allow-archive-marker",
                "issue_id": "REG-01",
                "reason": "历史归档误判",
            },
            {
                "scenario_id": "REG-02-display-name-continuity",
                "issue_id": "REG-02",
                "reason": "中文名称继承缺失",
            },
            {
                "scenario_id": "REG-03-report-display-name",
                "issue_id": "REG-03",
                "reason": "报告缺少展示名",
            },
            {
                "scenario_id": "REG-05-stale-backup-warning",
                "issue_id": "REG-05",
                "reason": "落后备份提示缺失",
            },
            {
                "scenario_id": "REG-06-paging-order",
                "issue_id": "REG-06",
                "reason": "分页顺序差异",
            },
        ],
        skip_items=[{"id": "PY38-OPTIONAL", "reason": "环境未安装", "disposition": "run-in-ci"}],
        journeys=[_journey()],
        test_summary={
            "passed": 1600,
            "skipped": 38,
            "xfailed": 2,
            "coverage_matrix_verified": False,
            "user_journeys_verified": False,
            "exploratory_verified": False,
            "uncovered_declared": True,
        },
    )
    assert report["ready"] is False
    assert any("不接受自报" in error for error in report["run_errors"])
    assert "独立探索记录不完整" in report["reasons"]
    assert "仍有未解决的用户可见缺陷" in report["reasons"]
    assert report["coverage_matrix"]["REG-03"]["has_scenario"] is True


@pytest.fixture(scope="module")
def probe_suite(tmp_path_factory):
    """只在临时小套件上验证采集器，不能产出当前仓库可用的发布报告。"""
    root = tmp_path_factory.mktemp("gate-probe")
    tests = root / "tests"
    frontier = root / "experiments/frontier"
    tests.mkdir()
    frontier.mkdir(parents=True)
    shutil.copyfile(validation_run.__file__, frontier / "validation_run.py")
    (tests / "test_optional.py").write_text(
        'import os, pytest\ndef test_optional(): pytest.skip("测试环境边界")\n'
        'def test_exit(): assert os.environ["PROBE_FAIL"] == "0"\n', encoding="utf-8")
    (frontier / "test_probe.py").write_text(
        'import pytest\n@pytest.mark.parametrize("case", {!r})\n'
        'def test_probe(case): assert case.startswith("REG-")\n'.format(list(validation_contract.SCENARIO_TESTS)),
        encoding="utf-8")
    env = dict(os.environ, HOME=str(root), AGENT_WORKFLOW_REGISTRY_HOME=str(root / "registry"),
               AGENT_WORKFLOW_AUTO_REGISTER="0", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="", PROBE_FAIL="0")
    command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p",
               "experiments.frontier.validation_run", "tests", "experiments/frontier"]
    for mode in ("passed", "failed"):
        result = subprocess.run(command + ["--validation-report", mode + ".json"], cwd=root, env=env,
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == (0 if mode == "passed" else 1), result.stdout + result.stderr
        assert hashlib.sha256((root / (mode + ".json")).read_bytes()).hexdigest() in result.stdout
        if mode == "passed":
            # 让第二次 pytest 真实失败，保留两次运行相同的源码。
            env["PROBE_FAIL"] = "1"
    return root


@pytest.fixture
def gate_case(probe_suite, monkeypatch, tmp_path):
    # 这些会话和角色仅为契约单测占位符，不代表实际验收。
    monkeypatch.setattr(validation_run, "ROOT", probe_suite)
    catalog = [dict(s, status="covered") for s in validation_contract.load_scenarios()]
    monkeypatch.setattr(validation_contract, "load_scenarios", lambda: catalog)
    monkeypatch.setattr(validation_contract, "SCENARIO_TESTS", {
        s["id"]: "test_probe.py::test_probe[{}]".format(s["id"]) for s in catalog})
    path = probe_suite / "passed.json"
    run = json.loads(path.read_bytes())
    options = dict(evidence_dir=tmp_path, report_path=path, report_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    value = {"journeys": [], "journey_pairs": [], "explorations": [], "uncovered_scope": ["仅测试门槛"],
             "skip_items": [{"id": node, "reason": reason, "disposition": "accepted-boundary"}
                            for node, reason in run["skips"].items()]}
    for scenario in catalog:
        if scenario["issue_id"] not in validation_contract.USER_ISSUES and scenario["scenario_type"] != "agent-journey":
            continue
        key = scenario["id"]
        pair = []
        for kind in ("old", "fresh"):
            sid = key + "-" + kind
            pair.append(sid)
            value["journeys"].append(dict(_journey(session_kind=kind), scenario_id=key, session_id=sid,
                                          user_prompt=scenario["input_variants"][0], evidence=[sid + ".json"]))
        value["journey_pairs"].append(pair)
        value["explorations"].append(dict(_exploration(), scenario_id=key, evidence=[key + ".json"]))
    for item in value["journeys"] + value["explorations"]:
        record = {k: v for k, v in item.items() if k != "evidence"}
        artifact = {"run_id": run["run_id"], "record": record, "output": "仅限门槛单测的合成输出"}
        (tmp_path / item["evidence"][0]).write_text(json.dumps(artifact), encoding="utf-8")
    return value, options


def test_gate_probe_positive_and_real_pytest_failure(gate_case, probe_suite, tmp_path, capsys):
    value, options = gate_case
    path = tmp_path / "gate.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    args = ["--input", str(path), "--report", str(options["report_path"]), "--report-sha256", options["report_sha256"]]
    assert validation_gate.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["test_summary"] == {"passed": len(validation_contract.SCENARIO_TESTS) + 1, "skipped": 1}
    assert report["group_summary"]["regular"]["skipped"] == 1
    failure = probe_suite / "failed.json"
    args[3], args[5] = str(failure), hashlib.sha256(failure.read_bytes()).hexdigest()
    assert validation_gate.main(args) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["test_summary"]["failed"] == 1
    assert report["group_summary"]["regular"]["failed"] == 1
    assert any("未通过用例" in error for error in report["run_errors"])


@pytest.mark.parametrize("change,field,reason", [
    (lambda v: v.clear(), "journey_errors", "缺少有效"),
    (lambda v: v["journeys"][0].update(evidence=["missing.json"]), "journey_errors", "证据缺失"),
    (lambda v: v["journeys"][0].update(evidence=["../outside"]), "journey_errors", "越界"),
    (lambda v: v["journey_pairs"].pop(), "journey_errors", "缺少有效"),
    (lambda v: v["journey_pairs"][0].__setitem__(1, v["journey_pairs"][0][0]), "journey_errors", "同一会话"),
    (lambda v: v["journey_pairs"].append([{}, {}]), "journey_errors", "引用两条"),
    (lambda v: v["journeys"][0].update(scenario_id="fake"), "journey_errors", "未知场景"),
    (lambda v: v["journeys"][0].update(conclusion="unknown"), "journey_errors", "不可放行"),
    (lambda v: v["explorations"][0].update(disposition="blocked"), "exploration_errors", "被阻断"),
    (lambda v: v["explorations"][0].update(scenario_id="fake"), "exploration_errors", "未知场景"),
    (lambda v: v["explorations"].pop(), "exploration_errors", "缺少独立探索"),
    (lambda v: v["skip_items"].clear(), "skip_errors", "逐项一致"),
    (lambda v: v["skip_items"][0].update(id="unrelated"), "skip_errors", "逐项一致"),
    (lambda v: v["skip_items"][0].update(reason="unrelated"), "skip_errors", "逐项一致"),
    (lambda v: v.update(test_summary={"failed": 1}), "reasons", "自报"),
    (lambda v: v.update(uncovered_scope=[]), "reasons", "未覆盖范围"),
])
def test_gate_rejects_incomplete_evidence(gate_case, change, field, reason):
    value, options = gate_case
    change(value)
    report = validation_gate.evaluate_input(value, **options)
    assert not report["ready"] and any(reason in message for message in report[field]), report


def test_gate_rejects_untrusted_or_stale_report(gate_case, monkeypatch):
    value, options = gate_case
    forged = dict(options, report_sha256="0" * 64)
    assert "摘要不符" in validation_gate.evaluate_input(value, **forged)["run_errors"][0]
    monkeypatch.setattr(validation_run, "source_sha256", lambda: "changed")
    assert "当前源码" in validation_gate.evaluate_input(value, **options)["run_errors"][0]


def test_group_summary_keeps_mixed_cases_and_unexpected_outcomes():
    frontier = "experiments/frontier/"
    store = frontier + "test_service_stores.py::"
    lifecycle = frontier + "test_node_workflow.py::test_same_lifecycle_and_unavailable_authority_contract_for_all_candidates"
    results = {
        store + "test_services_require_explicit_sandbox_switch[postgresql]": "passed",
        store + "test_new_case[neo4j]": "skipped",
        store + "test_invalid_graph_rejects_entire_transaction[unknown-operation1]": "error",
        lifecycle + "[sqlite]": "passed",
        "tests/test_benchmark.py::test_platform": "skipped",
        frontier + "test_p3_native_harness.py::test_probe": "failed",
        frontier + "test_p3_cases.py::test_probe": "passed",
        frontier + "test_benchmark.py::test_probe": "xpassed",
        lifecycle + "[neo4j]": "skipped",
        store + "test_invalid_graph_rejects_entire_transaction[postgresql-operation2]": "passed",
        store + "test_competing_clients_commit_only_one_expected_revision[neo4j-16]": "failed",
    }
    assert validation_run.group_summary(list(results), results) == {
        "regular": dict(total=5, passed=2, skipped=2, failed=0, other=1),
        "research": dict(total=3, passed=1, skipped=0, failed=1, other=1),
        "service": dict(total=3, passed=1, skipped=1, failed=1, other=0),
    }
    assert all(validation_run.node_group(frontier + node) == "regular"
               for node in validation_contract.SCENARIO_TESTS.values())


def test_service_inventory_matches_actual_pytest_parameters(request):
    # 完整回归中按实际夹具复核清单，服务函数增删或参数 ID 改名不能悄悄改变分组。
    for item in request.session.items:
        path = item.nodeid.split("::", 1)[0]
        params = getattr(getattr(item, "callspec", None), "params", {})
        uses_service = (path == "experiments/frontier/test_service_stores.py" and "service" in params) or (
            path == "experiments/frontier/test_node_workflow.py" and "require_service" in item.fixturenames
            and params.get("backend") in ("postgresql", "neo4j"))
        assert (validation_run.node_group(item.nodeid) == "service") == uses_service, item.nodeid


@pytest.mark.parametrize("args,addopts,configured,passed,reason", [
    ([], "", "both", 1, "真实服务专项未开启"),
    ([], "--service-tests", "both", 1, "真实服务专项未开启"),
    (["--service-tests"], "", "none", 1, "专用环境未配置"),
    (["--service-tests"], "", "pg", 2, "专用环境未配置"),
    (["--service-tests"], "", "both", 3, None),
])
def test_service_opt_in_uses_only_explicit_command_and_configured_backends(
        tmp_path, args, addopts, configured, passed, reason):
    # 子进程只走环境判断，绝不构造数据库连接。
    frontier = tmp_path / "experiments/frontier"
    frontier.mkdir(parents=True)
    shutil.copyfile(validation_run.ROOT / "conftest.py", tmp_path / "conftest.py")
    for name in ("service_stores.py", "storage_common.py"):
        shutil.copyfile(Path(__file__).with_name(name), frontier / name)
    (tmp_path / "test_probe.py").write_text(
        'import os, pytest\n'
        'def test_local(service_tests_enabled):\n'
        '    if not service_tests_enabled:\n'
        '        assert not any(k.startswith("FRONTIER_") for k in os.environ)\n'
        '@pytest.mark.parametrize("backend", ["postgresql", "neo4j"])\n'
        'def test_probe(require_service, backend): require_service(backend)\n', encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("FRONTIER_")}
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS=addopts)
    if configured != "none":
        env.update(FRONTIER_SERVICE_SANDBOX="1", FRONTIER_PG_DSN="synthetic")
    if configured == "both":
        env.update(FRONTIER_NEO4J_URI="synthetic", FRONTIER_NEO4J_USER="example",
                   FRONTIER_NEO4J_PASSWORD="example", FRONTIER_NEO4J_DATABASE="example")
    proc = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", *args],
                          cwd=tmp_path, env=env, text=True, capture_output=True, timeout=30)
    assert proc.returncode == 0 and "{} passed".format(passed) in proc.stdout, proc.stdout + proc.stderr
    if reason:
        assert "{} skipped".format(3 - passed) in proc.stdout and "neo4j " + reason in proc.stdout


@pytest.mark.parametrize("change", [
    lambda run: run["group_summary"]["service"].update(total=1),
    lambda run: run["group_summary"]["regular"].update(skipped=True),
    lambda run: run["group_summary"].pop("research"),
    lambda run: run["collected"].append(run["collected"][0]),
    lambda run: run["skips"].clear(),
])
def test_report_rejects_inconsistent_groups_or_details(gate_case, tmp_path, change):
    value, options = gate_case
    run = json.loads(options["report_path"].read_bytes())
    change(run)
    path = tmp_path / "inconsistent.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    options.update(report_path=path, report_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    report = validation_gate.evaluate_input(value, **options)
    assert not report["ready"] and "不一致" in report["run_errors"][0]
    assert report["group_summary"] is None


def test_gate_derives_same_source_legacy_groups_and_rejects_self_report(gate_case, tmp_path):
    value, options = gate_case
    run = json.loads(options["report_path"].read_bytes())
    expected = run.pop("group_summary")
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    options.update(report_path=path, report_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    report = validation_gate.evaluate_input(value, **options)
    assert report["ready"] and report["group_summary"] == expected
    assert not validation_gate.evaluate_input(dict(value, group_summary=expected), **options)["ready"]


@pytest.mark.parametrize("filters,reason", [
    (["-k", "not test_exit"], "用例被排除"),
    (["--ignore=tests/test_optional.py"], "未采集测试文件"),
])
def test_gate_rejects_filtered_run(gate_case, probe_suite, tmp_path, filters, reason):
    value, options = gate_case
    path = tmp_path / "filtered.json"
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="", PROBE_FAIL="0")
    proc = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p",
                           "experiments.frontier.validation_run", "tests", "experiments/frontier",
                           "--validation-report", str(path), *filters], cwd=probe_suite, env=env,
                          text=True, capture_output=True, timeout=30)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    digest = proc.stdout.split("验证报告 SHA-256：")[1].split()[0]
    options.update(report_path=path, report_sha256=digest)
    report = validation_gate.evaluate_input(value, **options)
    assert not report["ready"] and reason in report["run_errors"][0]


def test_gate_requires_mapped_node_even_with_passing_summary(gate_case, monkeypatch):
    value, options = gate_case
    key = next(iter(validation_contract.SCENARIO_TESTS))
    monkeypatch.setitem(validation_contract.SCENARIO_TESTS, key, "test_probe.py::test_missing")
    report = validation_gate.evaluate_input(value, **options)
    assert report["group_summary"]["regular"]["failed"] == 0
    assert not report["ready"] and any("场景没有对应的通过用例" in error for error in report["run_errors"])
