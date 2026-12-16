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
