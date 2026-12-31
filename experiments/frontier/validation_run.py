"""可选 pytest 插件：为发布门槛保留本次采集范围、逐项结果和源码摘要。"""
import hashlib
import json
from pathlib import Path
import re
import uuid


ROOT = Path(__file__).resolve().parents[2]
SUITE = ["tests", "experiments/frontier"]
GROUPS = {"regular": "常规及兼容", "research": "研究工具", "service": "真实服务专项"}
RESEARCH_FILES = {"experiments/frontier/test_{}.py".format(name)
                  for name in ("p3_cases", "p3_native_harness", "benchmark")}
LIFECYCLE = ("experiments/frontier/test_node_workflow.py::"
             "test_same_lifecycle_and_unavailable_authority_contract_for_all_candidates")
# 只登记实际使用 service 夹具的函数。离线拒绝用例也有同名后端参数。
SERVICE_TESTS = {
    "test_initialize_reopen_and_refuse_overwrite",
    "test_missing_registry_is_not_empty_or_implicitly_created",
    "test_stale_cas_is_checked_inside_real_transaction",
    "test_invalid_graph_rejects_entire_transaction",
    "test_remove_relations_before_node_and_allow_related_cycle",
    "test_exception_after_actual_writes_rolls_back",
    "test_two_processes_cannot_commit_reverse_edges",
    "test_client_process_termination_discards_uncommitted_writes",
    "test_concurrent_snapshots_keep_revision_and_content_together",
    "test_competing_clients_commit_only_one_expected_revision",
    "test_logical_backup_roundtrip_preserves_revision_and_refuses_overwrite",
    "test_native_descendants_match_multiparent_oracle",
    "test_namespaces_do_not_share_nodes_edges_or_revisions",
}


def node_group(node):
    """从完整 nodeid 复算唯一归属，未知文件、函数或后端留在常规组。"""
    target, _, params = node.partition("[")
    path, _, function = target.partition("::")
    if path in RESEARCH_FILES:
        return "research"
    if not params.endswith("]"):
        return "regular"
    backend, separator, variant = params[:-1].partition("-")
    if backend not in ("postgresql", "neo4j") or (separator and not variant):
        return "regular"
    if target == LIFECYCLE and not variant:
        return "service"
    if path != "experiments/frontier/test_service_stores.py" or function not in SERVICE_TESTS:
        return "regular"
    if not variant or (function == "test_invalid_graph_rejects_entire_transaction" and re.fullmatch(r"operation[0-9]+", variant)):
        return "service"
    if function == "test_competing_clients_commit_only_one_expected_revision" and variant.isdecimal():
        return "service"
    return "regular"


def group_summary(collected, results):
    """按采集清单计数。中断后尚无结果的节点也显示在其他项，回读仍须逐项齐全。"""
    summary = {key: dict(total=0, passed=0, skipped=0, failed=0, other=0) for key in GROUPS}
    for node in collected:
        counts = summary[node_group(node)]
        counts["total"] += 1
        outcome = results.get(node)
        counts[outcome if outcome in ("passed", "skipped", "failed") else "other"] += 1
    return summary


def source_sha256():
    """包含产品、测试、夹具和场景目录，排除缓存、历史证据和发行归档。"""
    digest = hashlib.sha256()
    for base in ("VERSION", "conftest.py", "agent-workflow", *SUITE):
        root = ROOT / base
        for path in sorted(root.rglob("*") if root.is_dir() else [root]):
            relative = path.relative_to(ROOT)
            if {"__pycache__", ".pytest_cache"}.intersection(relative.parts):
                continue
            if relative.parts[:3] in (("experiments", "frontier", "evidence"),
                                      ("experiments", "frontier", "releases")):
                continue
            if path.is_symlink():
                raise ValueError("验证源码不接受符号链接：" + str(relative))
            if path.is_file() and path.name != ".DS_Store":
                digest.update(relative.as_posix().encode("utf-8") + b"\0")
                digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def pytest_addoption(parser):
    parser.addoption("--validation-report", help="输出本次验证报告到新文件")


