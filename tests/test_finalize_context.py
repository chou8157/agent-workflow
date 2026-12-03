from pathlib import Path
import hashlib
import json
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent-workflow" / "scripts"))
import scaffold_workflow
import task_context
import finalize_context
from test_capability_context import tree_snapshot


def test_finalize_records_facts_idempotently(tmp_path: Path) -> None:
    scaffold_workflow.scaffold_project(tmp_path)
    task_context.create_work_item(tmp_path, "W-finalize", "收口", "任务", "")
    task_context.set_status(tmp_path, "W-finalize", "in_progress")
    result = finalize_context.finalize(tmp_path, "W-finalize", summary="完成实现", tests=["pytest tests -q"])
    assert result["recorded"] is True
    assert len(list((tmp_path / ".agent-workflow/30-records/work-items/W-finalize/progress").glob("*.md"))) == 2
    assert "最近收口：完成实现" in (tmp_path / ".agent-workflow/30-records/work-items/W-finalize/current-status.md").read_text(encoding="utf-8")
    again = finalize_context.finalize(tmp_path, "W-finalize", summary="完成实现", tests=["pytest tests -q"])
    assert again["recorded"] is False


def test_finalize_does_not_infer_completion(tmp_path: Path) -> None:
    scaffold_workflow.scaffold_project(tmp_path)
    task_context.create_work_item(tmp_path, "W-finalize", "收口", "任务", "")
    task_context.set_status(tmp_path, "W-finalize", "in_progress")
    result = finalize_context.finalize(tmp_path, "W-finalize", summary="已完成")
    assert result["pending_confirmation"]
    assert task_context.read_state(tmp_path / ".agent-workflow/30-records/work-items/W-finalize")["status"] == "in_progress"


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True).stdout


def repository(root, ignore_workflow=True):
    git(root, "init", "-q")
    git(root, "config", "user.name", "测试")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "commit.gpgsign", "false")
    scaffold_workflow.scaffold_project(root)
    task_context.create_work_item(root, "W-finalize", "收口", "任务", "")
    (root / ".gitignore").write_text(".agent-workflow/\nAGENTS.md\n" if ignore_workflow else "", encoding="utf-8")
    (root / "ordinary.txt").write_text("原文", encoding="utf-8")
    (root / "old.txt").write_text("重命名前", encoding="utf-8")
    (root / "deleted.txt").write_text("待删除", encoding="utf-8")
    git(root, "add", "--", ".")
    git(root, "commit", "-qm", "测试基线")


@pytest.mark.parametrize("quote", ["true", "false"])
def test_phase2_paths_are_real_and_git_state_stays_readonly(tmp_path, quote):
    repository(tmp_path)
    git(tmp_path, "config", "core.quotePath", quote)
    names = ["中文.md", " leading.txt", "trailing.txt ", "line\nbreak.txt", 'say"hi.txt',
             "literal -> arrow.txt", "tick`name.txt", "slash\\name.txt"]
    for name in names:
        (tmp_path / name).write_text("新内容", encoding="utf-8")
    (tmp_path / "ordinary.txt").write_text("修改", encoding="utf-8")
    (tmp_path / "deleted.txt").unlink()
    git(tmp_path, "mv", "--", "old.txt", "new 名.txt")
    (tmp_path / "untracked").mkdir()
    (tmp_path / "untracked/nested.txt").write_text("目录折叠", encoding="utf-8")
    git(tmp_path, "status", "--porcelain=v1", "-z")  # 先刷新索引 stat cache。
    before = tree_snapshot(tmp_path)
    paths = finalize_context.changed_files(tmp_path)
    assert set(paths) == set(names + ["ordinary.txt", "deleted.txt", "new 名.txt", "old.txt", "untracked/"])
    assert len(paths) == len(set(paths))
    assert paths[:4] == ["deleted.txt", "new 名.txt", "old.txt", "ordinary.txt"]
    assert tree_snapshot(tmp_path) == before


def test_phase2_copy_and_rename_nul_records_keep_both_paths(tmp_path, monkeypatch):
    # Git porcelain -z 的 rename/copy 顺序为目标、来源；状态位置决定第二个字段。
    raw = b'C  new.txt\0old.txt\0 R moved.txt\0source.txt\0 M old.txt\0'
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout=raw)

    monkeypatch.setattr(subprocess, "run", run)
    assert finalize_context.changed_files(tmp_path) == ["new.txt", "old.txt", "moved.txt", "source.txt"]
    assert "--porcelain=v1" in calls[0] and "-z" in calls[0]


