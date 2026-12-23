"""V20 独立验收。父项完成门禁、只读接手和中断恢复。"""
import json
from pathlib import Path
import sys

import pytest

from experiments.frontier import activity_closeout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import finalize_transaction
import resume_context
import scaffold_workflow
import task_context as tasks


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    scaffold_workflow.scaffold_project(tmp_path)
    tasks.create_work_item(tmp_path, 'W-P', '整体验收', '任务', '')
    tasks.set_status(tmp_path, 'W-P', 'in_progress')
    tasks.create_work_item(tmp_path, 'W-C', '核实来源', '任务', 'W-P')
    return tmp_path


def snapshot(project):
    return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in project.rglob('*') if p.is_file()}


def close(project, item='W-P', lifecycle='completed', operation='accept'):
    return activity_closeout.closeout(project, item, operation, '2026-12-23', '核实来源',
                                      'completed', lifecycle=lifecycle)


@pytest.mark.parametrize('status', ['planned', 'in_progress', 'blocked', 'archived'])
@pytest.mark.parametrize('combined', [False, True])
def test_parent_refuses_unfinished_children_before_any_write(project, status, combined):
    if status != 'planned':
        tasks.set_status(project, 'W-C', status, '缺原件')
    before = snapshot(project)
    with pytest.raises(ValueError, match='W-C'):
        if combined:
            close(project)
        else:
            tasks.set_status(project, 'W-P', 'completed')
    assert snapshot(project) == before


@pytest.mark.parametrize('status', ['planned', 'blocked', 'in_progress'])
def test_old_completed_parent_requires_review(project, status):
    if status != 'planned':
        tasks.set_status(project, 'W-C', status, '缺原件')
    p = tasks.work_items_dir(project) / 'W-P'
    state = tasks.read_state(p)
    state.update(status='completed', completed_at_unknown=True)
    tasks.state_path(p).write_text(json.dumps(state))
    before = snapshot(project)
    for options in ({}, {'status_only': True}, {'item_id': 'W-C'}):
        result = resume_context.resume_context(project, **options)
        assert result['decision'] == 'review' and not result['selected']
        assert any('W-P' in gap and 'W-C' in gap for gap in result['gaps'])
    assert snapshot(project) == before


def complete_child(project):
    tasks.set_status(project, 'W-C', 'in_progress')
    tasks.set_status(project, 'W-C', 'completed')


@pytest.mark.parametrize('combined', [False, True])
def test_parent_acceptance_and_retry_after_reopen(project, combined):
    complete_child(project)
    parent = tasks.work_items_dir(project) / 'W-P'
    assert tasks.read_state(parent)['status'] == 'in_progress'
    if combined:
        assert close(project)['recorded']
    else:
        tasks.set_status(project, 'W-P', 'completed')
    assert tasks.read_state(parent)['status'] == 'completed'
    tasks.set_status(project, 'W-C', 'in_progress', '补核')
    before = snapshot(project)
    if combined:
        assert not close(project)['recorded']
        with pytest.raises(ValueError, match='W-C'):
            close(project, operation='second')
    else:
        tasks.set_status(project, 'W-P', 'completed')
    with pytest.raises(ValueError, match='已结束'):
        tasks.create_work_item(project, 'W-late', '新增需求', '任务', 'W-P')
    assert snapshot(project) == before
    assert resume_context.resume_context(project)['decision'] == 'review'


@pytest.mark.parametrize('after', [False, True])
def test_interrupted_parent_rechecks_only_before_commit(project, monkeypatch, after):
    complete_child(project)
    parent = tasks.work_items_dir(project) / 'W-P'
    replace = finalize_transaction.replace

    def interrupt(path, raw, expected):
        if path == tasks.state_path(parent):
            if after:
                replace(path, raw, expected)
            raise RuntimeError('中断')
        replace(path, raw, expected)

    with monkeypatch.context() as patch:
        patch.setattr(finalize_transaction, 'replace', interrupt)
        with pytest.raises(RuntimeError, match='中断'):
            close(project)
    tasks.set_status(project, 'W-C', 'in_progress', '重新验证')
    if not after:
        pending = snapshot(project)
        with pytest.raises(ValueError, match='W-C'):
            close(project)
        assert snapshot(project) == pending
        tasks.set_status(project, 'W-C', 'completed')
    close(project)
    assert not close(project)['recorded']
    assert not (parent / tasks.PENDING).exists()
    assert len(tasks.read_state(parent)['activity_records']) == 1
    if after:
        assert resume_context.resume_context(project)['decision'] == 'review'


def test_child_pending_or_inconsistent_subtree_blocks_parent(project):
    tasks.create_work_item(project, 'W-grand', '独立实验', '任务', 'W-C')
    tasks.set_status(project, 'W-grand', 'in_progress')
    tasks.set_status(project, 'W-grand', 'completed')
    tasks.set_status(project, 'W-C', 'completed')
    child = tasks.work_items_dir(project) / 'W-C'
    marker = child / tasks.PENDING
    marker.write_text('中断')
    with pytest.raises(ValueError, match='W-C'):
        close(project)
    marker.unlink()
    tasks.set_status(project, 'W-grand', 'in_progress', '补测')
    with pytest.raises(ValueError, match='W-grand'):
        tasks.set_status(project, 'W-P', 'completed')


