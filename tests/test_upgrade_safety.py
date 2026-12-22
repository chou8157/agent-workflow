import json
import signal
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import document_baseline
import project_upgrade_transaction as transaction
import scaffold_workflow
import unified_upgrade
import upgrade_workflow


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(tmp_path / 'central'))
    root = tmp_path / 'example'
    scaffold_workflow.scaffold_project(root)
    (root / document_baseline.BASELINE_FILE).unlink()  # 旧版本项目缺少基线
    (root / '.agent-workflow/WORKFLOW_VERSION').write_text('6\n')
    return root


def test_recover_command(project, capsys):
    assert unified_upgrade.main(['recover-project', '--project', str(project), '--json']) == 0
    assert json.loads(capsys.readouterr().out)['status'] == 'unchanged'


def interrupt(project, monkeypatch, exception):
    write = transaction._write_json
    def stop(path, journal):
        write(path, journal)
        if journal['state'] == 'running':
            (project / document_baseline.BASELINE_FILE).write_text('人工新建')
            raise exception('中断')
    with monkeypatch.context() as context:
        context.setattr(transaction, '_write_json', stop)
        plan = unified_upgrade.build_plan(project)
        return unified_upgrade.apply_plan(plan, project, None, None, False, True, False)


def test_recovery_preserves_unknown_files(project, monkeypatch):
    with pytest.raises(KeyboardInterrupt):
        interrupt(project, monkeypatch, KeyboardInterrupt)
    version = project / '.agent-workflow/WORKFLOW_VERSION'
    version.write_text('手工修改')
    with pytest.raises(ValueError):
        transaction.recover(project)
    assert version.read_text() == '手工修改'
    assert (project / document_baseline.BASELINE_FILE).read_text() == '人工新建'


def test_pending_blocks_standalone(project, monkeypatch):
    with pytest.raises(KeyboardInterrupt):
        interrupt(project, monkeypatch, KeyboardInterrupt)
    with pytest.raises(ValueError, match='未完成'):
        upgrade_workflow.apply_safe_upgrade(project)


def test_exception_does_not_claim_external_write(project, monkeypatch):
    assert interrupt(project, monkeypatch, ValueError)['status'] == 'failed'
    assert (project / document_baseline.BASELINE_FILE).read_text() == '人工新建'


def test_stale_document_before_replace(project, monkeypatch):
    document_baseline.initialize_baseline(project)
    target = project / 'AGENTS.md'
    template = document_baseline._template
    monkeypatch.setattr(document_baseline, '_template', lambda path: template(path) + '\n新增规则\n')
    plan = unified_upgrade.build_plan(project)
    original = document_baseline._write_atomic
    def concurrent_save(path, raw, *args, **kwargs):
        if path == target:
            target.write_text('新条款')
        return original(path, raw, *args, **kwargs)
    monkeypatch.setattr(document_baseline, '_write_atomic', concurrent_save)
    result = unified_upgrade.apply_plan(plan, project, None, None, False, True, False)
    assert result['status'] == 'failed' and target.read_text() == '新条款'


def test_interrupted_recovery_resumes_and_verifies_backup(project, monkeypatch):
    def interrupt_document(*args):
        raise KeyboardInterrupt()
    with monkeypatch.context() as context:
        context.setattr(document_baseline, 'apply_plan', interrupt_document)
        with pytest.raises(KeyboardInterrupt):
            unified_upgrade.apply_plan(unified_upgrade.build_plan(project), project, None, None, False, True, False)
    version = project / '.agent-workflow/WORKFLOW_VERSION'
    assert version.read_text() == '7\n'
    path = next((project / transaction.CONTROL_DIR).glob('*/journal.json'))
    journal = json.loads(path.read_text())
    raw = path.read_bytes()
    journal['before_bytes']['.agent-workflow/WORKFLOW_VERSION'] = '00'
    path.write_text(json.dumps(journal))
    with pytest.raises(ValueError, match='备份'):
        transaction.recover(project)
    assert version.read_text() == '7\n'
    path.write_bytes(raw)
    with monkeypatch.context() as context:
        context.setattr(transaction, '_write_json', interrupt_document)
        with pytest.raises(KeyboardInterrupt):
            transaction.recover(project)
    assert transaction.recover(project)['status'] == 'recovered'
    assert version.read_text() == '6\n' and not transaction.pending(project)


def test_batch_selected_only_and_resume(project, monkeypatch):
    child = project / 'other'
    scaffold_workflow.scaffold_project(child)
    selected = unified_upgrade.batch_plan([project, project])
    assert len(selected['items']) == 1
    (child / 'AGENTS.md').write_text('未选项目')
    with pytest.raises(ValueError):
        unified_upgrade.batch_apply([project, child], selected['plan_fingerprint'])
    monkeypatch.setattr(scaffold_workflow, 'reconcile_global_registry', lambda *args: pytest.fail('升级不登记'))
    result = unified_upgrade.batch_apply([project], selected['plan_fingerprint'])
    assert result['items'][0]['status'] == 'upgraded'
    assert unified_upgrade.batch_plan([project])['items'][0]['status'] == 'unchanged'
    assert (child / 'AGENTS.md').read_text() == '未选项目'


