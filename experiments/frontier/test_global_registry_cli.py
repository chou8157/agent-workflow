"""全局 CLI 黑盒与 JSON/退出码验收。"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("global_registry_cli.py")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(tmp_path / "central"))


def run(*args):
    process = subprocess.run([sys.executable, "-B", str(SCRIPT), "--json", *map(str, args)],
                             capture_output=True, text=True, timeout=30)
    result = json.loads(process.stdout)
    assert set(result) == {"schema", "command", "status", "registry_id", "revision", "data",
                           "warnings", "truncated", "gaps"}
    assert result["schema"] == "aw-global-registry-result/1"
    return process, result


def test_v09_unavailable_authority_has_error_envelope():
    process, result = run("query", "list")
    assert process.returncode == 2
    assert result["status"] == "error"
    assert result["command"] == "query.list"
    assert result["revision"] is None
    process, result = run("doctor")
    assert process.returncode == 2
    assert result["status"] == "error"


def test_human_doctor_unavailable_preserves_failure_and_unchecked_scope(tmp_path):
    process = subprocess.run([sys.executable, "-B", str(SCRIPT), "doctor"],
                             capture_output=True, text=True, timeout=30)
    assert process.returncode == 2
    assert "操作未完成（失败）" in process.stdout and "registry_unavailable" in process.stdout
    assert "本次检查范围：无" in process.stdout
    missing = next(line for line in process.stdout.splitlines() if line.startswith("未检查范围："))
    for layer in ("中央登记簿", "登记关系", "权限", "备份", "项目本地记录", "工作项", "历史证据正文", "报告日期窗口"):
        assert layer in missing
    assert "检查完成" not in process.stdout and not (tmp_path / "central").exists()


def test_migration_status_distinguishes_idle_and_unreadable(tmp_path):
    assert run('migrate', 'status')[0].returncode == 2
    _, initialized = run('init')
    process, status = run('migrate', 'status')
    assert process.returncode == 0 and not process.stderr
    assert status['data']['state'] == 'idle' and status['revision'] == initialized['revision']
    assert status['registry_id'] == initialized['registry_id']
    human = subprocess.run([sys.executable, '-B', str(SCRIPT), 'migrate', 'status'],
                           capture_output=True, text=True, timeout=30)
    assert human.returncode == 0 and '没有待处理的迁移' in human.stdout
    assert run('migrate', 'status', '--transaction', '0' * 32)[0].returncode == 2
    for action in ('resume', 'rollback'):
        assert run('migrate', action, '--writers-stopped')[0].returncode == 2
    marker = tmp_path / 'central/.migration-pending.json'
    marker.write_text('{', encoding='utf-8')
    assert run('migrate', 'status')[0].returncode == 2
    assert marker.read_text(encoding='utf-8') == '{'


def make_project(tmp_path, name, enabled=False):
    path = tmp_path / name
    workflow = path / ".agent-workflow"; workflow.mkdir(parents=True)
    (workflow / ".capabilities.json").write_text(json.dumps({"version": 1, "enabled": ["minimum"] + (["global-registry"] if enabled else [])}))
    return path


def test_cli_all_eleven_functions_and_partial_exit(tmp_path):
    process, initialized = run("init"); assert process.returncode == 0
    a, b, unenabled = [make_project(tmp_path, x) for x in ("a", "b", "old")]
    process, registered = run("register", a, "--name", "中文项目")
    assert process.returncode == 0
    aid = registered["data"]["workflow_id"]
    process, registered_b = run("register", b); bid = registered_b["data"]["workflow_id"]
    assert run("relation", "add", "contains", aid, bid)[0].returncode == 2
    for project in (a, b):
        (project / '.agent-workflow/WORKFLOW_VERSION').write_text('7\n')
    assert run("relation", "add", "contains", aid, bid)[0].returncode == 0
    assert run("relation", "list", aid)[1]["data"]["edges"]
    assert len(run("query", "subtree", aid)[1]["data"]["items"]) == 2
    process, limited = run("query", "list", "--limit", "1")
    assert process.returncode == 1 and limited["truncated"] and limited["status"] == "partial"
    process, detail = run("query", "show", aid)
    assert process.returncode == 0 and detail["data"]["item"]["display_name"] == "中文项目"
    assert run("scan", tmp_path)[1]["data"]["unenabled"]
    assert run("doctor")[0].returncode == 0
    enabled = make_project(tmp_path, "enabled", True)
    process, partial = run("reconcile", enabled, unenabled)
    assert process.returncode == 1 and len(partial["data"]["items"]) == 1
    assert partial["gaps"][0]["code"] == "reconcile_failed"
    moved = tmp_path / "moved"; a.rename(moved)
    assert run("repair", moved)[0].returncode == 0
    assert run("unregister", bid, "--reason", "测试注销")[0].returncode == 0
    process, tombstone = run("reconcile", b)
    assert process.returncode == 2 and tombstone["status"] == "error"
    backup = run("backup")[1]["data"]["destination"]
    assert run("restore", backup)[0].returncode == 0
    exported = run("export")[1]["data"]["destination"]
    assert json.loads(Path(exported).read_text())["registry_id"] == initialized["registry_id"]
    assert run("relation", "remove", "contains", aid, bid)[0].returncode == 0
    invalid = subprocess.run([sys.executable, "-B", str(SCRIPT), "query", "list", "--limit", "no"], capture_output=True, text=True)
    assert invalid.returncode == 2 and not invalid.stdout


def test_cli_environment_override_priority_and_chinese_output(tmp_path):
    explicit = tmp_path / "explicit"
    process, _ = run("--registry-home", explicit, "init")
    assert process.returncode == 0
    assert not (tmp_path / "central").exists()
    process = subprocess.run([sys.executable, "-B", str(SCRIPT), "--registry-home", str(explicit), "query", "list"], capture_output=True, text=True)
    assert "查询完成" in process.stdout and process.returncode == 0


def test_human_doctor_output_includes_scope_without_json(tmp_path):
    explicit = tmp_path / "explicit"
    initialized = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--registry-home", str(explicit), "init"],
        capture_output=True, text=True, timeout=30,
    )
    assert initialized.returncode == 0, initialized.stderr
    process = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--registry-home", str(explicit), "doctor"],
        capture_output=True, text=True, timeout=30,
    )
    assert process.returncode == 0, process.stderr
    assert "本次检查范围：中央登记簿、登记关系、权限、备份" in process.stdout
    assert "未检查范围：项目本地记录、工作项、历史证据正文、报告日期窗口" in process.stdout
    assert "结论仅适用于：中央登记簿层" in process.stdout


def test_scan_without_authority_retains_local_results_and_null_revision(tmp_path):
    make_project(tmp_path, "discovered")
    process, result = run("scan", tmp_path)
    assert process.returncode == 1 and result["status"] == "partial"
    assert result["revision"] is None and result["registry_id"] is None
    assert result["data"]["unenabled"]
