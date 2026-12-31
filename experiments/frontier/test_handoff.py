"""跨端写前保护及中断。受测程序均来自临时构建的完整包。"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from experiments.frontier import build_release, node_workflow

SCRIPTS = node_workflow.STABLE_SCRIPT.parent
sys.path.insert(0, str(SCRIPTS))
import scaffold_workflow
import task_context


@pytest.fixture(scope='module')
def runtime(tmp_path_factory):
    target = tmp_path_factory.mktemp('host') / 'agent-workflow'
    build_release.build(target)
    return target


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    directory = (tmp_path / '工作区').resolve()
    scaffold_workflow.scaffold_project(directory)
    for name, parent in [('W-base', ''), ('W-case', 'W-base')]:
        task_context.create_work_item(directory, name, '导出检查', '实验', parent)
        task_context.set_status(directory, name, 'in_progress')
    return directory


def snapshot(directory):
    return {p.relative_to(directory): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in directory.rglob('*') if p.is_file()}


def command(runtime, project, action, *args, refusal=None):
    before = snapshot(project)
    result = subprocess.run([sys.executable, '-B', str(runtime / 'scripts/frontier/light_cli.py'),
                             action, '--project', str(project), '--item', 'W-case', *args],
                            capture_output=True, text=True, cwd=project.parent, timeout=30)
    if action == 'handoff' or refusal:
        assert snapshot(project) == before
    if refusal:
        assert result.returncode == 2 and refusal in result.stderr and 'Traceback' not in result.stderr, result
    else:
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)


def request(operation='one'):
    return ['--operation-id', operation, '--date', '2026-12-22', '--status', 'completed',
            '--summary', '确认空值', '--test', '逐字段比对']


def access(review):
    return ['--access', 'write', '--expect-handoff', review['snapshot'], '--writers-stopped',
            '--source-package', review['runtime']['content_sha256']]


@pytest.mark.parametrize('name', ['W-case', 'W-base'])
@pytest.mark.parametrize('last', ['blocked', 'in_progress'])
def test_duplicate_status_rejects_handoff_and_closeout(runtime, project, name, last):
    task_context.set_status(project, name, 'blocked', '等待确认')
    blocked = command(runtime, project, 'handoff')
    assert blocked['decision'] == 'blocked'
    command(runtime, project, 'closeout', *request(), *access(blocked), refusal='受阻')
    path = project / node_workflow.ITEMS / name / '.state.json'
    original = path.read_bytes()
    first = 'blocked' if last == 'in_progress' else 'in_progress'
    fields = f'"status":"{first}","status":"{last}"'
    path.write_bytes(original.replace(b'"status": "blocked"', fields.encode()))
    command(runtime, project, 'handoff', refusal='重复键')
    command(runtime, project, 'closeout', *request(), *access(blocked), refusal='重复键')
    if name == 'W-case':
        command(runtime, project, 'closeout', *request(), refusal='重复键')
    path.write_bytes(original)
    assert command(runtime, project, 'handoff') == blocked
    task_context.set_status(project, name, 'in_progress')
    ready = command(runtime, project, 'handoff')
    assert ready['decision'] == 'resume'
    command(runtime, project, 'closeout', *request(), *access(blocked), refusal='变化')
    assert command(runtime, project, 'closeout', *request(), *access(ready))['recorded']


@pytest.mark.parametrize('has_lock', [True, False])
def test_duplicate_state_rejects_record(runtime, project, has_lock):
    item = node_workflow.ITEMS / 'W-case'
    path = project / item / '.state.json'
    if not has_lock:
        task_context.state_lock_path(path).unlink()
    path.write_bytes(b'{"status":"blocked",' + path.read_bytes()[1:])
    command(runtime, project, 'record', '--date', '2026-12-22', '--status', 'completed', '--summary', '确认空值',
            '--line-start', '1', '--line-end', '1', '--evidence', str(item / 'README.md'), refusal='重复键')


def test_duplicate_state_blocks_cross_client_retry(runtime, project, monkeypatch):
    start = command(runtime, project, 'handoff')
    interrupt(runtime, project, '.state.json', *request(), *access(start))
    monkeypatch.setenv('HOME', str(project.parent / '接手端'))
    pending = command(runtime, project, 'handoff')
    path = project / node_workflow.ITEMS / 'W-case/.state.json'
    original = path.read_bytes()
    path.write_bytes(b'{"activity_records":[],' + original[1:])
    command(runtime, project, 'handoff', refusal='重复键')
    command(runtime, project, 'closeout', *request(), *access(pending), refusal='重复键')
    path.write_bytes(original)
    checked = command(runtime, project, 'handoff')
    assert checked['decision'] == 'recover'
    command(runtime, project, 'closeout', *request(), *access(checked))
    done = command(runtime, project, 'handoff')
    assert not command(runtime, project, 'closeout', *request(), *access(done))['recorded']
    assert path.read_bytes() == original and len(json.loads(original)['activity_records']) == 1


def test_permissions_and_duplicate_arguments(runtime, project):
    review = command(runtime, project, 'handoff')
    for extra, reason in [(['--access', 'write'], '快照'), (['--expect-handoff', review['snapshot']], '只读'),
                          (access(review)[:4], '停写'), (access(review)[:5], '缺少原端'),
                          (access(review)[:-1] + ['0' * 64], '两端运行包内容不一致'),
                          (['--access', 'read-only'] + access(review), '重复'),
                          (access(review) + ['--expect-handoff', 'wrong'], '重复')]:
        command(runtime, project, 'closeout', *request(), *extra, refusal=reason)


@pytest.mark.parametrize('changed', ['AGENTS.md', '.agent-workflow/30-records/current-status.md',
                                    '.agent-workflow/30-records/work-items/W-base/work-item.md',
                                    '.agent-workflow/30-records/work-items/W-case/current-status.md'])
def test_stale_authority_and_parent(runtime, project, changed):
    review = command(runtime, project, 'handoff')
    with (project / changed).open('a', encoding='utf-8') as out:
        out.write('\n改为只读，停止本项后续写入。\n')
    command(runtime, project, 'closeout', *request(), *access(review), refusal='变化')


def test_wrong_project_or_runtime(runtime, project):
    review = command(runtime, project, 'handoff')
    other = project.parent / '同名副本'
    shutil.copytree(project, other)
    command(runtime, other, 'closeout', *request(), *access(review), refusal='变化')
    (other / '.agent-workflow/WORKFLOW_VERSION').write_text('8\n')
    command(runtime, other, 'handoff', refusal='版本')
    command(runtime, other, 'closeout', *request(), *access(review), refusal='版本')
    altered = project.parent / '异版'
    shutil.copytree(runtime, altered)
    (altered / 'SKILL.md').write_text('其他版本')
    command(altered, project, 'closeout', *request(), *access(review), refusal='交付包校验失败')


def test_parent_block_and_explicit_resume(runtime, project):
    task_context.set_status(project, 'W-base', 'blocked', '脱敏检查失败')
    review = command(runtime, project, 'handoff')
    assert review['decision'] == 'blocked' and review['chain'][1]['blocked_reason'] == '脱敏检查失败'
    command(runtime, project, 'closeout', *request(), *access(review), refusal='受阻')
    task_context.set_status(project, 'W-base', 'in_progress')
    command(runtime, project, 'closeout', *request(), *access(review), refusal='变化')
    checked = command(runtime, project, 'handoff')
    args = [*request(), '--set-status', 'completed']
    assert command(runtime, project, 'closeout', *args, *access(checked))['recorded']
    completed = command(runtime, project, 'handoff')
    assert completed['decision'] == 'reference'
    assert not command(runtime, project, 'closeout', *args, *access(completed))['recorded']
    command(runtime, project, 'closeout', *request('two'), *access(completed), refusal='查阅')


@pytest.mark.parametrize('change', ['missing', 'text', 'link', 'hardlink'])
def test_changed_evidence_never_authorizes_a_write(runtime, project, change):
    first = command(runtime, project, 'closeout', *request())
    old = command(runtime, project, 'handoff')
    path = Path(first['path'])
    elsewhere = project.parent / '不应读取.md'
    elsewhere.write_text('私有说明')
    if change == 'text':
        path.write_text('已过时\n')
    else:
        path.unlink()
        if change == 'link':
            path.symlink_to(elsewhere)
        elif change == 'hardlink':
            os.link(elsewhere, path)
    new = command(runtime, project, 'handoff')
    assert new['decision'] == 'review' and '私有说明' not in str(new)
    command(runtime, project, 'closeout', *request('two'), *access(old), refusal='变化')
    command(runtime, project, 'closeout', *request('two'), *access(new), refusal='证据')


@pytest.mark.parametrize('step', ['.finalize-pending.json', 'progress', 'current-status.md',
                                  'validation-log.md', '.state.json'])
def test_interrupted_handoff_in_new_home(runtime, project, step, monkeypatch):
    start = command(runtime, project, 'handoff')
    interrupt(runtime, project, step, *request(), *access(start))
    other = project.parent / '新会话'
    shutil.copytree(runtime, other)
    monkeypatch.setenv('HOME', str(project.parent / '接手端'))
    pending = command(other, project, 'handoff')
    assert pending['decision'] == 'recover' and not pending['evidence'] and '确认空值' not in str(pending)
    assert pending['chain'][0]['status'] == 'pending'
    review = subprocess.run([sys.executable, '-B', str(other / 'scripts/resume_context.py'),
                             str(project), '--recovery-input', 'W-case'],
                            capture_output=True, text=True, check=True, timeout=30)
    assert json.loads(review.stdout)['handoff_package'] == start['runtime']['content_sha256']
    command(other, project, 'closeout', *request(), *access(start), refusal='变化')
    command(other, project, 'closeout', *request(), '--access', 'read-only',
            '--expect-handoff', pending['snapshot'], refusal='只读')
    command(other, project, 'closeout', *request(), refusal='跨端')
    command(other, project, 'closeout', *request('two'), *access(pending), refusal='冲突')
    saved = command(other, project, 'closeout', *request(), *access(pending))
    assert saved['recorded']
    back = command(runtime, project, 'handoff')
    assert len(back['evidence']) == 1 and back['evidence'][0]['verified']
    assert not command(runtime, project, 'closeout', *request(), *access(back))['recorded']


def test_recheck_after_lock(project, runtime):
    """另一个写入方在持锁前改了工作项，不能沿用第一次校验。"""
    token = command(runtime, project, 'handoff')
    script = '''
from contextlib import contextmanager
import sys
from pathlib import Path
scripts = Path(sys.argv[1])
sys.path[:0] = [str(scripts), str(scripts / 'frontier')]
import light_cli, task_context
original = task_context.item_write
@contextmanager
def change(root, item, **options):
    with original(root, item, **options):
        with (item / 'work-item.md').open('a') as stream:
            stream.write('只读')
        yield
task_context.item_write = change
sys.exit(light_cli.main(sys.argv[2:]))
'''
    before = snapshot(project)
    result = subprocess.run([sys.executable, '-B', '-c', script, str(runtime / 'scripts'),
                             'closeout', '--project', str(project), '--item', 'W-case',
                             *request(), *access(token)], cwd=project, capture_output=True, text=True, timeout=30)
    assert result.returncode == 2 and '变化' in result.stderr
    after = snapshot(project)
    assert before.keys() == after.keys()
    assert [path for path in before if before[path] != after[path]] == [node_workflow.ITEMS / 'W-case/work-item.md']


def test_line_scope_and_only_last_three(runtime, project):
    item = project / node_workflow.ITEMS / 'W-case'
    proof = item / 'progress' / '逐项核对.md'
    proof.write_bytes('核对空行\r\n'.encode())
    subprocess.run([sys.executable, '-B', str(runtime / 'scripts/frontier/light_cli.py'), 'record',
                    '--project', str(project), '--item', 'W-case', '--date', '2026-12-22',
                    '--status', 'completed', '--summary', '测试行引用', '--line-start', '1', '--line-end', '1',
                    '--evidence', str(proof.relative_to(project))], check=True, capture_output=True, timeout=30)
    first = command(runtime, project, 'handoff')
    with proof.open('ab') as out:
        out.write('另一个任务结果\n'.encode())
    assert command(runtime, project, 'handoff') == first
    for op in ('a', 'b', 'c'):
        command(runtime, project, 'closeout', *request(op))
    proof.unlink()
    recent = command(runtime, project, 'handoff')
    assert len(recent['evidence']) == 3 and recent['decision'] == 'resume' and '末 3 条' in recent['gaps'][0]
    assert command(runtime, project, 'closeout', *request('d'), *access(recent))['recorded']


def interrupt(runtime, project, step, *args):
    code = '''
import os, sys
from pathlib import Path
scripts = Path(sys.argv[1])
sys.path[:0] = [str(scripts), str(scripts / 'frontier')]
import finalize_transaction as transaction
import light_cli
replace = transaction.replace
def crash(path, *args):
    replace(path, *args)
    if sys.argv[2] == path.name or sys.argv[2] == path.parent.name:
        os._exit(47)
transaction.replace = crash
sys.exit(light_cli.main(sys.argv[3:]))
'''
    result = subprocess.run([sys.executable, '-B', '-c', code, str(runtime / 'scripts'), step,
                             'closeout', '--project', str(project), '--item', 'W-case',
                             *args], cwd=project, timeout=30)
    assert result.returncode == 47


@pytest.mark.parametrize('step', ['.finalize-pending.json', '.state.json'])
def test_recovery_rechecks_all_three_previous_sources(runtime, project, step):
    prior = [command(runtime, project, 'closeout', *request(key)) for key in ('a', 'b', 'c')]
    args = [*request(), '--set-status', 'blocked', '--reason', '等待财务审阅']
    interrupt(runtime, project, step, *args, *access(command(runtime, project, 'handoff')))
    proof = Path(prior[0]['path'])
    body = proof.read_bytes()
    proof.write_text('原核对已撤回')
    check = command(runtime, project, 'handoff')
    assert check['decision'] == 'review' and check['gaps'] and '等待财务审阅' not in str(check)
    command(runtime, project, 'closeout', *args, *access(check), refusal='证据')
    proof.write_bytes(body)
    recovered = command(runtime, project, 'handoff')
    assert recovered['decision'] == 'recover' and not recovered['evidence']
    assert command(runtime, project, 'closeout', *args, *access(recovered))['recorded']
    assert command(runtime, project, 'handoff')['decision'] == 'blocked'


def test_guard_survives_second_crash_of_single_client_receipt(runtime, project):
    interrupt(runtime, project, 'progress', *request())
    cross = command(runtime, project, 'handoff')
    interrupt(runtime, project, 'current-status.md', *request(), *access(cross))
    command(runtime, project, 'closeout', *request(), refusal='跨端')
    again = command(runtime, project, 'handoff')
    assert command(runtime, project, 'closeout', *request(), *access(again))['recorded']


def test_blocked_commit_response_loss_cannot_run_new_work(runtime, project):
    args = [*request(), '--set-status', 'blocked', '--reason', '等待授权']
    result = command(runtime, project, 'closeout', *args, *access(command(runtime, project, 'handoff')))
    current = command(runtime, project, 'handoff')
    assert current['decision'] == 'blocked'
    before = snapshot(project)
    replay = command(runtime, project, 'closeout', *args, *access(current))
    assert not replay['recorded'] and replay['record'] == result['record'] and snapshot(project) == before
    command(runtime, project, 'closeout', *request('other'), *access(current), refusal='受阻')


def test_damaged_receipt_not_recommended_for_recovery(runtime, project):
    marker = project / node_workflow.ITEMS / 'W-case' / task_context.PENDING
    marker.write_text('原始私密参数')
    check = command(runtime, project, 'handoff')
    assert check['decision'] == 'review' and '原始私密参数' not in str(check)
    assert '损坏' in str(check['gaps'])
    command(runtime, project, 'closeout', *request(), *access(check), refusal='核对')


@pytest.mark.parametrize('extra', [['--project', '.'], ['--item', 'W-base'], ['--writers-stopped'],
                                   ['--operation-id', 'other'], ['--set-status', 'blocked', '--set-status', 'completed']])
def test_ambiguous_target_or_operation(runtime, project, extra):
    if extra[0] in ('--project', '--item'):
        command(runtime, project, 'handoff', *extra, refusal='重复')
    check = command(runtime, project, 'handoff')
    command(runtime, project, 'closeout', *extra, *request(), *access(check), refusal='重复')


def test_missing_project_never_selects_cwd_for_handoff(runtime, project):
    check = command(runtime, project, 'handoff')
    before = snapshot(project)
    cli = [sys.executable, '-B', str(runtime / 'scripts/frontier/light_cli.py')]
    for action, args in [('handoff', ['--project', '']), ('closeout', []), ('closeout', ['--project', ''])]:
        params = request() + access(check) if action == 'closeout' else []
        result = subprocess.run([*cli, action, '--item', 'W-case', *args, *params], cwd=project,
                                text=True, capture_output=True, timeout=30)
        assert result.returncode == 2 and ('--project' in result.stderr or '项目目录' in result.stderr)
        assert snapshot(project) == before
    # 保持旧单端入口使用当前目录。
    subprocess.run([*cli, 'closeout', '--item', 'W-case', *request()], cwd=project, check=True, timeout=30)


def test_copied_pending_receipt_cannot_resume_in_another_project(runtime, project):
    other = project.parent / '另一个项目'
    shutil.copytree(project, other)
    interrupt(runtime, project, '.finalize-pending.json', *request(), *access(command(runtime, project, 'handoff')))
    relative = node_workflow.ITEMS / 'W-case' / task_context.PENDING
    shutil.copyfile(project / relative, other / relative)
    wrong = command(runtime, other, 'handoff')
    assert wrong['decision'] == 'review'
    command(runtime, other, 'closeout', *request(), *access(wrong), refusal='工作空间不一致')
    assert command(runtime, project, 'closeout', *request(), *access(command(runtime, project, 'handoff')))['recorded']


def test_state_permission_revoked_before_cross_client_save(runtime, project):
    check = command(runtime, project, 'handoff')
    state = project / node_workflow.ITEMS / 'W-case/.state.json'
    state.chmod(0o444)
    command(runtime, project, 'closeout', *request(), *access(check), refusal='不可写')
    assert state.stat().st_mode & 0o777 == 0o444


def test_parent_cannot_pause_during_child_commit(runtime, project):
    """在回执创建前另开描述符竞争父项写锁，直到清除回执才允许变更父项。"""
    start = command(runtime, project, 'handoff')
    code = '''
import sys, fcntl
from pathlib import Path
scripts = Path(sys.argv[1])
sys.path[:0] = [str(scripts), str(scripts / 'frontier')]
import finalize_transaction as tx, light_cli, task_context
original = tx.replace
seen = []
def probe(path, *args):
    with (Path(sys.argv[2]) / '.state.json.lock').open('rb') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            seen.append(path.name)
        else:
            raise AssertionError('父项在子项提交时仍可更新')
    original(path, *args)
tx.replace = probe
assert light_cli.main(sys.argv[3:]) == 0
assert task_context.PENDING in seen and '.state.json' in seen
'''
    parent = project / node_workflow.ITEMS / 'W-base'
    subprocess.run([sys.executable, '-B', '-c', code, str(runtime / 'scripts'), str(parent),
                    'closeout', '--project', str(project), '--item', 'W-case', *request(), *access(start)],
                   check=True, cwd=project, timeout=30)
    task_context.set_status(project, 'W-base', 'blocked', '财务复核')
    assert command(runtime, project, 'handoff')['decision'] == 'blocked'


def test_report_reuses_only_identical_verified_references_within_one_read(runtime, project, monkeypatch):
    saved = command(runtime, project, 'closeout', *request())
    path = project / node_workflow.ITEMS / 'W-case/.state.json'
    state = json.loads(path.read_bytes())
    first = state['activity_records'][0]
    ref = first['evidence_refs'][0]
    state['activity_records'].extend(dict(first, id=str(n)) for n in range(100))
    for name, changes in [('scope', {'hash_scope': 'lines', 'line_end': 1}), ('hash', {'sha256': '0' * 64}),
                          ('range', {'line_end': ref['line_end'] + 1})]:
        state['activity_records'].append(dict(first, id=name, evidence_refs=[dict(ref, **changes)]))
    path.write_text(json.dumps(state))
    calls = []
    digest = node_workflow.evidence_digest

    def track(*args):
        calls.append(args[1:])
        return digest(*args)

    monkeypatch.setattr(node_workflow, 'evidence_digest', track)
    result = node_workflow.read_node(project, standalone=True)
    assert len(calls) == 4
    assert {g['activity_id'] for g in result['gaps']} == {'scope', 'hash', 'range'}
    assert sum(len(f['activity_records']) for f in result['facts']) == 101
    Path(saved['path']).write_text('历史依据变更')
    assert len(node_workflow.read_node(project, standalone=True)['gaps']) == 104


def test_missing_work_item_explains_refusal(runtime, project):
    (project / node_workflow.ITEMS / 'W-case').rename(project.parent / '保留移出项')
    command(runtime, project, 'handoff', refusal='工作项不存在')


def test_unavailable_parent_lock_leaves_clean_checkout(runtime, project):
    items = project / node_workflow.ITEMS
    parent = items / 'W-base'
    for item in (parent, items / 'W-case'):
        task_context.state_lock_path(task_context.state_path(item)).unlink()
    token = command(runtime, project, 'handoff')
    parent.chmod(0o555)
    try:
        command(runtime, project, 'closeout', *request(), *access(token), refusal='共享锁')
    finally:
        parent.chmod(0o755)
    assert command(runtime, project, 'closeout', *request(), *access(token))['recorded']


def test_replay_without_matching_activity_must_not_create_records(runtime, project):
    result = command(runtime, project, 'closeout', *request())
    item = project / node_workflow.ITEMS / 'W-case'
    status = json.loads((item / '.state.json').read_bytes())
    status['activity_records'] = []
    (item / '.state.json').write_text(json.dumps(status))
    token = command(runtime, project, 'handoff')
    command(runtime, project, 'closeout', *request(), *access(token), refusal='没有对应活动')
    assert Path(result['path']).is_file()


def test_nested_cwd_does_not_search_upward(runtime, project):
    subdirectory = project / '业务资料'
    subdirectory.mkdir()
    before = snapshot(project)
    command(runtime, subdirectory, 'handoff', refusal='工作空间根目录')
    assert snapshot(project) == before


@pytest.mark.parametrize('rule', ['00-core/preferences.md', '10-project/conventions.md',
                                  '20-gates/quality-gates.md', '20-gates/safety-gates.md'])
def test_rule_change_requires_fresh_handoff(runtime, project, rule):
    path = project / '.agent-workflow' / rule
    path.parent.mkdir(exist_ok=True)
    before = command(runtime, project, 'handoff')
    path.write_text('先核对验收来源。', encoding='utf-8')
    command(runtime, project, 'closeout', *request(), *access(before), refusal='变化')
    review = command(runtime, project, 'handoff')
    path.write_text('外发前须签字。', encoding='utf-8')
    command(runtime, project, 'closeout', *request(), *access(review), refusal='变化')
    path.unlink()
    command(runtime, project, 'closeout', *request(), *access(review), refusal='变化')