def test_batch_unknown_and_unreachable(project):
    (project / '.agent-workflow/WORKFLOW_VERSION').unlink()
    result = unified_upgrade.batch_plan([project, project / 'unknown'])
    assert all(item['status'] == 'blocked' for item in result['items'])
    assert 'before_bytes' not in json.dumps(result)


@pytest.mark.parametrize('modified', ['existing', 'new', 'none'])
def test_killed_upgrade_recovery_cli(project, modified):
    script = '''
import os, signal, sys
from pathlib import Path
import document_baseline, unified_upgrade
def stop(*args):
    os.kill(os.getpid(), signal.SIGKILL)
document_baseline.apply_plan = stop
projects = [Path(sys.argv[1])]
unified_upgrade.batch_apply(projects, unified_upgrade.batch_plan(projects)['plan_fingerprint'])
'''
    interrupted = subprocess.run([sys.executable, '-B', '-c', script, str(project)], cwd=Path(unified_upgrade.__file__).parent)
    assert interrupted.returncode == -signal.SIGKILL and transaction.pending(project)
    version = project / '.agent-workflow/WORKFLOW_VERSION'
    target = version if modified == 'existing' else project / document_baseline.BASELINE_FILE
    if modified != 'none':
        target.write_text('中断后的人工资料')
    result = subprocess.run([sys.executable, '-B', unified_upgrade.__file__, 'recover-project', '--project', str(project), '--json'],
                            capture_output=True, text=True)
    if modified == 'none':
        assert result.returncode == 0 and version.read_text() == '6\n' and not transaction.pending(project)
    else:
        assert result.returncode != 0 and target.read_text() == '中断后的人工资料' and transaction.pending(project)


def test_batch_rechecks_identity_inside_lock(project, monkeypatch):
    preview = unified_upgrade.batch_plan([project])
    original = transaction.apply

    def change_identity(*args):
        (project / '.frontier-node.json').write_text('{"schema_version":1,"node_id":"new"}')
        return original(*args)

    monkeypatch.setattr(transaction, 'apply', change_identity)
    assert unified_upgrade.batch_apply([project], preview['plan_fingerprint'])['status'] == 'failed'
    assert (project / '.agent-workflow/WORKFLOW_VERSION').read_text() == '6\n'
    assert not (project / transaction.CONTROL_DIR).exists()


