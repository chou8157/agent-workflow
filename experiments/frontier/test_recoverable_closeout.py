"""收口中断、响应丢失与独立复做，项目和用户目录均为临时副本。"""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from experiments.frontier import activity_closeout, node_workflow

SCRIPTS = node_workflow.STABLE_SCRIPT.parent
sys.path.insert(0, str(SCRIPTS))
import finalize_context
import finalize_transaction
import scaffold_workflow
import task_context


@pytest.fixture
def item(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    scaffold_workflow.scaffold_project(tmp_path)
    path = task_context.create_work_item(tmp_path, 'W-alpha', '工具对照', '调研', '')
    task_context.set_status(tmp_path, path.name, 'in_progress')
    return path


def submit(root, operation='trial-1', summary='甲可离线，乙待查', **options):
    return activity_closeout.closeout(root, 'W-alpha', operation, '2026-12-22', summary,
                                      'completed', ['已复核甲的离线编辑'], **options)


def snapshot(item):
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in item.rglob('*') if p.is_file()}


def test_duplicate_state_after_preflight_stops_before_receipt(tmp_path, item, monkeypatch):
    path = task_context.state_path(item)
    replay = activity_closeout.LocalActivity.replay
    changed = {}

    def change_after_replay(self, *args):
        result = replay(self, *args)
        path.write_bytes(b'{"status":"blocked",' + path.read_bytes()[1:])
        changed.update(snapshot(item))
        return result

    monkeypatch.setattr(activity_closeout.LocalActivity, 'replay', change_after_replay)
    with pytest.raises(ValueError, match='重复键'):
        submit(tmp_path)
    assert snapshot(item) == changed


def test_identity_does_not_require_git_or_infer_lifecycle(tmp_path, item, monkeypatch):
    def no_git(*args, **kwargs):
        pytest.fail('新入口不依赖 Git')
    monkeypatch.setattr(subprocess, 'run', no_git)
    first = submit(tmp_path)
    assert first['recorded'] and first['registration'] == 'disabled'
    before = snapshot(item)
    assert submit(tmp_path)['record'] == first['record']
    for changes in ({'summary': '改了结论'}, {'lifecycle': 'completed'}):
        with pytest.raises(ValueError, match='冲突'):
            submit(tmp_path, **changes)
    assert snapshot(item) == before
    assert task_context.read_state(item)['status'] == 'in_progress'
    other = submit(tmp_path, 'trial-2', lifecycle='completed')
    assert other['record']['id'] != first['record']['id']
    state = task_context.read_state(item)
    assert state['status'] == 'completed' and len(state['activity_records']) == 2
    task_context.set_status(tmp_path, item.name, 'in_progress', '补核乙的来源')
    reopened = task_context.read_state(item)
    assert reopened['completion_history'][0]['completed_at'] == state['completed_at']
    assert reopened['completion_history'][0]['reason'] == '补核乙的来源'
    before = snapshot(item)
    assert not submit(tmp_path, 'trial-2', lifecycle='completed')['recorded']
    assert before == snapshot(item)


