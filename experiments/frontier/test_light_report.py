"""第一阶段只读报告入口验证。"""

import hashlib
import shutil
from pathlib import Path
import subprocess
import sys
import copy

import pytest

from experiments.frontier import node_workflow as workflow
from experiments.frontier import light_report, mvp_light


FIXTURES = Path(__file__).resolve().parent / "fixtures/p4"
SCRIPT = Path(__file__).resolve().parent / "light_report.py"


def _copy_network(tmp_path):
    nodes = tmp_path / "nodes"
    shutil.copytree(FIXTURES / "nodes", nodes)
    registry = tmp_path / "control/registry.sqlite"
    workflow.network_initialize(registry, "sqlite")
    parents = {"root": None, "middle": "root", "leaf": "middle"}
    for node_id, parent in parents.items():
        project = nodes / node_id
        workflow.enable(project, registry, "sqlite")
        workflow.join(project, parent)
    return nodes


def _hashes(root):
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*") if path.is_file()
    }


def _run(nodes, output, *extra):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--project", str(nodes / "root"),
         "--source-root", str(nodes), "--output", str(output), *extra],
        capture_output=True, text=True,
    )


def test_report_cli_writes_derived_markdown_without_mutating_nodes(tmp_path):
    nodes = _copy_network(tmp_path)
    before = _hashes(nodes)
    output = tmp_path / "derived/summary.md"

    result = _run(nodes, output)

    assert result.returncode == 0, result.stderr
    assert output.exists()
    report = output.read_text(encoding="utf-8")
    assert "# 多项目工作摘要" in report
    assert all("[{}]".format(node_id) in report for node_id in ("root", "middle", "leaf"))
    assert _hashes(nodes) == before


def test_report_cli_keeps_partial_status_visible_and_rejects_source_output(tmp_path):
    nodes = _copy_network(tmp_path)
    output = tmp_path / "derived/partial.md"

    result = _run(nodes, output, "--deny", "leaf")

    assert result.returncode == 2
    report = output.read_text(encoding="utf-8")
    assert "聚合状态：partial" in report
    assert "[leaf] 本次请求明确拒绝读取" in report

    failed = subprocess.run(
        [sys.executable, str(SCRIPT), "--project", str(nodes / "root"),
         "--source-root", str(nodes), "--output", str(nodes / "blocked.md")],
        capture_output=True, text=True,
    )
    assert failed.returncode == 2
    assert "授权来源目录之外" in failed.stderr
    assert not (nodes / "blocked.md").exists()


def test_report_cli_date_window_preserves_failed_skipped_and_unknown_date(tmp_path):
    nodes = _copy_network(tmp_path)
    output = tmp_path / "derived/weekly.md"
    before = _hashes(nodes)
    result = _run(nodes, output, "--start", "2026-10-13", "--end", "2026-10-19", "--deny", "middle", "--max-depth", "1")
    assert result.returncode == 2, result.stderr
    report = output.read_text(encoding="utf-8")
    assert "包含起止日" in report
    assert "[middle] 本次请求明确拒绝读取" in report
    assert "[leaf] depth_budget" in report
    assert "unknown_date" in report and "不能判断该范围内是否有工作" in report
    assert _hashes(nodes) == before


def test_report_cli_requires_both_dates(tmp_path):
    nodes = _copy_network(tmp_path)
    output = tmp_path / "derived/missing-date.md"
    result = _run(nodes, output, "--start", "2026-10-13")
    assert result.returncode == 2
    assert "同时提供" in result.stderr
    assert not output.exists()


@pytest.mark.parametrize("network", ["standalone", "connected", "broken"])
@pytest.mark.parametrize("window", [False, True])
def test_phase2_self_relation_notice_without_registry_access(tmp_path, monkeypatch, network, window):
    if network == "standalone":
        nodes = tmp_path / "nodes"
        shutil.copytree(FIXTURES / "nodes", nodes)
    else:
        nodes = _copy_network(tmp_path)
        if network == "broken":
            (tmp_path / "control/registry.sqlite").write_bytes(b"broken")

    def forbidden(*args, **kwargs):
        pytest.fail("self 报告不得连接关系库")

    monkeypatch.setattr(workflow, "registry_factory", forbidden)
    before = _hashes(tmp_path)
    dates = {"start_date": "2026-10-13", "end_date": "2026-10-19"} if window else {}
    result, text = light_report.generate(nodes / "root", nodes, scope="self", **dates)
    assert "关系版本：不适用（仅本项目）" in text
    assert result.get("registry_revision") is None
    assert result["status"] == "full"
    assert result["coverage"]["expected"] == ["root"]
    assert {f["origin_node_id"] for f in result["facts"]} == {"root"}
    assert _hashes(tmp_path) == before


@pytest.mark.parametrize("revision", [0, 17, None, "absent"])
@pytest.mark.parametrize("window", [False, True])
def test_phase2_subtree_revision_preserves_raw_result_and_old_renderer_calls(revision, window):
    result = {"status": "full", "facts": [], "coverage": {"expected": [], "succeeded": []}}
    if revision != "absent":
        result["registry_revision"] = revision
    before = copy.deepcopy(result)
    render = mvp_light.render_activity_window if window else mvp_light.render_markdown
    args = ("2026-10-13", "2026-10-19") if window else ()
    text = render(result, *args)
    expected = "未提供" if revision is None or revision == "absent" else str(revision)
    assert "关系版本：" + expected in text
    assert render(result, *args, scope="subtree") == text
    assert "关系版本：不适用（仅本项目）" in render(result, *args, scope="self")
    assert result == before


@pytest.mark.parametrize("window", [False, True])
def test_normal_subtree_report_keeps_real_revision_facts_and_coverage(tmp_path, window):
    nodes = _copy_network(tmp_path)
    original = workflow.aggregate(nodes / "root", nodes)
    before = _hashes(tmp_path)
    dates = {"start_date": "2026-10-13", "end_date": "2026-10-19"} if window else {}
    result, text = light_report.generate(nodes / "root", nodes, scope="subtree", **dates)
    assert "关系版本：" + str(original["registry_revision"]) in text
    # 读取证据携带本次 observed_at；比较稳定业务事实与覆盖，不把读取时刻当业务变化。
    assert mvp_light.summarize(result) == mvp_light.summarize(original)
    assert _hashes(tmp_path) == before
