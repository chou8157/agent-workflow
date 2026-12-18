"""隔离合成环境中的用户视角 CLI 黑盒验证。"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from experiments.frontier import node_workflow


P4_FIXTURES = Path(__file__).resolve().parent / "fixtures/p4"
REPORT_CLI = Path(__file__).resolve().parent / "light_report.py"


CLI = os.path.join(os.path.dirname(__file__), "global_registry_cli.py")


def _run_cli(home, registry_home, *args):
    env = os.environ.copy()
    env.update({
        "HOME": str(home),
        "AGENT_WORKFLOW_REGISTRY_HOME": str(registry_home),
        "AGENT_WORKFLOW_AUTO_REGISTER": "0",
    })
    command = [sys.executable, CLI, "--registry-home", str(registry_home), "--json"] + list(args)
    result = subprocess.run(command, text=True, capture_output=True, env=env, check=True)
    return json.loads(result.stdout)


def _run_human_cli(registry_home, *args):
    command = [sys.executable, CLI, "--registry-home", str(registry_home)] + list(args)
    return subprocess.run(command, text=True, capture_output=True, timeout=30)


def _project(root, name):
    project = root / name
    workflow = project / ".agent-workflow"
    workflow.mkdir(parents=True)
    (workflow / "WORKFLOW_VERSION").write_text("7\n", encoding="utf-8")
    records = workflow / "30-records"
    records.mkdir()
    (records / "current-status.md").write_text("# 合成项目状态\n", encoding="utf-8")
    return project


def test_black_box_health_check_records_real_cli_path(tmp_path):
    home = tmp_path / "home"
    registry_home = tmp_path / "registry"
    workspace = tmp_path / "workspace"
    home.mkdir()
    workspace.mkdir()

    _run_cli(home, registry_home, "init")
    root = _project(workspace, "xiaoyu-work")
    audit = _project(root, "audit")
    support = _project(root, "support")
    registrations = [
        _run_cli(home, registry_home, "register", str(root), "--name", "晓宇工作集"),
        _run_cli(home, registry_home, "register", str(audit), "--name", "审核服务"),
        _run_cli(home, registry_home, "register", str(support), "--name", "反馈系统"),
    ]
    ids = {}
    for result in registrations:
        item = result["data"]["item"]
        ids[item["display_name"]] = item["workflow_id"]
    _run_cli(home, registry_home, "relation", "add", "contains", ids["晓宇工作集"], ids["审核服务"])
    _run_cli(home, registry_home, "relation", "add", "contains", ids["晓宇工作集"], ids["反馈系统"])

    doctor = _run_cli(home, registry_home, "doctor")
    human_doctor = _run_human_cli(registry_home, "doctor")
    assert human_doctor.returncode == 0
    assert "本次检查范围：" in human_doctor.stdout
    assert "未检查范围：" in human_doctor.stdout
    subtree = _run_cli(home, registry_home, "query", "subtree", ids["晓宇工作集"])
    listing = _run_cli(home, registry_home, "query", "list")
    locate = _run_cli(home, registry_home, "query", "locate", str(audit))

    assert doctor["data"]["status"] == "ok"
    assert len(subtree["data"]["items"]) == 3
    assert len(listing["data"]["items"]) == 3
    assert locate["data"]["item"]["display_name"] == "审核服务"

    # 同一份中央数据，在独立进程、不同 HOME 和 cwd 核对 CLI 输出。这里不模拟 Agent 决策。
    scope = ('checked_layers', 'omitted_layers', 'conclusion_level', 'status')
    expected = {field: doctor['data'][field] for field in scope}
    for cwd in (root, tmp_path / 'empty'):
        cwd.mkdir(exist_ok=True)
        other_home = tmp_path / ('home-' + cwd.name)
        other_home.mkdir()
        env = dict(os.environ, HOME=str(other_home), AGENT_WORKFLOW_REGISTRY_HOME=str(registry_home),
                   AGENT_WORKFLOW_AUTO_REGISTER='0')
        command = [sys.executable, '-B', CLI]
        process = subprocess.run(command + ['--json', 'doctor'], env=env, cwd=cwd,
                                 capture_output=True, text=True, check=True, timeout=30)
        data = json.loads(process.stdout)['data']
        assert {field: data[field] for field in scope} == expected
        human = subprocess.run(command + ['doctor'], env=env, cwd=cwd,
                               capture_output=True, text=True, check=True, timeout=30)
        assert human.stdout == human_doctor.stdout


def _copy_report_network(tmp_path):
    nodes = tmp_path / "nodes"
    shutil.copytree(P4_FIXTURES / "nodes", nodes)
    registry = tmp_path / "control/registry.sqlite"
    node_workflow.network_initialize(registry, "sqlite")
    parents = {"root": None, "middle": "root", "leaf": "middle"}
    for node_id, parent in parents.items():
        project = nodes / node_id
        node_workflow.enable(project, registry, "sqlite")
        node_workflow.join(project, parent)
    return nodes


def test_black_box_report_exposes_layered_result_for_partial_read(tmp_path):
    nodes = _copy_report_network(tmp_path)
    output = tmp_path / "derived/partial.md"
    process = subprocess.run(
        [
            sys.executable, "-B", str(REPORT_CLI),
            "--project", str(nodes / "root"),
            "--source-root", str(nodes),
            "--output", str(output),
            "--deny", "leaf",
        ],
        capture_output=True, text=True, timeout=30,
    )
    assert process.returncode == 2, process.stderr
    report = output.read_text(encoding="utf-8")
    assert "聚合状态：partial" in report
    assert "分层结论：node_status=partial；relation_status=verified；time_window_status=not_checked；evidence_status=not_checked；overall_status=partial" in report
    assert "已检查层级：relation_snapshot、node_workflow_state" in report
    assert "未检查层级：report_date_window、historical_evidence_content" in report
    assert "[leaf] 本次请求明确拒绝读取" in report

    result = node_workflow.aggregate(nodes / "root", nodes, denied={"leaf"})
    assert result["layer_status"] == {
        "node_status": "partial",
        "relation_status": "verified",
        "time_window_status": "not_checked",
        "evidence_status": "not_checked",
        "overall_status": "partial",
    }