@pytest.mark.parametrize('step', ['receipt', 'progress', 'status', 'validation', 'state', 'response'])
def test_process_interruption_and_retry(tmp_path, item, step):
    # 使用独立进程在实际原子替换后立即退出，不运行 finally 或清理回调。
    program = '''
import os, sys
from pathlib import Path
from experiments.frontier import activity_closeout
sys.path.insert(0, sys.argv[1])
import finalize_transaction as tx
step = sys.argv[2]
write = tx.replace
names = {'.finalize-pending.json':'receipt','current-status.md':'status','validation-log.md':'validation','.state.json':'state'}
def interrupt(path, *args):
    write(path, *args)
    if names.get(path.name, 'progress') == step:
        os._exit(47)
tx.replace = interrupt
activity_closeout.closeout(Path(sys.argv[3]), 'W-alpha', 'trial-1', '2026-12-22', '甲可离线，乙待查',
                            'completed', ['已复核甲的离线编辑'], lifecycle='completed')
os._exit(48)
'''
    child = subprocess.run([sys.executable, '-B', '-c', program, str(SCRIPTS), step, str(tmp_path)],
                           cwd=SCRIPTS.parents[1], timeout=25)
    assert child.returncode == (48 if step == 'response' else 47)
    if step != 'response':
        incomplete = node_workflow.read_node(tmp_path, standalone=True)
        assert not incomplete['facts'] and incomplete['status'] == 'partial'
        assert '收口未完成' in str(incomplete['gaps'])
        with pytest.raises(ValueError, match='未完成'):
            task_context.set_status(tmp_path, item.name, 'blocked', '尚待批准')
        with pytest.raises(ValueError, match='冲突'):
            submit(tmp_path, 'trial-2')
    result = submit(tmp_path, lifecycle='completed')
    assert result['recorded'] == (step != 'response')
    assert not (item / task_context.PENDING).exists()
    assert len(list((item / 'progress').glob('closeout-*.md'))) == 1
    assert (item / 'validation-log.md').read_text().count('## 收口 ') == 1
    node = node_workflow.read_node(tmp_path, standalone=True)
    assert node['status'] == 'full' and node['facts'][0]['status'] == 'completed'
    assert len(node['facts'][0]['activity_records']) == 1


@pytest.mark.parametrize('modified', ['current-status.md', '.state.json', 'validation-log.md', '.finalize-pending.json'])
def test_retry_preserves_new_user_content(tmp_path, item, modified, monkeypatch):
    original = finalize_transaction.replace
    def stop(path, *args):
        if path.name == 'validation-log.md':
            raise OSError('模拟磁盘已满')
        original(path, *args)
    with monkeypatch.context() as patch:
        patch.setattr(finalize_transaction, 'replace', stop)
        with pytest.raises(OSError, match='磁盘已满'):
            submit(tmp_path)
    path = item / modified
    if modified.endswith('.json'):
        path.write_text(json.dumps(dict(json.loads(path.read_bytes()), extra='人工修订')))
    else:
        path.write_text('用户刚刚修改')
    before = snapshot(item)
    with pytest.raises(ValueError, match='核对'):
        submit(tmp_path)
    assert snapshot(item) == before


def test_recovery_legacy_requires_original_request(tmp_path, item, monkeypatch):
    original = finalize_transaction.replace
    def fail(path, *args):
        if path.name == 'validation-log.md':
            raise OSError('中断')
        original(path, *args)
    with monkeypatch.context() as patch:
        patch.setattr(finalize_transaction, 'replace', fail)
        with pytest.raises(OSError):
            finalize_context.finalize(tmp_path, item.name, '已查')
    with pytest.raises(ValueError, match='冲突'):
        finalize_context.finalize(tmp_path, item.name, '新内容', recover=True)
    result = finalize_context.finalize(tmp_path, item.name, '已查', recover=True)
    assert result['recorded'] and '`pending`' not in Path(result['path']).read_text()
    assert not finalize_context.finalize(tmp_path, item.name, '已查')['recorded']


def test_invalid_transition_and_evidence_conflict(tmp_path, item):
    before = snapshot(item)
    with pytest.raises(ValueError, match='reason'):
        submit(tmp_path, lifecycle='blocked')
    assert before == snapshot(item)
    result = submit(tmp_path)
    with Path(result['path']).open('a') as out:
        out.write('人工补充\n')
    before = snapshot(item)
    with pytest.raises(ValueError, match='不一致'):
        submit(tmp_path)
    assert before == snapshot(item)


def test_replay_repairs_registration_after_local_commit(tmp_path, item, monkeypatch):
    monkeypatch.delenv('AGENT_WORKFLOW_AUTO_REGISTER')
    commit = finalize_transaction.commit
    def stop(*args):
        commit(*args)
        raise SystemExit(49)
    with monkeypatch.context() as patch:
        patch.setattr(finalize_transaction, 'commit', stop)
        with pytest.raises(SystemExit):
            submit(tmp_path)
    before = snapshot(item)
    assert not (tmp_path / '.frontier-node.json').exists()
    result = submit(tmp_path)
    assert result['registration'] == 'checked' and not result['recorded']
    assert (tmp_path / '.frontier-node.json').is_file() and snapshot(item) == before