def pytest_configure(config):
    path = config.getoption("--validation-report")
    if path:
        config.pluginmanager.register(_Run(Path(path)))


class _Run:
    def __init__(self, path):
        self.path = path
        self.source = source_sha256()
        self.results = {}
        self.skips = {}
        self.excluded = []

    def pytest_deselected(self, items):
        self.excluded.extend(item.nodeid for item in items)

    def pytest_collectreport(self, report):
        if not report.passed:
            self.excluded.append(report.nodeid)

    def pytest_runtest_logreport(self, report):
        node = report.nodeid
        if report.failed:
            self.results[node] = "failed" if report.when == "call" else "error"
        elif hasattr(report, "wasxfail"):
            self.results[node] = "xfailed" if report.skipped else "xpassed"
        elif report.skipped:
            self.results[node] = "skipped"
            self.skips[node] = str(report.longrepr[2] if isinstance(report.longrepr, tuple) else report.longrepr)
        elif report.when == "call" and report.passed:
            self.results[node] = "passed"

    def pytest_sessionfinish(self, session, exitstatus):
        config = session.config
        data = {
            "run_id": uuid.uuid4().hex,
            "source_sha256": self.source,
            "source_unchanged": self.source == source_sha256(),
            "scope": config.args if config.rootpath == ROOT else [],
            "exit_code": int(exitstatus),
            "excluded": self.excluded,
            "collected": [item.nodeid for item in session.items],
            "results": self.results,
            "skips": self.skips,
        }
        data["group_summary"] = group_summary(data["collected"], self.results)
        raw = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        with self.path.open("xb") as output:
            output.write(raw)
        terminal = config.pluginmanager.getplugin("terminalreporter")
        if terminal:
            terminal.write_line("")
            for group, title in GROUPS.items():
                terminal.write_line(title + "  采集 {total}  通过 {passed}  跳过 {skipped}  失败 {failed}  其他 {other}".format(
                    **data["group_summary"][group]))
            terminal.write_line("验证报告 SHA-256：" + hashlib.sha256(raw).hexdigest())


def read_report(path, expected_sha256):
    """摘要由可信运行端单独传递，不能从待审输入自行认领。"""
    if not path or not expected_sha256:
        raise ValueError("缺少本次 pytest 报告或独立提供的 SHA-256")
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("pytest 报告摘要不符")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("run_id"), str) or not data["run_id"].strip():
        raise ValueError("pytest 报告缺少运行标识")
    if data.get("source_unchanged") is not True or data.get("source_sha256") != source_sha256():
        raise ValueError("pytest 报告与当前源码或夹具不一致")
    collected, results, skips = data.get("collected"), data.get("results"), data.get("skips")
    if (not isinstance(collected, list) or not collected or not isinstance(results, dict)
            or not all(isinstance(node, str) and node.strip() for node in collected)
            or not all(isinstance(outcome, str) for outcome in results.values())
            or len(collected) != len(results) or set(collected) != set(results)):
        raise ValueError("pytest 采集清单与逐项结果不一致")
    if data.get("scope") == SUITE:
        files = {path.relative_to(ROOT).as_posix() for base in SUITE for path in (ROOT / base).rglob("test_*.py")}
        missing = files - {node.split("::", 1)[0] for node in collected}
        if missing:
            raise ValueError("全量报告未采集测试文件：" + ", ".join(sorted(missing)))
    if not isinstance(skips, dict) or set(skips) != {k for k, v in results.items() if v == "skipped"}:
        raise ValueError("pytest 跳过明细与逐项结果不一致")
    summary = group_summary(collected, results)
    # 同源旧报告可省略此字段。比较 JSON 表示，拒绝用布尔值或浮点数冒充计数。
    if "group_summary" in data and json.dumps(data["group_summary"], sort_keys=True) != json.dumps(summary, sort_keys=True):
        raise ValueError("pytest 分组摘要与逐项结果不一致")
    data["group_summary"] = summary
    return data
