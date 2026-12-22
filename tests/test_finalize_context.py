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
    # 快照也校验 .git，避免测试提交触发后台维护并短暂创建 maintenance.lock。
    git(root, "config", "maintenance.auto", "false")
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


def test_tracked_workflow_retries_are_zero_write(tmp_path):
    repository(tmp_path, ignore_workflow=False)
    (tmp_path / "unrelated-dirty.txt").write_text("先前已有改动", encoding="utf-8")
    first = finalize_context.finalize(tmp_path, "W-finalize", "已核验接口", ["真实检查通过"])
    # Git 自身刷新 stat cache 不属于收口写入；快照排除 .git。
    def files():
        return {str(p.relative_to(tmp_path)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in tmp_path.rglob("*") if p.is_file() and ".git" not in p.relative_to(tmp_path).parts}
    before = files()
    for _ in range(3):
        retry = finalize_context.finalize(tmp_path, "W-finalize", "已核验接口", ["真实检查通过"])
        assert retry == {"recorded": False, "pending_confirmation": False, "path": first["path"]}
        assert files() == before
    item = tmp_path / ".agent-workflow/30-records/work-items/W-finalize"
    assert len(list((item / "progress").glob("finalize-*.md"))) == 1
    assert (item / "validation-log.md").read_text().count("## 收口 ") == 1


def test_workspace_snapshot_never_claims_agent_ownership(tmp_path):
    repository(tmp_path, ignore_workflow=False)
    (tmp_path / "unrelated-dirty.txt").write_text("别人的改动", encoding="utf-8")
    result = finalize_context.finalize(tmp_path, "W-finalize", "仅完成检查")
    record = Path(result["path"]).read_text()
    validation = (Path(result["path"]).parent.parent / "validation-log.md").read_text()
    for text in (record, validation):
        assert "工作区差异快照" in text and "非本轮归属" in text
        assert "unrelated-dirty.txt" in text
        assert "实际变更：" not in text and "变更文件：" not in text


@pytest.mark.parametrize("tracked", [True, False])
def test_same_path_new_content_is_a_new_fact(tmp_path, tracked):
    repository(tmp_path, ignore_workflow=not tracked)
    (tmp_path / "ordinary.txt").write_text("第一次修改", encoding="utf-8")
    first = finalize_context.finalize(tmp_path, "W-finalize", "完成修复", ["检查通过"])
    first_bytes = Path(first["path"]).read_bytes()
    assert not finalize_context.finalize(tmp_path, "W-finalize", "完成修复", ["检查通过"])["recorded"]
    (tmp_path / "ordinary.txt").write_text("第二次修改", encoding="utf-8")
    second = finalize_context.finalize(tmp_path, "W-finalize", "完成修复", ["检查通过"])
    assert second["recorded"] and second["path"] != first["path"]
    assert Path(first["path"]).read_bytes() == first_bytes
    assert not finalize_context.finalize(tmp_path, "W-finalize", "完成修复", ["检查通过"])["recorded"]


@pytest.mark.parametrize("name", ["current-status.md", "validation-log.md", "work-item.md"])
def test_real_workflow_edits_are_not_blanket_excluded(tmp_path, name):
    repository(tmp_path, ignore_workflow=False)
    first = finalize_context.finalize(tmp_path, "W-finalize", "完成检查")
    path = Path(first["path"]).parent.parent / name
    with path.open("a") as fh:
        fh.write("\n新的实际结论\n")
    second = finalize_context.finalize(tmp_path, "W-finalize", "完成检查")
    assert second["recorded"] and second["path"] != first["path"]
    assert "新的实际结论" in path.read_text()
    assert not finalize_context.finalize(tmp_path, "W-finalize", "完成检查")["recorded"]


def test_nested_untracked_content_changes_are_detected(tmp_path):
    repository(tmp_path, ignore_workflow=False)
    path = tmp_path / "new" / "nested.txt"
    path.parent.mkdir()
    path.write_text("第一次")
    first = finalize_context.finalize(tmp_path, "W-finalize", "检查新增内容")
    path.write_text("第二次")
    second = finalize_context.finalize(tmp_path, "W-finalize", "检查新增内容")
    assert second["recorded"] and second["path"] != first["path"]


def test_index_changes_with_unchanged_worktree_are_detected(tmp_path):
    repository(tmp_path)
    path = tmp_path / "ordinary.txt"
    path.write_text("暂存版本一")
    git(tmp_path, "add", "ordinary.txt")
    path.write_text("固定工作树")
    first = finalize_context.finalize(tmp_path, "W-finalize", "核对暂存内容")
    path.write_text("暂存版本二")
    git(tmp_path, "add", "ordinary.txt")
    path.write_text("固定工作树")
    second = finalize_context.finalize(tmp_path, "W-finalize", "核对暂存内容")
    assert second["recorded"] and second["path"] != first["path"]


def test_interrupted_record_is_not_reported_as_completed(tmp_path, monkeypatch):
    repository(tmp_path, ignore_workflow=False)

    def failed_update(*args):
        raise OSError("模拟状态写入失败")

    monkeypatch.setattr(finalize_context, "update_current_status", failed_update)
    with pytest.raises(OSError, match="模拟"):
        finalize_context.finalize(tmp_path, "W-finalize", "同一事实")
    before = tree_snapshot(tmp_path)
    with pytest.raises(ValueError, match="上次收口未完成"):
        finalize_context.finalize(tmp_path, "W-finalize", "同一事实")
    assert tree_snapshot(tmp_path) == before


def test_snapshot_failure_before_writing_preserves_project(tmp_path, monkeypatch):
    repository(tmp_path, ignore_workflow=False)
    before = tree_snapshot(tmp_path)
    original = subprocess.run

    def fail_index(command, **kwargs):
        if command == ["git", "ls-files", "--stage", "-z"]:
            raise subprocess.CalledProcessError(1, command)
        return original(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", fail_index)
    with pytest.raises(subprocess.CalledProcessError):
        finalize_context.finalize(tmp_path, "W-finalize", "快照不可读")
    assert tree_snapshot(tmp_path) == before


def test_git_executable_unavailable_preserves_non_git_usage(tmp_path, monkeypatch):
    scaffold_workflow.scaffold_project(tmp_path)
    task_context.create_work_item(tmp_path, "W-finalize", "收口", "任务", "")

    def missing_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", missing_git)
    first = finalize_context.finalize(tmp_path, "W-finalize", "非 Git 工作")
    assert first["recorded"]
    assert not finalize_context.finalize(tmp_path, "W-finalize", "非 Git 工作")["recorded"]


def test_workspace_symlink_is_not_dereferenced(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    repository(root, ignore_workflow=False)
    outside = tmp_path / "outside.txt"
    outside.write_text("外部内容")
    (root / "link").symlink_to(outside)
    first = finalize_context.finalize(root, "W-finalize", "检查链接")
    outside.write_text("外部变化不属于工作树链接变化")
    retry = finalize_context.finalize(root, "W-finalize", "检查链接")
    assert not retry["recorded"] and retry["path"] == first["path"]


@pytest.mark.parametrize("suffix", ["\n", "\n\n"])
def test_repository_name_trailing_newlines_are_preserved(tmp_path, suffix):
    root = tmp_path / ("repo" + suffix)
    root.mkdir()
    repository(root, ignore_workflow=False)
    first = finalize_context.finalize(root, "W-finalize", "特殊仓库路径")
    before = tree_snapshot(root)
    retry = finalize_context.finalize(root, "W-finalize", "特殊仓库路径")
    assert first["recorded"]
    assert not retry["recorded"] and retry["path"] == first["path"]
    assert tree_snapshot(root) == before


@pytest.mark.parametrize("depth", [1, 3])
def test_replaced_directory_symlink_does_not_read_external_children(tmp_path, depth, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    repository(root, ignore_workflow=False)
    directory = root / "tracked"
    child = Path(*(["nested"] * (depth - 1))) / "file.txt"
    tracked = directory / child
    tracked.parent.mkdir(parents=True)
    tracked.write_text("原工作树内容", encoding="utf-8")
    git(root, "add", "tracked")
    git(root, "commit", "-qm", "跟踪目录")
    outside = tmp_path / "outside"
    directory.rename(outside)
    directory.symlink_to(outside, target_is_directory=True)
    reads = []
    real_open = Path.open

    def inspect_open(path, *args, **kwargs):
        if path == tracked or outside in path.parents:
            reads.append(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", inspect_open)
    first = finalize_context.finalize(root, "W-finalize", "检查目录链接")
    assert not reads
    before_status = git(root, "status", "--porcelain=v1", "-z")
    external = outside / child
    external.write_text("仓库外变化", encoding="utf-8")
    assert git(root, "status", "--porcelain=v1", "-z") == before_status
    before = tree_snapshot(root)
    reads.clear()
    retry = finalize_context.finalize(root, "W-finalize", "检查目录链接")
    assert not reads
    assert not retry["recorded"] and retry["path"] == first["path"]
    assert tree_snapshot(root) == before


@pytest.mark.parametrize('fence', ['````md\r\n```', '  ~~~text'])
def test_managed_summary_preserves_user_bytes(tmp_path, fence):
    path = tmp_path / 'current-status.md'
    close = fence.strip()[0] * 5
    original = ('- 最近收口：手写  \r\n> - 最近收口：引用\r\n' + fence +
                '\r\n- 最近收口：示例\r\n' + close + '\r\n   ').encode()
    path.write_bytes(original)
    for summary in ['首次', '再次\n第二行']:
        finalize_context.update_current_status(tmp_path, summary)
        assert path.read_bytes().startswith(original)
    added = path.read_bytes()[len(original):]
    assert added.count('最近收口'.encode()) == 1 and '再次 第二行'.encode() in added
    assert b'\n' not in added.replace(b'\r\n', b'')


@pytest.mark.parametrize('reason', ['missing', 'artifact'])
def test_finalize_preflight_cli(tmp_path, reason):
    scaffold_workflow.scaffold_project(tmp_path)
    if reason == 'artifact':
        item = task_context.create_work_item(tmp_path, 'W-check', '检查', '任务', '')
        (item / 'progress/extra.json').write_text('{}')
    before = tree_snapshot(tmp_path)
    run = subprocess.run([sys.executable, '-B', finalize_context.__file__, str(tmp_path),
                          'W-check', '--summary', '回归'], text=True, capture_output=True)
    assert run.returncode == 1 and not run.stdout and tree_snapshot(tmp_path) == before
    assert 'Traceback' not in run.stderr and '请' in run.stderr
    assert ('不存在' if reason == 'missing' else '产物') in run.stderr


@pytest.mark.parametrize('extra', ['~~~\n', '## 自动收口摘要\n', '<!-- agent-workflow:finalize-summary:end -->\n',
                                  '## 自动收口摘要\n\n- 最近收口：历史\n'])
def test_ambiguous_status_is_preserved(tmp_path, extra, capsys):
    path = tmp_path / 'current-status.md'
    path.write_text('原文\n')
    finalize_context.update_current_status(tmp_path, '第一次')
    before = extra.encode() + path.read_bytes()
    path.write_bytes(before)
    finalize_context.update_current_status(tmp_path, '第二次')
    assert path.read_bytes() == before and '补建' in capsys.readouterr().err


def test_internal_value_error_still_diagnostic(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['finalize', str(tmp_path), 'W-test', '--summary', '说明'])
    def fail(*args):
        raise ValueError('内部故障')
    monkeypatch.setattr(finalize_context, 'finalize', fail)
    with pytest.raises(ValueError, match='内部故障'):
        finalize_context.main()


EXAMPLE = ('## 自动收口摘要\n\n<!-- agent-workflow:finalize-summary:start -->\n'
           '- 最近收口：培训样例\n<!-- agent-workflow:finalize-summary:end -->\n')


def test_v07_mixed_training_examples_and_real_section(tmp_path):
    path = tmp_path / 'current-status.md'
    examples = ('\ufeff````markdown\n```\n' + EXAMPLE + '`````\n\n'
                '1. 演练\n\n   ~~~md\n    ~~~\n' + EXAMPLE + '   ~~~~\t\n\n'
                + ''.join('> ' + row for row in EXAMPLE.splitlines(True)) + '\n'
                + ''.join('\t' + row for row in EXAMPLE.splitlines(True)) + '\n'
                + '    ```md\n    - 最近收口：缩进示例\n    ```\n\n'
                + '<pre class="培训">\n' + EXAMPLE + '</pre>\n\n'
                + '- 最近收口：手写  \n最后一行无换行')
    original = examples.replace('\n', '\r\n').encode()
    path.write_bytes(original)
    finalize_context.update_current_status(tmp_path, '初稿')
    first = path.read_bytes()
    assert first.startswith(original) and first.count('初稿'.encode()) == 1
    finalize_context.update_current_status(tmp_path, '核对\r\n通过')
    assert path.read_bytes() == first.replace('初稿'.encode(), '核对 通过'.encode())
    assert b'\n' not in first.replace(b'\r\n', b'')


@pytest.mark.parametrize('document', [
    '<pre>\n' + EXAMPLE + '</pre>\n', '<!--\n' + EXAMPLE + '-->\n',
    '## 培训示例\n\n' + EXAMPLE + '\n仅用作教学。\n',
    '课堂记录\u2028' + EXAMPLE, '    ' + EXAMPLE, '  ' + EXAMPLE,
    EXAMPLE.replace('\n\n', '\n手写说明\n'), EXAMPLE.replace('培训样例', ''),
    EXAMPLE + '<!-- agent-workflow:finalize-summary:start --\n',
    '##\t自动收口摘要  ##\n\n' + EXAMPLE, '~~~未闭合\n' + EXAMPLE,
])
def test_v07_never_replaces_uncertain_examples(tmp_path, document, capsys):
    path = tmp_path / 'current-status.md'
    original = document.replace('\n', '\r\n').encode()
    path.write_bytes(original)
    finalize_context.update_current_status(tmp_path, '真实摘要')
    after = path.read_bytes()
    assert after.startswith(original)
    if after == original:
        assert '补建' in capsys.readouterr().err
    else:
        assert document.startswith('<pre>') and '真实摘要'.encode() in after[len(original):]


def _v07_cli(project, item='W-check', summary='复核', *options):
    return subprocess.run([sys.executable, '-B', finalize_context.__file__, str(project),
                           item, '--summary', summary, *options], text=True, capture_output=True)


def test_v07_multiline_protocol_and_legacy_status(tmp_path):
    scaffold_workflow.scaffold_project(tmp_path)
    item = task_context.create_work_item(tmp_path, 'W-check', '培训', '任务', '')
    (item / '.state.json').unlink()
    (item / 'work-item.md').write_text('- ID：W-check\n- 状态：planned\n- 类型：任务\n- 标题：培训\n')
    status = item / 'current-status.md'
    original = '## 自动收口摘要\r\n\r\n- 最近收口：历史版本  '.encode()
    status.write_bytes(original)
    validation = item / 'validation-log.md'
    validation.write_bytes(b'# original\r\n')
    args = (tmp_path, item.name, '复核\r\n## 演练\n```md', '--test', '测试\n## 历史\r~~~')
    run = _v07_cli(*args)
    assert run.returncode == 0 and '补建' in run.stderr
    result = json.loads(run.stdout)
    assert result == {'recorded': True, 'pending_confirmation': True, 'path': result['path'],
                      'fingerprint': Path(result['path']).stem.split('-')[1]}
    assert status.read_bytes() == original and not (item / '.state.json').exists()
    for path in (Path(result['path']), validation):
        assert '- 摘要：复核 ## 演练 ```md\n' in path.read_text()
    assert '- 测试：测试 ## 历史 ~~~\n' in validation.read_text()
    assert validation.read_bytes().startswith(b'# original\r\n')
    before = tree_snapshot(tmp_path)
    retry = _v07_cli(*args)
    assert retry.returncode == 0 and tree_snapshot(tmp_path) == before
    assert json.loads(retry.stdout) == {'recorded': False, 'pending_confirmation': False,
                                       'path': result['path']}


@pytest.mark.parametrize('case', ['invalid_state', 'missing_state', 'status_bytes', 'log_dir',
                                   'log_link', 'log_hardlink', 'state_link', 'status_link',
                                   'log_bytes', 'readonly_status', 'readonly_log', 'cyclic_path',
                                   'nested', 'damaged', 'huge_id', 'blank', 'illegal'])
def test_v07_cli_refusal_is_read_only(tmp_path, case):
    import os
    project = tmp_path / '测试 空间'
    project.mkdir()
    scaffold_workflow.scaffold_project(project)
    item = task_context.create_work_item(project, 'W-check', '培训', '任务', '')
    state = item / '.state.json'
    status = item / 'current-status.md'
    log = item / 'validation-log.md'
    item_id, summary = item.name, '核对'
    if case == 'invalid_state':
        state.write_text('{bad')
    elif case == 'missing_state':
        state.unlink()
    elif case == 'status_bytes':
        status.write_bytes(b'\xff')
    elif case == 'log_bytes':
        log.write_bytes(b'\xff')
    elif case == 'readonly_status':
        status.chmod(0o444)
    elif case == 'readonly_log':
        log.write_text('只读历史')
        log.chmod(0o444)
    elif case == 'cyclic_path':
        project = tmp_path / '循环入口'
        project.symlink_to(project)
    elif case == 'log_dir':
        log.mkdir()
    elif case.endswith('link'):
        target = {'state_link': state, 'status_link': status}.get(case, log)
        outside = tmp_path / '外部历史'
        if target.exists():
            target.rename(outside)
        else:
            outside.write_text('必须保留')
        if case == 'log_hardlink':
            os.link(outside, target)
        else:
            target.symlink_to(outside)
    elif case == 'nested':
        (item.parent / '.agent-workflow').mkdir()
    elif case == 'damaged':
        (item / 'progress/finalize-bad.md').write_text('# 开发收口\n' + finalize_context.REPLAY_TAG + '\n')
    elif case == 'huge_id':
        item_id = 'W-' + 'x' * 300
    elif case == 'blank':
        summary = ' \n'
    elif case == 'illegal':
        item_id = '../W-check'
    before = tree_snapshot(tmp_path)
    run = _v07_cli(project, item_id, summary)
    assert tree_snapshot(tmp_path) == before
    assert run.returncode == 1 and not run.stdout and 'Traceback' not in run.stderr
    assert '无法收口' in run.stderr and '请' in run.stderr


def test_v07_api_refuses_invalid_markdown_before_writing(tmp_path):
    scaffold_workflow.scaffold_project(tmp_path)
    task_context.create_work_item(tmp_path, 'W-check', '培训', '任务', '')
    before = tree_snapshot(tmp_path)
    for summary, tests in [('摘要\x00正文', []), ('核对', ['测试\x00正文'])]:
        with pytest.raises(finalize_context.FinalizeRefusal, match='NUL'):
            finalize_context.finalize(tmp_path, 'W-check', summary, tests)
    assert tree_snapshot(tmp_path) == before