def test_legacy_recovery_refuses_changed_business_input(tmp_path, item, monkeypatch):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    business = tmp_path / '订单.md'
    business.write_text('2+3')
    with monkeypatch.context() as patch:
        write = finalize_transaction.replace
        def stop(path, *args):
            write(path, *args)
            if path.name == 'validation-log.md':
                raise OSError('写后中断')
        patch.setattr(finalize_transaction, 'replace', stop)
        with pytest.raises(OSError):
            finalize_context.finalize(tmp_path, item.name, '合计为 5')
    before = snapshot(item)
    business.write_text('3+2')
    with pytest.raises(ValueError, match='Git 内容已变化'):
        finalize_context.finalize(tmp_path, item.name, '合计为 5', recover=True)
    assert business.read_text() == '3+2' and before == snapshot(item)
    business.write_text('2+3')
    finalize_context.finalize(tmp_path, item.name, '合计为 5', recover=True)
    business.write_text('3+2')
    assert finalize_context.finalize(tmp_path, item.name, '合计为 5')['recorded']


def test_historical_unknown_completion_with_missing_time(tmp_path, item):
    state = task_context.read_state(item)
    state.update(status='completed', completed_at_unknown=True)
    state.pop('completed_at')
    task_context.write_json_atomic(item / '.state.json', state)
    submit(tmp_path, lifecycle='in_progress', reason='补核历史实验')
    previous = task_context.read_state(item)['completion_history'][0]
    assert previous['completed_at_unknown'] and previous['completed_at'] is None


def test_broken_stdout_keeps_result_and_reports_replay(tmp_path, item):
    args = [sys.executable, '-B', str(Path(activity_closeout.__file__).with_name('light_cli.py')),
            'closeout', '--project', str(tmp_path), '--item', item.name, '--operation-id', 'pipe-test',
            '--date', '2026-12-22', '--status', 'completed', '--summary', '已核对']
    read, write = os.pipe()
    os.close(read)
    with os.fdopen(write, 'wb') as output:
        first = subprocess.run(args, stdout=output, stderr=subprocess.PIPE, text=True, timeout=30)
    assert first.returncode == 2 and '本地收口已保存' in first.stderr and 'BrokenPipeError' not in first.stderr
    retry = subprocess.run(args, capture_output=True, check=True, timeout=30)
    assert not json.loads(retry.stdout)['recorded']
    assert len(task_context.read_state(item)['activity_records']) == 1


def test_concurrent_replacement_is_checked_under_item_lock(tmp_path, item, monkeypatch):
    # 另一进程在锁内原子替换状态时，锁外 lstat 可能看到已解除链接的旧 inode。
    from contextlib import contextmanager
    original_lock = task_context.state_lock
    original_lstat = Path.lstat
    held = False

    @contextmanager
    def observed_lock(*args, **kwargs):
        nonlocal held
        with original_lock(*args, **kwargs):
            held = True
            try:
                yield
            finally:
                held = False

    def concurrent_stat(path):
        info = original_lstat(path)
        if path == item / '.state.json' and not held:
            return os.stat_result((*info[:3], 0, *info[4:]))
        return info

    monkeypatch.setattr(task_context, 'state_lock', observed_lock)
    monkeypatch.setattr(Path, 'lstat', concurrent_stat)
    assert submit(tmp_path)['recorded']
    assert not submit(tmp_path)['recorded']


def test_invalid_checkout_without_lock_remains_unchanged(tmp_path, item):
    (item / '.state.json.lock').unlink()
    (item / 'validation-log.md').write_bytes(b'\xff')
    before = snapshot(item)
    with pytest.raises(ValueError, match='编码'):
        submit(tmp_path)
    assert snapshot(item) == before