def project_files(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def apply_project(root):
    return unified_upgrade.apply_plan(unified_upgrade.build_plan(root), root, None, None, False, True, False)


def test_v7_noop_does_not_create_locks_or_journals(tmp_path):
    scaffold_workflow.scaffold_project(tmp_path)
    before = project_files(tmp_path)
    assert apply_project(tmp_path)['status'] == 'complete'
    assert project_files(tmp_path) == before


@pytest.mark.parametrize('missing', [False, True])
def test_old_project_keeps_manual_review_and_history_on_retry(project, missing):
    workflow = project / '.agent-workflow'
    root = project / 'AGENTS.md'
    root.write_bytes('订单服务\r\n先核对生产审批。'.encode())
    suggestion = upgrade_workflow.suggestion_path(root)
    suggestion.write_text('已审阅，保留原有约定。')
    core = workflow / '00-core/workflow.md'
    if missing:
        core.unlink()
    item = workflow / '30-records/work-items/W-legacy'
    (item / 'progress').mkdir(parents=True)
    task = item / 'work-item.md'
    task.write_text('# 工单分派\n\n- ID：`W-legacy`\n- 标题：工单分派\n- 类型：需求\n- 状态：completed\n- 父工作项：无\n')
    progress = item / 'progress/001.md'
    progress.write_text('旧工单已验收，日期未知。')
    report = workflow / '30-records/delivery/published/交付.md'
    report.parent.mkdir(parents=True)
    report.write_bytes('历史交付\r\n保持原件。'.encode())
    originals = {f: f.read_bytes() for f in [root, suggestion, task, progress, report]}
    assert apply_project(project)['status'] == 'pending'
    assert (workflow / 'WORKFLOW_VERSION').read_text() == '7\n' and core.exists()
    state = json.loads((item / '.state.json').read_text())
    assert state['completed_at_unknown'] and state['completed_at'] is None
    assert all(p.read_bytes() == raw for p, raw in originals.items())
    before = project_files(project)
    assert apply_project(project)['status'] == 'pending'
    assert project_files(project) == before


def review_conflict(project, monkeypatch):
    template = document_baseline._template
    original = template('AGENTS.md')
    root = project / 'AGENTS.md'
    root.write_text('项目独有的说明\n' + original)
    name = 'workflow-upgrade'
    unified_upgrade.apply_review(project, unified_upgrade.review_plan(project, name)['fingerprint'], name)
    root.write_text(root.read_text().replace('## 版本与增量更新', '## 人工版本'))
    new = original.replace('## 版本与增量更新', '## 模板版本')
    monkeypatch.setattr(document_baseline, '_template', lambda path: new if path == 'AGENTS.md' else template(path))
    plan = unified_upgrade.review_plan(project)
    action, = plan['documents']['actions']
    assert '人工版本' in action['content'] and '模板版本' in action['content']
    return plan['fingerprint'], Path(action['path'])


def test_stale_template_outside_conflict_invalidates_review(project, monkeypatch):
    fingerprint, target = review_conflict(project, monkeypatch)
    template = document_baseline._template
    monkeypatch.setattr(document_baseline, '_template', lambda path: '新版前言\n' + template(path) if path == 'AGENTS.md' else template(path))
    before = project_files(project)
    with pytest.raises(ValueError, match='指纹'):
        unified_upgrade.apply_review(project, fingerprint)
    assert not target.exists() and project_files(project) == before


def test_export_rechecks_original_at_write(project, monkeypatch):
    fingerprint, target = review_conflict(project, monkeypatch)
    root = project / 'AGENTS.md'
    write = document_baseline._write_atomic
    def external_save(path, *args, **kwargs):
        if path == target:
            root.write_text('人工解决完成')
        return write(path, *args, **kwargs)
    monkeypatch.setattr(document_baseline, '_write_atomic', external_save)
    with pytest.raises(ValueError, match='变化|变更'):
        unified_upgrade.apply_review(project, fingerprint)
    assert not target.exists() and root.read_text() == '人工解决完成'
    assert not transaction.pending(project)


@pytest.mark.parametrize('edited', [False, True])
def test_export_interruption_recovers_only_own_write(project, monkeypatch, edited):
    fingerprint, target = review_conflict(project, monkeypatch)
    originals = project_files(project)
    write = document_baseline._write_atomic
    def stop(*args, **kwargs):
        write(*args, **kwargs)
        raise KeyboardInterrupt()
    with monkeypatch.context() as patch:
        patch.setattr(document_baseline, '_write_atomic', stop)
        with pytest.raises(KeyboardInterrupt):
            unified_upgrade.apply_review(project, fingerprint)
    assert target.exists() and transaction.pending(project)
    if edited:
        target.write_text('人工补充的冲突处理意见')
        with pytest.raises(ValueError, match='保留现场'):
            transaction.recover(project)
        assert target.read_text() == '人工补充的冲突处理意见' and transaction.pending(project)
    else:
        assert transaction.recover(project)['status'] == 'recovered'
        assert not target.exists() and not transaction.pending(project)
    assert all((project / path).read_bytes() == raw for path, raw in originals.items())


def test_template_change_during_merge_cannot_become_baseline(project, monkeypatch):
    document_baseline.initialize_baseline(project)
    template = document_baseline._template
    root = project / 'AGENTS.md'
    original = root.read_bytes()
    baseline = (project / document_baseline.BASELINE_FILE).read_bytes()
    new = template('AGENTS.md') + '\n新增模板约定\n'
    monkeypatch.setattr(document_baseline, '_template', lambda path: new if path == 'AGENTS.md' else template(path))
    write = document_baseline._write_atomic
    def change_template(path, *args, **kwargs):
        nonlocal new
        if path == root:
            new += '未预检的规则\n'
        return write(path, *args, **kwargs)
    monkeypatch.setattr(document_baseline, '_write_atomic', change_template)
    assert apply_project(project)['status'] == 'failed'
    assert (project / document_baseline.BASELINE_FILE).read_bytes() == baseline and root.read_bytes() == original
    assert (project / '.agent-workflow/WORKFLOW_VERSION').read_text() == '6\n'


def test_existing_review_file_allows_cli_preview_but_blocks_both_fingerprints(project, monkeypatch, capsys):
    old, target = review_conflict(project, monkeypatch)
    target.write_bytes('旧版冲突审阅和人工批注\r\n'.encode())
    before = project_files(project)
    args = ['review-documents', '--project', str(project)]
    assert unified_upgrade.main(args) == 0
    preview = json.loads(capsys.readouterr().out)
    action, = preview['actions']
    assert '人工版本' in action['content'] and '模板版本' in action['content']
    assert preview['conflicts'][0]['path'] == str(target)
    assert preview['fingerprint'] != old and project_files(project) == before
    for fingerprint in (old, preview['fingerprint']):
        assert unified_upgrade.main(args + ['--apply-fingerprint', fingerprint]) == 4
        assert '已有冲突审阅文件' in capsys.readouterr().err
        assert project_files(project) == before
