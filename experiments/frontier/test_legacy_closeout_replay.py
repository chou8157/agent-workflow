"""#14 旧收口命令组黑盒回归。每条命令都在临时 Git 项目中独立执行。"""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


FRONTIER = Path(__file__).resolve().parent
SCRIPTS = FRONTIER.parents[1] / "agent-workflow/scripts"
LIGHT = FRONTIER / "light_cli.py"
ITEM = "W-replay"
ITEM_PATH = Path(".agent-workflow/30-records/work-items") / ITEM
DAY = "2026-12-22"
SUMMARY = "订单金额核验通过"


def _run(project, *args):
    # 不继承调用方的 Git 工作树、索引、用户配置或登记簿路径。
    home = project.parent / "home"
    env = {
        "PATH": os.environ["PATH"], "HOME": str(home), "PYTHONUTF8": "1",
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "AGENT_WORKFLOW_AUTO_REGISTER": "0",
        "AGENT_WORKFLOW_REGISTRY_HOME": str(home / "registry"),
    }
    if (home / 'enable-registration').exists():
        env.pop('AGENT_WORKFLOW_AUTO_REGISTER')
    result = subprocess.run(args, cwd=project, env=env, capture_output=True,
                            encoding="utf-8", timeout=30)
    assert result.returncode == 0, (args, result.stdout, result.stderr)
    return result.stdout


def _check_order(project, amounts):
    order = project / "order.txt"
    order.write_text(amounts, encoding="utf-8")
    assert sum(map(int, order.read_text(encoding="utf-8").splitlines())) == 5


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve() / "project"
    root.mkdir()
    (root.parent / "home").mkdir()
    _run(root, "git", "init", "-q")
    _run(root, sys.executable, "-B", SCRIPTS / "scaffold_workflow.py", root)
    task = (sys.executable, "-B", SCRIPTS / "task_context.py", root)
    _run(root, *task, "create", ITEM, "--title", "核验订单")
    _run(root, *task, "set-status", ITEM, "in_progress")
    (root / "order.txt").write_text("0\n", encoding="utf-8")
    _run(root, "git", "add", "--", ".agent-workflow", "AGENTS.md", "order.txt")
    _run(root, "git", "-c", "user.name=fixture", "-c", "user.email=test@example.invalid",
         "commit", "-qm", "临时项目基线")
    _check_order(root, "2\n3\n")
    return root


def _finalize(project):
    output = _run(project, sys.executable, "-B", SCRIPTS / "finalize_context.py", project,
                  ITEM, "--summary", SUMMARY, "--test", "核对订单合计为 5")
    return Path(json.loads(output)["path"])


def _records(project):
    state = json.loads((project / ITEM_PATH / ".state.json").read_text(encoding="utf-8"))
    assert state["status"] == "in_progress"
    return state.get("activity_records", [])


def _record_and_report(project, evidence):
    # 每轮从实际文件定位摘要行。沿用旧命令的默认活动 ID，不替程序做去重。
    path = evidence.relative_to(project).as_posix()
    lines = evidence.read_text(encoding="utf-8").splitlines()
    line = str(lines.index("- 摘要：" + SUMMARY) + 1)
    cli = (sys.executable, "-B", LIGHT)
    _run(project, *cli, "record", "--project", project, "--item", ITEM, "--date", DAY,
         "--summary", SUMMARY, "--status", "completed", "--evidence", path,
         "--line-start", line, "--line-end", line)
    records = _records(project)
    report = _run(project, *cli, "report", "--project", project, "--source-root", project,
                  "--scope", "self", "--start", DAY, "--end", DAY)
    assert report.count(SUMMARY) == len(records)
    for record in records:
        assert report.count(record["id"]) == 1
    assert f"{path}:{line}-{line}" in report
    return records


@pytest.mark.parametrize("fixed", [False, True], ids=["dynamic", "manual-fixed"])
def test_replay_after_record_counts_once(project, fixed):
    manual = project / ITEM_PATH / "progress/manual.md"
    if fixed:
        manual.write_text(f"# 手工核验\n- 摘要：{SUMMARY}\n", encoding="utf-8")
    attempts = []
    for _ in range(3):
        progress = _finalize(project)
        attempts.append(_record_and_report(project, manual if fixed else progress))
    assert [len(rows) for rows in attempts] == [1, 1, 1]
    assert attempts[0] == attempts[1] == attempts[2]


def test_replay_after_finalize_before_record(project):
    first = _finalize(project)  # 在写活动前中断，下一进程从收口重新开始。
    assert not _records(project)
    retry = _finalize(project)
    assert len(_record_and_report(project, retry)) == 1
    assert retry == first


def test_same_summary_after_business_change_counts_twice(project):
    first = _record_and_report(project, _finalize(project))
    assert len(first) == 1
    # 同一天、同一路径、相同 Git 状态和摘要，只有订单内容变了。
    _check_order(project, "1\n4\n")
    second = _record_and_report(project, _finalize(project))
    assert len(second) == 2
    assert second[0] == first[0]
    assert second[1]["id"] != first[0]["id"]
    assert second[1]["evidence_refs"] != first[0]["evidence_refs"]


@pytest.mark.parametrize('auto_register', [True, False])
def test_first_registration_and_null_activity_list(project, auto_register):
    if auto_register:
        (project.parent / 'home/enable-registration').touch()
    else:
        path = project / ITEM_PATH / '.state.json'
        path.write_text(json.dumps(dict(json.loads(path.read_bytes()), activity_records=None)))
    first = _finalize(project)
    assert (project / '.frontier-node.json').exists() is auto_register
    assert _finalize(project) == first
    for _ in range(3):
        assert len(_record_and_report(project, _finalize(project))) == 1
    assert len(list(first.parent.glob('finalize-*.md'))) == 1