def test_archived_item_accepts_only_original_replay(tmp_path, item):
    submit(tmp_path, lifecycle='completed')
    archived = submit(tmp_path, 'archive', lifecycle='archived')
    before = snapshot(item)
    assert not submit(tmp_path, lifecycle='completed')['recorded']
    assert submit(tmp_path, 'archive', lifecycle='archived')['record'] == archived['record']
    with pytest.raises(ValueError, match='归档'):
        submit(tmp_path, 'new-cycle')
    assert snapshot(item) == before


def test_reopening_via_closeout_requires_reason_before_writes(tmp_path, item):
    submit(tmp_path, lifecycle='completed')
    before = snapshot(item)
    with pytest.raises(ValueError, match='重开'):
        submit(tmp_path, 'retry', lifecycle='in_progress', reason='   ')
    assert snapshot(item) == before
    assert submit(tmp_path, 'retry', lifecycle='in_progress', reason='补验保存')['recorded']
    assert task_context.read_state(item)['completion_history'][0]['reason'] == '补验保存'


def test_upgrade_and_closeout_report_each_other(tmp_path, item):
    import project_upgrade_transaction as upgrade

    with upgrade.project_lock(tmp_path):
        before = snapshot(item)
        run = subprocess.run([sys.executable, '-B', str(Path(activity_closeout.__file__).with_name('light_cli.py')),
                              'closeout', '--project', str(tmp_path), '--item', item.name,
                              '--operation-id', 'during-upgrade', '--date', '2026-12-22',
                              '--summary', '核对资料', '--status', 'completed'],
                             text=True, capture_output=True, timeout=15)
        assert run.returncode == 2 and not run.stdout
        assert '项目正在升级' in run.stderr and '稍后重试' in run.stderr
        assert snapshot(item) == before
    (item / task_context.PENDING).write_text('{}')
    before = snapshot(item)
    with pytest.raises(ValueError, match='收口未完成'):
        upgrade.apply(tmp_path, {}, {})
    assert snapshot(item) == before


def test_archived_legacy_commands_only_replay_existing_facts(tmp_path, item):
    path = Path(finalize_context.finalize(tmp_path, item.name, '核对原始样本')['path'])
    ref = activity_closeout.evidence_ref(tmp_path, path.relative_to(tmp_path))
    payload = dict(id='first', summary='核对原始样本', status='completed', date='2026-12-22', evidence_refs=[ref])
    activity_closeout.append_activity(tmp_path, item.name, payload)
    task_context.set_status(tmp_path, item.name, 'archived')
    before = snapshot(item)
    assert not finalize_context.finalize(tmp_path, item.name, '核对原始样本')['recorded']
    assert activity_closeout.append_activity(tmp_path, item.name, payload)['status'] == 'unchanged'
    with pytest.raises(ValueError, match='归档'):
        finalize_context.finalize(tmp_path, item.name, '新增补验')
    assert snapshot(item) == before


def test_archived_record_refuses_new_id(tmp_path, item):
    result = submit(tmp_path, lifecycle='archived')
    before = snapshot(item)
    with pytest.raises(ValueError, match='归档'):
        activity_closeout.append_activity(tmp_path, item.name, dict(result['record'], id='recount'))
    assert snapshot(item) == before