@pytest.mark.parametrize('damage', ['missing', 'link', 'nested', 'malformed'])
def test_unverifiable_child_fails_closed(project, damage):
    child = tasks.work_items_dir(project) / 'W-C'
    path = tasks.state_path(child)
    if damage == 'nested':
        (child / tasks.WORKFLOW_DIR).mkdir()
    elif damage == 'malformed':
        path.write_text('{')
    else:
        path.rename(project / '旧状态')
        if damage == 'link':
            path.symlink_to(project / '旧状态')
    before = snapshot(project)
    with pytest.raises(ValueError, match='W-C'):
        close(project)
    assert snapshot(project) == before


def test_only_completion_reads_other_machine_states_once(project, monkeypatch):
    complete_child(project)
    other = tasks.create_work_item(project, 'W-other', '无关工作', '任务', '')
    opened = []
    original = Path.open

    def observe(path, *args, **kwargs):
        if other in path.parents:
            opened.append(path.name)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', observe)
    resume_context.resume_context(project, 'W-C')
    tasks.set_status(project, 'W-P', 'blocked', '等待验收')
    tasks.set_status(project, 'W-P', 'in_progress')
    close(project, lifecycle=None, operation='progress')
    assert not opened
    close(project)
    assert not close(project)['recorded']
    assert opened == ['.state.json']


@pytest.mark.parametrize('combined', [False, True])
def test_child_cannot_change_between_inventory_and_commit(project, monkeypatch, combined):
    complete_child(project)
    child = tasks.work_items_dir(project) / 'W-C'
    original = tasks.require_children_completed
    calls = []

    def compete(item):
        original(item)
        with pytest.raises(ValueError, match='稍后重试'):
            with tasks.item_write(project, child, timeout=0):
                pytest.fail('盘点与提交之间不应允许子项写入')
        calls.append(item.name)

    monkeypatch.setattr(tasks, 'require_children_completed', compete)
    if combined:
        close(project)
    else:
        tasks.set_status(project, 'W-P', 'completed')
    assert calls == ['W-P']
    with tasks.item_write(project, child, timeout=0):
        assert tasks.read_state(child)['status'] == 'completed'


@pytest.mark.parametrize('combined', [False, True])
def test_checkout_without_lock_does_not_create_one_on_refusal(project, combined):
    parent = tasks.work_items_dir(project) / 'W-P'
    tasks.state_lock_path(tasks.state_path(parent)).unlink()
    before = snapshot(project)
    with pytest.raises(ValueError, match='W-C'):
        if combined:
            close(project)
        else:
            tasks.set_status(project, 'W-P', 'completed')
    assert snapshot(project) == before


def test_reopened_checkout_distinguishes_prior_acceptance_from_new_one(project):
    complete_child(project)
    assert close(project)['recorded']
    tasks.set_status(project, 'W-P', 'in_progress', '核对影响')
    tasks.set_status(project, 'W-C', 'in_progress', '补测')
    parent = tasks.work_items_dir(project) / 'W-P'
    tasks.state_lock_path(tasks.state_path(parent)).unlink()
    prior = tasks.state_path(parent).read_bytes()
    assert not close(project)['recorded']
    assert tasks.state_path(parent).read_bytes() == prior
    with pytest.raises(ValueError, match='W-C'):
        close(project, operation='again')


@pytest.mark.parametrize('combined', [False, True])
def test_checkout_completion_does_not_repeat_inventory(project, monkeypatch, combined):
    complete_child(project)
    parent = tasks.work_items_dir(project) / 'W-P'
    tasks.state_lock_path(tasks.state_path(parent)).unlink()
    seen = []
    read = tasks.read_state

    def observe(item):
        if item.name == 'W-C':
            seen.append(item.name)
        return read(item)

    monkeypatch.setattr(tasks, 'read_state', observe)
    if combined:
        close(project)
    else:
        tasks.set_status(project, 'W-P', 'completed')
    assert seen == ['W-C']


@pytest.mark.parametrize('combined', [False, True])
def test_parent_refuses_modified_child_closeout_evidence(project, combined):
    tasks.set_status(project, 'W-C', 'in_progress')
    close(project, item='W-C', operation='verify-child')
    child = tasks.work_items_dir(project) / 'W-C'
    evidence = next((child / 'progress').glob('closeout-*.md'))
    original = evidence.read_bytes()
    evidence.write_bytes(original + '原结论有争议'.encode())
    before = snapshot(project)
    with pytest.raises(ValueError, match='W-C.*证据'):
        if combined:
            close(project)
        else:
            tasks.set_status(project, 'W-P', 'completed')
    assert snapshot(project) == before
    evidence.write_bytes(original)
    assert close(project)['recorded']
