"""试用 A 目录、生命周期与工作范围的隔离对照。"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'
sys.path.insert(0, str(SCRIPTS))
import finalize_context
import resume_context
import scaffold_workflow
import task_context


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')


def test_new_directory_does_not_adopt_existing_project(tmp_path):
    project = tmp_path / '调研 样本'
    args = [sys.executable, '-B', str(SCRIPTS / 'scaffold_workflow.py'), str(project), '--new-directory']
    subprocess.run(args, check=True, capture_output=True)
    assert task_context.list_work_items(project) == []
    entry = project / 'AGENTS.md'
    entry.write_text('已定标准与特殊约束')
    assert subprocess.run(args, capture_output=True).returncode == 2
    assert entry.read_text() == '已定标准与特殊约束'
    alias = tmp_path / '同名'
    alias.symlink_to(project, target_is_directory=True)
    args[-2] = str(alias)
    assert subprocess.run(args, capture_output=True).returncode == 2
    assert entry.read_text() == '已定标准与特殊约束'


def test_parent_progress_and_reopened_child(tmp_path):
    scaffold_workflow.scaffold_project(tmp_path)
    parent = task_context.create_work_item(tmp_path, 'W-parent', '对照', '验收', '')
    for name in ['W-report', 'W-demo']:
        task_context.create_work_item(tmp_path, name, '分项', '任务', parent.name)
        task_context.set_status(tmp_path, name, 'in_progress')
        assert task_context.read_state(parent)['status'] == 'in_progress'
        task_context.set_status(tmp_path, name, 'completed')
    overview = resume_context.resume_context(tmp_path, status_only=True)
    assert '已完成 2/2 项，待整体验收' in '\n'.join(resume_context._text(overview))
    assert task_context.read_state(parent)['status'] == 'in_progress'
    task_context.set_status(tmp_path, 'W-demo', 'in_progress', '补做遗漏实验')
    result = resume_context.resume_context(tmp_path)
    assert result['selected'] == 'W-demo'
    assert '已完成 1/2 项' in '\n'.join(resume_context._text(result))
    task_context.set_status(tmp_path, 'W-demo', 'blocked', '来源失效')
    assert '1 项受阻' in '\n'.join(resume_context._text(resume_context.resume_context(tmp_path)))


def test_unknown_previous_completion_is_preserved(tmp_path):
    scaffold_workflow.scaffold_project(tmp_path)
    item = task_context.create_work_item(tmp_path, 'W-old', '历史任务', '任务', '')
    state = task_context.read_state(item)
    state.update(status='completed', completed_at_unknown=True)
    state.pop('completed_at')
    (item / '.state.json').write_text(json.dumps(state))
    task_context.set_status(tmp_path, item.name, 'in_progress', '历史核对')
    previous = task_context.read_state(item)['completion_history'][0]
    assert previous['completed_at'] is None and previous['completed_at_unknown']


def test_git_subdirectory_does_not_read_or_attribute_sibling(tmp_path, monkeypatch):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    project = tmp_path / '工程 [1]'
    scaffold_workflow.scaffold_project(project)
    item = task_context.create_work_item(project, 'W-local', '对照', '任务', '')
    other = tmp_path / '无关的客户资料.txt'
    other.write_text('外层数据')
    (project / 'approved.py').write_text('print(1)')
    original = Path.open
    def check(path, *args, **kwargs):
        assert path != other
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', check)
    first = finalize_context.finalize(project, item.name, '复核范围')
    body = Path(first['path']).read_text()
    assert other.name not in body and 'approved.py' in body
    with original(other, 'w') as stream:
        stream.write('外层有变化')
    assert not finalize_context.finalize(project, item.name, '复核范围')['recorded']
    (project / 'approved.py').write_text('print(2)')
    assert finalize_context.finalize(project, item.name, '复核范围')['recorded']


@pytest.mark.parametrize('parent', ['W-absent', 'W-child', '../W-hidden'])
def test_bad_parent_cannot_break_existing_resume(tmp_path, parent):
    scaffold_workflow.scaffold_project(tmp_path)
    task_context.create_work_item(tmp_path, 'W-running', '正常任务', '任务', '')
    task_context.set_status(tmp_path, 'W-running', 'in_progress')
    with pytest.raises(ValueError):
        task_context.create_work_item(tmp_path, 'W-child', '新增样本', '调研', parent)
    assert not (task_context.work_items_dir(tmp_path) / 'W-child').exists()
    assert resume_context.resume_context(tmp_path)['selected'] == 'W-running'


def test_archive_remembers_completion_and_retries_do_not_write(tmp_path):
    scaffold_workflow.scaffold_project(tmp_path)
    item = task_context.create_work_item(tmp_path, 'W-end', '归档前完成', '验收', '')
    task_context.set_status(tmp_path, item.name, 'in_progress')
    state = task_context.set_status(tmp_path, item.name, 'completed')
    completed = task_context.read_state(item)['completed_at']
    task_context.set_status(tmp_path, item.name, 'archived')
    archived = task_context.read_state(item)
    assert archived['completed_at'] is None
    assert archived['completion_history'][-1]['completed_at'] == completed
    assert archived['completion_history'][-1]['archived_at'] == archived['updated_at']
    signature = state.stat().st_ino, state.stat().st_mtime_ns, state.read_bytes()
    task_context.set_status(tmp_path, item.name, 'archived')
    assert (state.stat().st_ino, state.stat().st_mtime_ns, state.read_bytes()) == signature


def test_cli_reopen_requires_reason_and_preserves_prior_state(tmp_path):
    scaffold_workflow.scaffold_project(tmp_path)
    item = task_context.create_work_item(tmp_path, 'W-checked', '试用验收', '验收', '')
    task_context.set_status(tmp_path, item.name, 'in_progress')
    path = task_context.set_status(tmp_path, item.name, 'completed')
    original = path.read_bytes()
    args = [str(tmp_path), 'set-status', item.name, 'in_progress']
    for extra in ([], ['--reason', '  ']):
        assert task_context.main(args + extra) == 2
        assert path.read_bytes() == original
    assert task_context.main(args + ['--reason', '复核遗漏样本']) == 0
    assert task_context.read_state(item)['completion_history'][-1]['reason'] == '复核遗漏样本'