@pytest.mark.parametrize('legacy', [False, True])
def test_new_session_can_review_exact_inputs_without_writing(tmp_path, item, monkeypatch, legacy):
    summary = '跨期核对\n保留争议  单'
    tests = ['单价  \n 2.30', '按票核验']
    original = finalize_transaction.save
    def stop(*args):
        original(*args)
        raise SystemExit(47)
    with monkeypatch.context() as patch:
        patch.setattr(finalize_transaction, 'save', stop)
        with pytest.raises(SystemExit):
            if legacy:
                finalize_context.finalize(tmp_path, item.name, summary, tests)
            else:
                activity_closeout.closeout(tmp_path, item.name, 'dec-22', '2026-12-22', summary, 'completed',
                                            tests, 'blocked', '等待退款')
    before = snapshot(item)
    command = [sys.executable, '-B', str(SCRIPTS / 'resume_context.py'), str(tmp_path)]
    overview = subprocess.run(command, text=True, capture_output=True, check=True).stdout
    assert '争议' not in overview and '--recovery-input' in overview
    preview = subprocess.run(command + ['--recovery-input', item.name], text=True, capture_output=True, check=True)
    assert snapshot(item) == before
    data = json.loads(preview.stdout)
    assert data['input']['summary'] == summary and data['input']['tests'] == tests
    assert data['input']['item'] == item.name
    if legacy:
        assert 'activity' not in data['input']
    else:
        assert data['input']['activity'] == dict(id='dec-22', date='2026-12-22', status='completed',
                                               lifecycle='blocked', reason='等待退款')
    path = item / task_context.PENDING
    plan = json.loads(path.read_bytes())
    plan['input']['summary'] = '被替换的文本'
    path.write_text(json.dumps(plan))
    invalid = subprocess.run(command + ['--recovery-input', item.name], text=True, capture_output=True)
    assert invalid.returncode == 2 and '被替换的文本' not in invalid.stdout and '损坏' in invalid.stderr


def test_independent_resume_warns_if_legacy_activity_missing(tmp_path, item):
    import resume_context
    submit(tmp_path)
    path = Path(finalize_context.finalize(tmp_path, item.name, '分步新增复核')['path'])
    before = snapshot(item)
    assert '分步收口' in str(resume_context.resume_context(tmp_path)['gaps'])
    node = node_workflow.read_node(tmp_path, standalone=True)
    # 兼容用户另选证据或先 record 的用法，只给核对提示，不虚构新活动或损坏状态。
    from experiments.frontier import mvp_light
    assert node['facts'][0]['unpaired_progress'] == [path.relative_to(tmp_path).as_posix()]
    assert '分步收口' in mvp_light.render_activity_window(node, '2026-12-22', '2026-12-22', scope='self')
    assert len(node['facts'][0]['activity_records']) == 1 and before == snapshot(item)
    ref = activity_closeout.evidence_ref(tmp_path, path.relative_to(tmp_path))
    payload = dict(id='second', summary='分步新增复核', status='completed', date='2026-12-22', evidence_refs=[ref])
    activity_closeout.append_activity(tmp_path, item.name, payload)
    assert node_workflow.read_node(tmp_path, standalone=True)['status'] == 'full'
    assert '分步收口' not in str(resume_context.resume_context(tmp_path)['gaps'])


def test_checkpoint_review_reports_durable_steps_and_never_follows_links(tmp_path, item, monkeypatch):
    import resume_context
    write = finalize_transaction.replace
    def stop(path, *args):
        write(path, *args)
        if path.name == 'current-status.md':
            raise SystemExit(47)
    with monkeypatch.context() as patch:
        patch.setattr(finalize_transaction, 'replace', stop)
        with pytest.raises(SystemExit):
            submit(tmp_path)
    before = snapshot(item)
    overview = resume_context.resume_context(tmp_path, item.name)
    assert overview['decision'] == 'recover' and overview['selected'] is None
    assert overview['pending_items'] == [item.name]
    entries = {Path(row['path']).name for row in overview['context'] if item.name in row['path']}
    assert entries == {'work-item.md', 'current-status.md', 'README.md'}
    data = finalize_transaction.review_input(item)
    assert data['steps'] == {'state': '待写入', 'progress': '已写入', 'status': '已写入', 'validation': '待写入'}
    assert snapshot(item) == before
    (item / 'validation-log.md').write_text('人工修订')
    assert finalize_transaction.review_input(item)['steps']['validation'] == '冲突'
    (item / 'progress').rename(item / '旧进展')
    (item / 'progress').symlink_to(item / '旧进展')
    with pytest.raises(ValueError, match='普通目录'):
        finalize_transaction.review_input(item)