def test_phase2_real_git_copy_keeps_source_and_target_once(tmp_path):
    repository(tmp_path)
    git(tmp_path, "config", "status.renames", "copies")
    git(tmp_path, "config", "diff.renames", "copies")
    original = "\n".join(str(i) for i in range(100)) + "\n"
    (tmp_path / "source.txt").write_text(original, encoding="utf-8")
    git(tmp_path, "add", "source.txt")
    git(tmp_path, "commit", "-qm", "复制来源")
    (tmp_path / "copied.txt").write_text(original, encoding="utf-8")
    (tmp_path / "source.txt").write_text(original + "extra\n", encoding="utf-8")
    git(tmp_path, "add", "copied.txt", "source.txt")
    assert git(tmp_path, "status", "--porcelain=v1", "-z") == b"C  copied.txt\0source.txt\0M  source.txt\0"
    before = tree_snapshot(tmp_path)
    assert finalize_context.changed_files(tmp_path) == ["copied.txt", "source.txt"]
    assert tree_snapshot(tmp_path) == before


def old_files(root):
    # 冻结于 8ff643c 的旧解析，只用于构造升级前真实 marker。
    text = subprocess.run(["git", "status", "--short"], cwd=root, text=True,
                          check=True, capture_output=True).stdout
    return [line[3:].strip() for line in text.splitlines() if len(line) >= 4]


def historical_marker(root, summary, tests):
    payload = {"item": "W-finalize", "summary": summary, "tests": tests, "files": old_files(root)}
    fingerprint = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    path = root / ".agent-workflow/30-records/work-items/W-finalize/progress" / ("finalize-" + fingerprint + ".md")
    path.write_text("# 旧版收口\n保留历史原文\n", encoding="utf-8")
    return path, fingerprint


@pytest.mark.parametrize("name", ["ordinary.txt", "中文.md", " leading.txt", "line\nbreak.txt", 'say"hi.txt', "literal -> arrow.txt"])
def test_phase2_old_markers_replay_without_rewrite_and_new_input_is_recorded(tmp_path, name):
    repository(tmp_path)
    (tmp_path / name).write_text("实际变更", encoding="utf-8")
    marker, fingerprint = historical_marker(tmp_path, "已有工作", ["已有测试"])
    before = tree_snapshot(tmp_path)
    result = finalize_context.finalize(tmp_path, "W-finalize", "已有工作", ["已有测试"])
    assert result == {"recorded": False, "pending_confirmation": False, "path": str(marker)}
    assert tree_snapshot(tmp_path) == before
    fresh = finalize_context.finalize(tmp_path, "W-finalize", "真正新摘要", ["已有测试"])
    assert fresh["recorded"] and fresh["fingerprint"] != fingerprint
    assert marker.read_text(encoding="utf-8") == "# 旧版收口\n保留历史原文\n"
    assert not finalize_context.finalize(tmp_path, "W-finalize", "真正新摘要", ["已有测试"])["recorded"]
    assert finalize_context.finalize(tmp_path, "W-finalize", "真正新摘要", ["新测试输入"])["recorded"]
    (tmp_path / "additional.txt").write_text("新的路径输入", encoding="utf-8")
    assert finalize_context.finalize(tmp_path, "W-finalize", "真正新摘要", ["已有测试"])["recorded"]


def test_phase2_ordinary_fingerprint_stays_frozen_and_missing_marker_does_not_skip(tmp_path):
    repository(tmp_path)
    (tmp_path / "ordinary.txt").write_text("修改", encoding="utf-8")
    payload = {"item": "W-finalize", "summary": "已有工作", "tests": ["已有测试"], "files": ["ordinary.txt"]}
    expected = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    assert expected == "e9115df76fa5f6f7"
    assert old_files(tmp_path) == ["ordinary.txt"]
    result = finalize_context.finalize(tmp_path, "W-finalize", "已有工作", ["已有测试"])
    assert result["recorded"] and result["fingerprint"] == expected


def test_phase2_special_paths_new_record_uses_real_fingerprint_and_safe_markdown(tmp_path):
    repository(tmp_path)
    names = [" line\nbreak`name.txt", "中文.md"]
    for name in names:
        (tmp_path / name).write_text("实际变更", encoding="utf-8")
    payload = {"item": "W-finalize", "summary": "新工作", "tests": [], "files": names}
    expected = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    result = finalize_context.finalize(tmp_path, "W-finalize", "新工作")
    assert result["recorded"] and result["fingerprint"] == expected
    content = Path(result["path"]).read_text(encoding="utf-8")
    assert "中文.md" in content and '"\\' not in content
    assert "line\\nbreak\\`name.txt" in content
    assert "line\nbreak" not in content


def test_normal_non_repository_preserves_empty_result(tmp_path):
    assert finalize_context.changed_files(tmp_path) == []


def test_phase2_legacy_git_failure_does_not_match_empty_historical_marker(tmp_path, monkeypatch):
    repository(tmp_path)
    marker, _ = historical_marker(tmp_path, "已有工作", [])
    (tmp_path / "中文.md").write_text("变化", encoding="utf-8")
    real_run = subprocess.run

    def fail_legacy(command, **kwargs):
        if command == ["git", "status", "--short"]:
            raise subprocess.CalledProcessError(1, command)
        return real_run(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", fail_legacy)
    result = finalize_context.finalize(tmp_path, "W-finalize", "已有工作")
    assert result["recorded"] and result["path"] != str(marker)
