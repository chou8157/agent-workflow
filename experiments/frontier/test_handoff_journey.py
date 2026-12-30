"""试用 B 黑盒验收。两个独立 HOME 模拟手动接入，不代表真实客户端验收。"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest


BUILD = Path(__file__).resolve().with_name("build_release.py")
CLI = "frontier/light_cli.py"
ITEM = "W-export"
FIRST_DAY, SECOND_DAY = "2026-12-21", "2026-12-22"


def _files(root):
    return {p.relative_to(root): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


class Client:
    def __init__(self, home):
        home.mkdir()
        self.home = home
        self.package = home / "独立安装" / "agent-workflow"

    def run(self, script, *args, read_only_denied=False):
        env = {
            "PATH": os.environ["PATH"], "HOME": str(self.home), "TMPDIR": str(self.home),
            "AGENT_WORKFLOW_REGISTRY_HOME": str(self.home / "登记簿"),
            "AGENT_WORKFLOW_AUTO_REGISTER": "0", "GIT_OPTIONAL_LOCKS": "0", "PYTHONUTF8": "1",
        }
        path = BUILD if script == BUILD else self.package / "scripts" / script
        result = subprocess.run([sys.executable, "-B", str(path), *map(str, args)],
                                cwd=self.home, env=env, capture_output=True, encoding="utf-8", timeout=30)
        output = result.stdout + result.stderr
        if read_only_denied:
            assert result.returncode != 0 and "只读" in output, output
        else:
            assert result.returncode == 0, output
        return result.stdout

    def handoff(self, project, status, *summaries):
        before = _files(project)
        data = json.loads(self.run(CLI, "handoff", "--project", project, "--item", ITEM))
        assert _files(project) == before
        assert re.fullmatch(r"[0-9a-fA-F]{64}", data["snapshot"])
        if len(summaries) > 3:
            assert len(data["gaps"]) == 1 and "末 3 条" in data["gaps"][0]
            summaries = summaries[-3:]
        else:
            assert not data["gaps"]
        assert [(row["id"], row["status"]) for row in data["chain"]] == [(ITEM, status)]

        # 接手方只用本次返回的位置复核原文，不能依赖上一端传来的文件名。
        refs = data["evidence"]
        assert len(refs) == len(summaries) == len({ref["path"] for ref in refs})
        excerpts = []
        for ref in refs:
            assert ref["verified"] is True
            path = (project / ref["path"]).resolve()
            path.relative_to(project)
            lines = path.read_text(encoding="utf-8").splitlines()
            start, end = ref["line_start"], ref["line_end"]
            assert 1 <= start <= end <= len(lines)
            excerpts.append("\n".join(lines[start - 1:end]))
        for summary in set(summaries):
            assert sum(summary in text for text in excerpts) == summaries.count(summary)
        return data


@pytest.mark.parametrize("starter,receiver,field,value", [
    pytest.param("Codex", "DSH", "备注", "", id="codex-dsh-codex"),
    pytest.param("DSH", "Codex", "数量", 0, id="dsh-codex-dsh"),
])
def test_handoff_journey(tmp_path, starter, receiver, field, value):
    root = tmp_path.resolve()
    first, second = Client(root / f"{starter} 用户"), Client(root / f"{receiver} 用户")
    first.run(BUILD, "build", "--output", first.package)
    shutil.copytree(first.package, second.package)
    for client in (first, second):
        client.run("release_package.py", "verify", client.package)

    # 单独建立旧版父子关系，关系库在来源目录外，两端均关闭用户级自动登记。
    sources = root / "合成 工作空间"
    parent, project = sources / "上级 汇总", sources / f"{field} 导出实验"
    for node in (parent, project):
        first.run("scaffold_workflow.py", node)
        assert not (node / ".frontier-node.json").exists()
    first.run(CLI, "connect", "--project", parent, "--registry", root / "试用关系.sqlite")
    first.run(CLI, "connect", "--project", project, "--parent", parent)
    first.run("task_context.py", project, "create", ITEM, "--title", f"核实导出样本中的{field}")
    first.run("task_context.py", project, "set-status", ITEM, "in_progress")

    # 起始端沿用旧命令留下第一天的依据和待办。
    sample = project / "脱敏 样本.json"
    sample.write_text(json.dumps({field: value}, ensure_ascii=False), encoding="utf-8")
    assert field in json.loads(sample.read_text(encoding="utf-8"))
    initial = f"已找到{field}字段，待核对取值"
    target = ("closeout", "--project", project, "--item", ITEM, "--status", "completed")
    old = json.loads(first.run(CLI, *target, "--operation-id", "locate", "--date", FIRST_DAY,
                               "--summary", initial, "--test", "样本包含目标字段"))
    assert old["recorded"] and old["registration"] == "disabled"
    sent = first.handoff(project, "in_progress", initial)
    received = second.handoff(project, "in_progress", initial)
    assert received["runtime"] == sent["runtime"]
    assert received["snapshot"] == sent["snapshot"]

    # 先只读，再授权保存同一份结果。活动完成时工作项仍在进行。
    assert json.loads(sample.read_text(encoding="utf-8"))[field] == value
    summary = f"已核实{field}取值与样本一致"
    check = f"逐项比对{field}通过"
    experiment = (*target, "--date", SECOND_DAY, "--summary", summary, "--test", check)
    request = (*experiment, "--operation-id", "compare")
    before = _files(sources)
    second.run(CLI, *request, "--access", "read-only", "--expect-handoff", received["snapshot"],
               read_only_denied=True)
    assert _files(sources) == before
    source = ("--source-package", sent["runtime"]["content_sha256"], "--writers-stopped")
    saved = json.loads(second.run(CLI, *request, "--access", "write", "--expect-handoff", received["snapshot"], *source))
    assert saved["recorded"] and saved["registration"] == "disabled"

    # 原端重新接手后重试原请求，重试参数不依赖对方的写入回执。
    returned = first.handoff(project, "in_progress", initial, summary)
    assert returned["snapshot"] != sent["snapshot"]
    before = _files(sources)
    origin = ("--source-package", received["runtime"]["content_sha256"], "--writers-stopped")
    replay = json.loads(first.run(CLI, *request, "--access", "write", "--expect-handoff", returned["snapshot"], *origin))
    assert not replay["recorded"] and replay["record"] == saved["record"]
    assert _files(sources) == before

    # 同日独立复做，换标识并明确完成工作项。接手端再从旧入口查状态。
    assert json.loads(sample.read_text(encoding="utf-8"))[field] == value
    repeated = json.loads(first.run(CLI, *experiment, "--operation-id", "repeat", "--set-status", "completed",
                                    "--access", "write", "--expect-handoff", returned["snapshot"], *origin))
    assert repeated["recorded"] and repeated["record"]["id"] != saved["record"]["id"]
    second.handoff(project, "completed", initial, summary, summary)
    item = json.loads(second.run("task_context.py", project, "show", ITEM, "--json"))
    assert (item["id"], item["status"]) == (ITEM, "completed")
    folder = Path(item["path"]).resolve()
    folder.relative_to(project)
    assert summary in (folder / "current-status.md").read_text(encoding="utf-8")
    assert (folder / "validation-log.md").read_text(encoding="utf-8").count(check) == 2

    before = _files(sources)
    report = ("report", "--source-root", sources, "--project", parent)
    history = first.run(CLI, *report, "--start", FIRST_DAY, "--end", FIRST_DAY)
    assert history.count(initial) == 1 and summary not in history
    assert old["record"]["id"] in history
    current = second.run(CLI, *report, "--start", SECOND_DAY, "--end", SECOND_DAY)
    assert initial not in current and current.count(summary) == 2
    for result in (saved, repeated):
        assert current.count(result["record"]["id"]) == 1
    assert _files(sources) == before
    for client in (first, second):
        assert not (client.home / "登记簿").exists()


def test_handoff_after_offline_move(tmp_path):
    """同包跨端调用、移走原目录、异地首次续写及重试，无 Git 和中央库。"""
    source, destination = Client(tmp_path / '原用户'), Client(tmp_path / '新用户')
    source.run(BUILD, 'build', '--output', source.package)
    shutil.copytree(source.package, destination.package)
    old, new, pack = tmp_path / '来源', tmp_path / '异地', tmp_path / '工作空间.awpack'
    source.run('scaffold_workflow.py', old)
    source.run('task_context.py', old, 'create', ITEM, '--title', '分批核验')
    source.run('task_context.py', old, 'set-status', ITEM, 'in_progress')
    (old / '核对.csv').write_text('编号,有效\n002,11\n2,8\n', encoding='utf-8')
    (old / '不带出.txt').write_text('本地用途', encoding='utf-8')
    args = ('--item', ITEM, '--status', 'completed', '--date', FIRST_DAY, '--test', '逐行核实')
    initial = '编号按字符串比较，首条为 11'
    source.run(CLI, 'closeout', '--project', old, *args, '--operation-id', 'first', '--summary', initial)
    handover = source.handoff(old, 'in_progress', initial)
    plan_args = ('export', old, pack, '--external', '核对.csv', '--grant', 'agents-user',
                 '--grant', 'agents-managed', '--grant', 'baseline', '--grant', 'paths')
    before = _files(old)
    plan = json.loads(source.run('workspace.py', *plan_args))
    assert _files(old) == before and not pack.exists()
    source.run('workspace.py', *plan_args, '--apply', plan['plan'], '--retain', '--stopped')
    old.rename(tmp_path / '已离线')
    restore = ('restore', pack, new)
    preview = json.loads(destination.run('workspace.py', *restore))
    assert not new.exists() and not preview['blockers']
    restored = json.loads(destination.run('workspace.py', *restore, '--apply', preview['plan'], '--trust', '--stopped'))
    assert restored['local'] == 'ready' and not (new / '不带出.txt').exists()
    assert not json.loads(destination.run('workspace.py', 'policy', new))['authorized']
    assert (new / '核对.csv').read_bytes() == before[Path('核对.csv')][0]
    here = destination.handoff(new, 'in_progress', initial)
    assert here['snapshot'] != handover['snapshot'] and here['evidence'] == handover['evidence']
    summary = '两个编号不同，合计 19'
    save = ('closeout', '--project', new, *args, '--operation-id', 'second', '--summary', summary,
            '--writers-stopped', '--source-package', handover['runtime']['content_sha256'], '--access', 'write')
    assert json.loads(destination.run(CLI, *save, '--expect-handoff', here['snapshot']))['recorded']
    done = destination.handoff(new, 'in_progress', initial, summary)
    files = _files(new)
    assert not json.loads(destination.run(CLI, *save, '--expect-handoff', done['snapshot']))['recorded']
    assert json.loads(destination.run('workspace.py', *restore))['blockers']
    assert _files(new) == files


def test_five_stage_resume(tmp_path):
    """两个独立入口交替保存，检查脚本定位和交接。业务材料由测试方另行读取。"""
    dsh, codex = Client(tmp_path / "甲"), Client(tmp_path / "乙")
    dsh.run(BUILD, "build", "--output", dsh.package)
    shutil.copytree(dsh.package, codex.package)
    project = tmp_path / "访谈"
    dsh.run("scaffold_workflow.py", project)
    dsh.run("task_context.py", project, "create", ITEM, "--title", "核对访谈")
    dsh.run("task_context.py", project, "set-status", ITEM, "in_progress")
    revision = project / "勘误.md"
    summaries = []
    sender = dsh
    for step, client in enumerate((dsh, codex, dsh, codex, dsh, dsh)):
        sent = sender.handoff(project, "in_progress", *summaries)
        assert sent["decision"] == "resume"
        if step == 2:
            revision.write_text("M73 北片扣除 8 份复访，每次 13 元", encoding="utf-8")
        before = _files(project)
        resume = json.loads(client.run("resume_context.py", project, "--json"))
        assert (resume["decision"], resume["selected"]) == ("resume", ITEM)
        current = client.handoff(project, "in_progress", *summaries)
        # 外部勘误不在交接快照内，快照相同不能免去业务复核。
        assert sent["snapshot"] == current["snapshot"]
        assert [row["path"] for row in resume["evidence"]] == [row["path"] for row in current["evidence"]]
        if step:
            latest = project / resume["evidence"][-1]["path"]
            assert f"待办阶段{step}" in latest.read_text(encoding="utf-8")
        if step == 3:
            assert revision.name in latest.read_text(encoding="utf-8")
            assert "M73" in revision.read_text(encoding="utf-8")
        assert _files(project) == before

        note = ("调研" if not step else f"阶段{step}") + "完成"
        if step == 2:
            note += f"，下步核查{revision.name}"
        if step < 5:
            note += f"，待办阶段{step + 1}"
        finish = ["--set-status", "completed"] if step == 5 else []
        saved = json.loads(client.run(
            CLI, "closeout", "--project", project, "--item", ITEM, "--date", FIRST_DAY,
            "--operation-id", f"survey-{step}", "--status", "completed", "--summary", note,
            "--test", "核对本阶段依据", "--access", "write", "--writers-stopped",
            "--source-package", sent["runtime"]["content_sha256"], "--expect-handoff", current["snapshot"], *finish))
        assert saved["recorded"]
        summaries.append(note)
        sender = client

    for client in (codex, dsh):
        assert client.handoff(project, "completed", *summaries)["decision"] == "reference"
        assert json.loads(client.run("resume_context.py", project, "--json"))["decision"] == "idle"
    state = project / ".agent-workflow/30-records/work-items" / ITEM / ".state.json"
    records = json.loads(state.read_text(encoding="utf-8"))["activity_records"]
    assert [row["summary"] for row in records] == summaries
    assert len({row["id"] for row in records}) == 6
