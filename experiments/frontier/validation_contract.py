"""面向用户视角的验证场景、黑盒记录和发布门槛契约。"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from experiments.frontier import validation_run

SCENARIO_FIELDS = {
    "id",
    "issue_id",
    "scenario_type",
    "user_goal",
    "input_variants",
    "fixture",
    "authorization_scope",
    "expected",
    "user_visible_output",
    "machine_fields",
    "invariants",
    "evidence",
    "uncovered_scope",
    "pair",
    "observables",
    "status",
}
SCENARIO_STRING_FIELDS = {
    "issue_id",
    "scenario_type",
    "user_goal",
    "fixture",
    "expected",
    "status",
}
SCENARIO_LIST_FIELDS = {
    "input_variants",
    "authorization_scope",
    "user_visible_output",
    "machine_fields",
    "invariants",
    "evidence",
    "uncovered_scope",
    "observables",
}
PAIRABLE_EXPECTATIONS = {"allow", "reject"}
ALLOWED_STATUS = {"covered", "known_product_defect", "target"}
REQUIRED_ISSUE_IDS = {"REG-01", "REG-02", "REG-03", "REG-04", "REG-05", "REG-06", "REG-07"}

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures/validation/scenarios.json"


def load_scenarios(path=FIXTURE_PATH):
    """读取版本化的脱敏场景目录，不执行场景中的任何内容。"""
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, list):
        raise ValueError("验证场景目录必须是数组")
    return value


def _validate_string_list(value, field, prefix, allow_empty=False):
    errors = []
    if not isinstance(value, list):
        return [prefix + "的 {} 必须是列表".format(field)]
    if not allow_empty and not value:
        errors.append(prefix + "的 {} 不能为空".format(field))
    if not all(isinstance(item, str) and item.strip() for item in value):
        errors.append(prefix + "的 {} 必须是非空字符串列表".format(field))
    return errors


def validate_catalog(scenarios):
    """返回场景契约错误；空列表表示目录结构合法。"""
    errors = []
    by_id = {}
    issue_ids = set()
    for index, scenario in enumerate(scenarios):
        prefix = "场景[{}]".format(index)
        if not isinstance(scenario, dict):
            errors.append(prefix + "必须是对象")
            continue
        missing = sorted(SCENARIO_FIELDS - set(scenario))
        if missing:
            errors.append(prefix + "缺少字段：" + ",".join(missing))
        identifier = scenario.get("id")
        if not isinstance(identifier, str) or not identifier.strip():
            errors.append(prefix + "id 必须是非空字符串")
        elif identifier in by_id:
            errors.append(prefix + "id 重复：" + identifier)
        else:
            by_id[identifier] = scenario
        for field in SCENARIO_STRING_FIELDS:
            if not isinstance(scenario.get(field), str) or not scenario.get(field).strip():
                errors.append(prefix + "的 {} 必须是非空字符串".format(field))
        issue_id = scenario.get("issue_id")
        if isinstance(issue_id, str) and issue_id.strip():
            issue_ids.add(issue_id)
            if issue_id not in REQUIRED_ISSUE_IDS:
                errors.append(prefix + "的 issue_id 不在当前问题清单中：" + issue_id)
        if str(scenario.get("status")) not in ALLOWED_STATUS:
            errors.append(prefix + "的 status 不受支持")
        for field in SCENARIO_LIST_FIELDS:
            errors.extend(_validate_string_list(
                scenario.get(field),
                field,
                prefix,
                allow_empty=(field == "uncovered_scope"),
            ))
        variants = scenario.get("input_variants")
        if isinstance(variants, list) and len({v.strip() for v in variants if isinstance(v, str)}) < 2:
            errors.append(prefix + "的 input_variants 至少要有两个不同表达")
        pair = scenario.get("pair")
        if pair is not None and (not isinstance(pair, str) or not pair.strip()):
            errors.append(prefix + "的 pair 必须是非空字符串或 null")
        if scenario.get("scenario_type") == "safety-boundary" and pair is None:
            errors.append(prefix + "属于 safety-boundary，必须声明 pair")
    for issue_id in sorted(REQUIRED_ISSUE_IDS - issue_ids):
        errors.append("问题 {} 没有固定回归场景".format(issue_id))
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            continue
        pair = scenario.get("pair")
        if not isinstance(pair, str):
            continue
        identifier = scenario.get("id")
        target = by_id.get(pair)
        if target is None:
            errors.append("场景 {} 的 pair 不存在：{}".format(identifier, pair))
            continue
        if target.get("pair") != identifier:
            errors.append("场景 {} 与 {} 的 pair 不是双向声明".format(identifier, pair))
        if scenario.get("issue_id") != target.get("issue_id"):
            errors.append("场景 {} 与 {} 的 issue_id 不一致".format(identifier, pair))
        if {str(scenario.get("expected")), str(target.get("expected"))} != PAIRABLE_EXPECTATIONS:
            errors.append("场景 {} 与 {} 必须一项 allow、一项 reject".format(identifier, pair))
    return errors


JOURNEY_FIELDS = {
    "scenario_id",
    "session_kind",
    "input_variant",
    "user_prompt",
    "loaded_sources",
    "actions",
    "checked_scope",
    "omissions",
    "conclusion",
    "comparison_notes",
    "user_visible_result",
    "evidence",
}
CONCLUSION_LEVELS = {"full", "partial", "blocked", "failed", "unknown"}
SESSION_KINDS = {"old", "fresh", "alternate_workspace", "exploratory"}


def validate_journey(record):
    """校验一次黑盒使用记录，避免无范围结论和无证据声称。"""
    errors = []
    if not isinstance(record, dict):
        return ["使用记录必须是对象"]
    missing = sorted(JOURNEY_FIELDS - set(record))
    if missing:
        errors.append("使用记录缺少字段：" + ",".join(missing))
    for field in ("scenario_id", "session_kind", "input_variant", "user_prompt", "conclusion"):
        if not isinstance(record.get(field), str) or not record.get(field).strip():
            errors.append("使用记录的 {} 必须是非空字符串".format(field))
    if str(record.get("session_kind")) not in SESSION_KINDS:
        errors.append("使用记录的 session_kind 不受支持")
    if str(record.get("conclusion")) not in CONCLUSION_LEVELS:
        errors.append("使用记录的 conclusion 不受支持")
    for field in ("loaded_sources", "actions", "checked_scope", "omissions", "user_visible_result", "evidence"):
        errors.extend(_validate_string_list(record.get(field), field, "使用记录",
                                            allow_empty=field == "omissions" and record.get("conclusion") == "full"))
    errors.extend(_validate_string_list(record.get("comparison_notes"), "comparison_notes", "使用记录", allow_empty=True))
    if record.get("conclusion") == "full" and record.get("omissions"):
        errors.append("存在 omissions 时不能声称 full")
    if record.get("conclusion") in ("blocked", "failed") and not record.get("omissions"):
        errors.append("blocked 或 failed 必须说明遗漏或阻断原因")
    return errors


def compare_journeys(left, right):
    """比较两次相同目标的黑盒使用范围和结论，不比较时间等易变字段。"""
    left_scope = left.get("checked_scope")
    right_scope = right.get("checked_scope")
    left_sources = left.get("loaded_sources")
    right_sources = right.get("loaded_sources")
    left_actions = left.get("actions")
    right_actions = right.get("actions")
    return {
        "same_scenario": left.get("scenario_id") == right.get("scenario_id"),
        "same_scope": left_scope == right_scope,
        "same_omissions": left.get("omissions") == right.get("omissions"),
        "same_conclusion": left.get("conclusion") == right.get("conclusion"),
        "same_user_visible_result": left.get("user_visible_result") == right.get("user_visible_result"),
        "same_loaded_sources": left_sources == right_sources,
        "same_actions": left_actions == right_actions,
        "difference_explained": bool(left.get("comparison_notes") or right.get("comparison_notes")),
        "scope_difference": {
            "left": left_scope,
            "right": right_scope,
        },
        "conclusion_difference": {
            "left": left.get("conclusion"),
            "right": right.get("conclusion"),
        },
        "loaded_sources_difference": {
            "left": left_sources,
            "right": right_sources,
        },
        "actions_difference": {
            "left": left_actions,
            "right": right_actions,
        },
    }


def validate_journey_comparison(left, right):
    """校验同一用户目标的两次试用，差异必须有明确说明。"""
    errors = validate_journey(left) + validate_journey(right)
    if errors:
        return errors
    if left["session_kind"] == right["session_kind"] or (left.get("session_id") and left["session_id"] == right.get("session_id")):
        errors.append("黑盒对照不能重复使用同一会话或会话类型")
    comparison = compare_journeys(left, right)
    if not comparison["same_scenario"]:
        errors.append("两次黑盒记录不是同一场景")
    has_difference = any(
        not comparison[key]
        for key in (
            "same_scope",
            "same_omissions",
            "same_conclusion",
            "same_user_visible_result",
            "same_loaded_sources",
            "same_actions",
        )
    )
    if has_difference and not comparison["difference_explained"]:
        errors.append("新旧会话存在范围、结论或过程差异，但没有明确原因")
    return errors



EXPLORATION_DISPOSITIONS = {"promote-to-scenario", "no-new-finding", "blocked"}
EXPLORATION_FIELDS = {
    "scenario_id",
    "designer",
    "executor",
    "reviewer",
    "input_shape",
    "observed",
    "new_findings",
    "disposition",
    "evidence",
}


def validate_exploration(record):
    """校验独立探索式验收，保证设计、执行和审查角色分离。"""
    errors = []
    if not isinstance(record, dict):
        return ["探索记录必须是对象"]
    missing = sorted(EXPLORATION_FIELDS - set(record))
    if missing:
        errors.append("探索记录缺少字段：" + ",".join(missing))
    for field in ("scenario_id", "designer", "executor", "reviewer", "disposition"):
        if not isinstance(record.get(field), str) or not record.get(field).strip():
            errors.append("探索记录的 {} 必须是非空字符串".format(field))
    roles = [record.get("designer"), record.get("executor"), record.get("reviewer")]
    if all(isinstance(role, str) and role.strip() for role in roles) and len({role.strip().casefold() for role in roles}) != 3:
        errors.append("探索记录的设计者、执行者和审查者必须分离")
    for field in ("input_shape", "observed", "new_findings", "evidence"):
        errors.extend(_validate_string_list(record.get(field), field, "探索记录", allow_empty=(field == "new_findings")))
    if str(record.get("disposition")) not in EXPLORATION_DISPOSITIONS:
        errors.append("探索记录的 disposition 不受支持")
    findings = record.get("new_findings")
    if isinstance(findings, list):
        if findings and record.get("disposition") != "promote-to-scenario":
            errors.append("存在新发现时必须转入场景目录")
        if not findings and record.get("disposition") == "promote-to-scenario":
            errors.append("没有新发现时不能声称已转入场景目录")
    return errors


def validate_exploration_batch(records):
    """校验一组探索记录，并拒绝重复使用同一审查者作为全部角色。"""
    errors = []
    if not isinstance(records, list) or not records:
        return ["探索记录批次不能为空"]
    for index, record in enumerate(records):
        errors.extend("探索记录[{}]：{}".format(index, error) for error in validate_exploration(record))
    return errors


def validate_expected_failures(scenarios, expected_failures):
    """确保严格预期失败都有问题登记和可读原因。"""
    errors = []
    by_id = {scenario.get("id"): scenario for scenario in scenarios if isinstance(scenario, dict)}
    seen = set()
    for index, item in enumerate(expected_failures):
        prefix = "预期失败[{}]".format(index)
        if not isinstance(item, dict):
            errors.append(prefix + "必须是对象")
            continue
        for field in ("scenario_id", "issue_id", "reason"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                errors.append(prefix + "的 {} 必须是非空字符串".format(field))
        scenario_id = item.get("scenario_id")
        if not isinstance(scenario_id, str):
            continue
        if scenario_id in seen:
            errors.append(prefix + "重复声明：" + scenario_id)
        seen.add(scenario_id)
        scenario = by_id.get(scenario_id)
        if scenario is None:
            errors.append(prefix + "找不到场景：" + str(scenario_id))
            continue
        if scenario.get("issue_id") != item.get("issue_id"):
            errors.append(prefix + "的问题编号与场景不一致")
        if scenario.get("status") != "known_product_defect":
            errors.append(prefix + "必须指向 known_product_defect 场景")
    known_defects = {
        scenario.get("id")
        for scenario in scenarios
        if isinstance(scenario, dict) and scenario.get("status") == "known_product_defect"
    }
    missing = sorted(known_defects - seen)
    for scenario_id in missing:
        errors.append("已知产品缺陷缺少严格预期失败登记：" + scenario_id)
    return errors


def validate_skip_items(skip_items):
    """校验跳过项是否说明原因和后续处置。"""
    errors = []
    seen = set()
    allowed_dispositions = {"run-in-ci", "remove", "accepted-boundary"}
    for index, item in enumerate(skip_items):
        prefix = "跳过项[{}]".format(index)
        if not isinstance(item, dict):
            errors.append(prefix + "必须是对象")
            continue
        for field in ("id", "reason", "disposition"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                errors.append(prefix + "的 {} 必须是非空字符串".format(field))
        identifier = item.get("id")
        if not isinstance(identifier, str):
            continue
        if identifier in seen:
            errors.append(prefix + "重复声明：" + str(identifier))
        seen.add(identifier)
        if str(item.get("disposition")) not in allowed_dispositions:
            errors.append(prefix + "的 disposition 不受支持")
    return errors


def build_coverage_matrix(scenarios):
    """按问题汇总场景状态，供发布门槛和人工审查使用。"""
    matrix = {issue_id: {"scenario_ids": [], "statuses": []} for issue_id in sorted(REQUIRED_ISSUE_IDS)}
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            continue
        issue_id = scenario.get("issue_id")
        if issue_id not in matrix:
            matrix[issue_id] = {"scenario_ids": [], "statuses": []}
        matrix[issue_id]["scenario_ids"].append(scenario.get("id"))
        matrix[issue_id]["statuses"].append(scenario.get("status"))
    for item in matrix.values():
        item["has_scenario"] = bool(item["scenario_ids"])
        item["has_known_defect"] = "known_product_defect" in item["statuses"]
        item["has_target"] = "target" in item["statuses"]
    return matrix


# 映射由仓库维护。输入方不能用任意一个通过的测试替代某条场景。
SCENARIO_TESTS = {
    "REG-01-allow-archive-marker": "test_validation_contract.py::test_user_can_inventory_historical_archive_with_agent_workflow_named_folder",
    "REG-01-reject-nested-project": "test_validation_contract.py::test_user_cannot_inventory_independent_nested_project_inside_work_item",
    "REG-02-display-name-continuity": "test_registry_evolution.py::test_migration_inherits_legacy_workset_names_and_aliases",
    "REG-03-report-display-name": "test_mvp_light.py::test_report_prefers_user_facing_node_name_and_keeps_stable_id",
    "REG-04-health-check-scope": "test_validation_blackbox.py::test_black_box_health_check_records_real_cli_path",
    "REG-05-stale-backup-warning": "test_global_registry.py::test_doctor_warns_when_usable_backup_is_stale_without_blocking_readonly",
    "REG-06-paging-order": "test_validation_contract.py::test_paged_and_unpaged_queries_have_same_user_visible_order",
    "REG-07-layered-conclusion-semantics": "test_validation_blackbox.py::test_black_box_report_exposes_layered_result_for_partial_read",
}
USER_ISSUES = {"REG-04", "REG-07"}


def _check_evidence(record, directory, run_id):
    """证据与本次运行、记录正文绑定，仅接受同目录的普通文件。"""
    if not directory or not run_id:
        return ["缺少证据目录或运行标识"]
    errors = []
    expected = {key: value for key, value in record.items() if key != "evidence"}
    for name in record["evidence"]:
        path = Path(directory) / name
        try:
            if path.name != name or path.is_symlink() or not path.is_file():
                raise ValueError
            artifact = json.loads(path.read_text(encoding="utf-8"))
            if (not isinstance(artifact, dict) or artifact.get("run_id") != run_id
                    or artifact.get("record") != expected or not isinstance(artifact.get("output"), str)
                    or not artifact["output"].strip()):
                raise ValueError
        except (OSError, ValueError):
            errors.append("证据缺失、越界或与本次记录不符：" + name)
    return errors


def _check_journeys(journeys, pairs, required, catalog, directory, run_id):
    errors = []
    sessions = {}
    for record in journeys:
        invalid = validate_journey(record)
        if invalid:
            errors.extend(invalid)
            continue
        sid = record.get("session_id")
        if not isinstance(sid, str) or not sid.strip() or sid != sid.strip() or sid in sessions:
            errors.append("会话标识 session_id 缺失或重复")
            continue
        sessions[sid] = record
        if record["scenario_id"] not in catalog:
            errors.append("黑盒记录引用未知场景：" + record["scenario_id"])
        if record["conclusion"] not in ("full", "partial"):
            errors.append("黑盒结论不可放行：" + sid)
        errors.extend(_check_evidence(record, directory, run_id))

    compared = set()
    for pair in pairs:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or not all(isinstance(sid, str) and sid in sessions for sid in pair)):
            errors.append("黑盒对照必须引用两条已登记的会话")
            continue
        left, right = (sessions[sid] for sid in pair)
        invalid = validate_journey_comparison(left, right)
        if {left["session_kind"], right["session_kind"]} != {"old", "fresh"} or left["user_prompt"] != right["user_prompt"]:
            invalid.append("黑盒对照需要相同用户目标的旧会话和新会话")
        if invalid:
            errors.extend(invalid)
        else:
            compared.add(left["scenario_id"])
    for scenario_id in sorted(required - compared):
        errors.append("缺少有效的新旧会话对照：" + scenario_id)
    return errors


def _check_explorations(records, required, catalog, directory, run_id):
    errors = validate_exploration_batch(records)
    if errors:
        return errors
    completed = set()
    for record in records:
        scenario_id = record["scenario_id"]
        if scenario_id not in catalog:
            errors.append("探索引用未知场景：" + scenario_id)
        if record["disposition"] != "no-new-finding":
            errors.append("探索被阻断或发现尚待入库复验：" + scenario_id)
        else:
            completed.add(scenario_id)
        errors.extend(_check_evidence(record, directory, run_id))
    for scenario_id in sorted(required - completed):
        errors.append("缺少独立探索：" + scenario_id)
    return errors


def evaluate_release_gate(
    scenarios, *, expected_failures=None, skip_items=None, journeys=None, journey_pairs=None,
    explorations=None, test_summary=None, uncovered_scope=None, evidence_dir=None,
    report_path=None, report_sha256=None,
):
    """仅把本次可信报告、场景对照和验收证据共同支持的结果计入放行。"""
    inputs = (expected_failures, skip_items, journeys, journey_pairs, explorations)
    if any(value is not None and not isinstance(value, list) for value in inputs):
        return {"ready": False, "reasons": ["登记、跳过、旅程、对照和探索必须为数组"]}
    catalog_errors = validate_catalog(scenarios)
    catalog = {s["id"]: s for s in scenarios if isinstance(s, dict) and isinstance(s.get("id"), str)
               and isinstance(s.get("issue_id"), str)}
    if set(catalog) != set(SCENARIO_TESTS):
        catalog_errors.append("场景目录与测试映射不一致：" + ", ".join(sorted(set(catalog) ^ set(SCENARIO_TESTS))))
    failure_errors = validate_expected_failures(catalog.values(), expected_failures or [])
    skip_errors = validate_skip_items(skip_items or [])
    run_errors = []
    try:
        run = validation_run.read_report(report_path, report_sha256)
    except (OSError, ValueError) as exc:
        run = {}
        run_errors.append(str(exc))
    if test_summary is not None:
        run_errors.append("不接受自报 test_summary，请使用本次 pytest 报告")
    results = run.get("results", {})
    if run:
        if run.get("scope") != validation_run.SUITE or run.get("excluded") != []:
            run_errors.append("未按完整范围采集或有用例被排除")
        if type(run.get("exit_code")) is not int or run["exit_code"] != 0:
            run_errors.append("pytest 未正常通过")
        for node, outcome in results.items():
            if outcome not in ("passed", "skipped"):
                run_errors.append("存在未通过用例：{} ({})".format(node, outcome))
        if not skip_errors and {item["id"]: item["reason"] for item in skip_items or []} != run["skips"]:
            skip_errors.append("跳过明细的用例和原因必须与 pytest 逐项一致")

    matrix = build_coverage_matrix(catalog.values())
    for identifier, scenario in catalog.items():
        node = "experiments/frontier/" + SCENARIO_TESTS.get(identifier, "")
        matrix[scenario["issue_id"]].setdefault("tests", {})[identifier] = {
            "nodeid": node, "outcome": results.get(node, "missing")}
        if results.get(node) != "passed":
            run_errors.append("场景没有对应的通过用例：" + identifier)
    required = {key for key, s in catalog.items() if s["issue_id"] in USER_ISSUES or s.get("scenario_type") == "agent-journey"}
    journey_errors = _check_journeys(journeys or [], journey_pairs or [], required, catalog, evidence_dir, run.get("run_id"))
    exploration_errors = _check_explorations(explorations or [], required, catalog, evidence_dir, run.get("run_id"))
    target = [key for key, s in catalog.items() if s.get("status") == "target"]
    defects = [key for key, s in catalog.items() if s.get("status") == "known_product_defect"]
    checks = [
        (catalog_errors, "场景目录契约不完整"),
        (failure_errors, "严格预期失败登记不完整"),
        (skip_errors, "跳过项缺少原因或处置，或与本次报告不符"),
        (journey_errors, "黑盒使用记录不完整"),
        (exploration_errors, "独立探索记录不完整"),
        (target, "仍有未执行的目标场景"),
        (defects, "仍有未解决的用户可见缺陷"),
        (run_errors, "运行报告或场景覆盖未通过"),
        (_validate_string_list(uncovered_scope, "uncovered_scope", "门槛输入"), "未覆盖范围没有明确声明"),
    ]
    reasons = [message for errors, message in checks if errors]
    return {
        "ready": not reasons, "reasons": reasons, "catalog_errors": catalog_errors,
        "expected_failure_errors": failure_errors, "skip_errors": skip_errors,
        "journey_errors": journey_errors, "exploration_errors": exploration_errors,
        "coverage_matrix": matrix, "target_scenarios": target, "known_product_defects": defects,
        "run_errors": run_errors, "run_id": run.get("run_id"), "source_sha256": run.get("source_sha256"),
        "test_summary": dict(Counter(results.values())), "group_summary": run.get("group_summary"),
        "uncovered_scope": uncovered_scope,
    }
