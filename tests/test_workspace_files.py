"""指定文件的持续许可、单独变化、撤权与离线版本。所有路径均为合成样本。"""
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import scaffold_workflow
import task_context
import workspace
import workspace_archive as archive
import workspace_backup as backup
import workspace_inventory as inventory
import workspace_restore as restore
import workspace_store as store
from test_workspace_coverage import report_pdf, workbook


NOTE = 'ideas/调研笔记.md'
COST = 'outputs/成本 表.xlsx'
REPORT = 'output/pdf/报告.pdf'


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    project = tmp_path / '调研'
    scaffold_workflow.scaffold_project(project)
    for name, raw in [(NOTE, b'notes'), (COST, workbook()), (REPORT, report_pdf())]:
        (project / name).parent.mkdir(parents=True)
        (project / name).write_bytes(raw)
    return project


def args(root, *names):
    return ['policy', str(root), '--mode', 'on', '--retention', 'rotate',
            *[flag for name in names for flag in ('--file', name)]]


def grant(root, *names, extra=()):
    command = [*args(root, *names), *extra]
    preview = workspace.execute(command)
    assert preview['status'] == 'preview'
    return workspace.execute(command + ['--authorize', '--apply', preview['plan']])


def test_file_only_change_and_offline_versions(root, tmp_path, monkeypatch):
    def forbidden(*args):
        pytest.fail('未授权全根盘点')
    monkeypatch.setattr(inventory, 'inventory', forbidden)
    names = [NOTE, COST, REPORT]
    (root / 'ideas/其他.md').write_bytes(b'not selected')
    preview = workspace.execute(args(root, *names))
    assert set(preview['files']) == set(names) and not store.storage().exists()
    assert preview['bytes'] > sum((root / n).stat().st_size for n in names)
    applied = grant(root, *names)
    assert applied['authorized'] and applied['coverage']['external_count'] == 3
    assert not backup.history(root)
    first = {name: (root / name).read_bytes() for name in names}
    a = backup.backup(root)
    changed = root / 'replacement'
    changed.write_bytes(workbook(n=8))
    changed.replace(root / COST)
    second = {**first, COST: (root / COST).read_bytes()}
    b = backup.backup(root)
    assert a['status'] == b['status'] == 'created' and a['path'] != b['path']
    assert backup.backup(root)['status'] == 'unchanged'
    assert not backup.export(root, tmp_path / 'manual')['external']
    root.rename(tmp_path / '原端离线')
    result = workspace.execute(['history', str(root), '--file', COST])
    assert [v['sha256'] for v in result['versions']] == [hashlib.sha256(x[COST]).hexdigest() for x in (second, first)]
    assert result['versions'][0]['path'] == b['path']
    for i, (row, expected) in enumerate(((a, first), (b, second))):
        monkeypatch.setenv('HOME', str(tmp_path / ('新端%d' % i)))
        pack, target = Path(row['path']), tmp_path / ('恢复%d' % i)
        files, meta = archive.read_archive(pack)
        assert set(meta['external']) == set(names) and not any(k in str(meta) for k in ('file_bindings', '其他.md'))
        plan = restore.restore(pack, target)
        assert not target.exists() and plan['status'] == 'preview'
        assert restore.restore(pack, target, apply=plan['plan'], stopped=True, trust=True)['status'] == 'restored'
        assert not store.policy(target)['authorized']
        assert all((target / n).read_bytes() == expected[n] for n in names)


def test_partial_revoke_never_opens_missing_file_and_preserves_previous_point(root):
    grant(root, NOTE, COST)
    a = backup.backup(root)
    (root / COST).unlink()
    with pytest.raises(ValueError):
        backup.backup(root)
    assert [row['path'] for row in backup.history(root)] == [a['path']]
    workspace.execute(['policy', str(root), '--remove-file', COST])
    b = backup.backup(root)
    assert restore.inspect(Path(b['path']))['external'] == [NOTE]
    history = workspace.execute(['history', str(root), '--file', COST])
    assert history['coverage']['latest'] == b['path'] and history['versions'][0]['path'] == a['path']
    assert history['coverage']['latest_file'] == a['path']
    assert history['coverage']['verification'] == 'archive'
    assert '尚未检查包内清单' not in history['coverage']['summary']
    absent = workspace.execute(['history', str(root), '--file', REPORT])
    assert absent['coverage']['latest_file'] is None and not absent['versions']
    store.configure(root, mode='off')
    assert backup.backup(root)['status'] == 'disabled'
    store.configure(root, mode='on')
    assert backup.backup(root)['status'] == 'unchanged'
    store.configure(root, revoke=True)
    assert backup.backup(root)['status'] == 'unauthorized'
    assert not store.policy(root).get('file_bindings') and len(backup.history(root)) == 2


def test_preview_cannot_be_reused_after_policy_or_content_change(root):
    cmd = args(root, NOTE)
    preview = workspace.execute(cmd)
    apply = cmd + ['--authorize', '--apply', preview['plan']]
    (root / NOTE).write_bytes(b'new notes')
    with pytest.raises(ValueError):
        workspace.execute(apply)
    assert not store.policy(root)['authorized']
    (root / NOTE).write_bytes(b'notes')
    grant(root, NOTE)
    store.configure(root, revoke=True)
    with pytest.raises(ValueError):
        workspace.execute(apply)
    assert not store.policy(root)['authorized']


@pytest.mark.parametrize('kind', ['symlink', 'hardlink', 'nested', 'replaced', 'credential', 'deadline', 'paths', 'corrupt_xlsx'])
def test_unsafe_change_stops_entire_backup(root, monkeypatch, kind):
    grant(root, NOTE, COST, extra=['--grant', 'paths'])
    first = backup.backup(root)
    path = root / NOTE
    if kind in ('symlink', 'hardlink'):
        path.unlink()
        if kind == 'symlink':
            path.symlink_to(root / REPORT)
        else:
            import os
            os.link(root / REPORT, path)
    elif kind == 'nested':
        (path.parent / '.agent-workflow').mkdir()
    elif kind == 'replaced':
        path.parent.rename(root / '前一目录')
        path.parent.mkdir()
        path.write_bytes(b'second')
        original = inventory._file
        def guarded(parent, name, info):
            assert name != path.name
            return original(parent, name, info)
        monkeypatch.setattr(inventory, '_file', guarded)
    elif kind == 'corrupt_xlsx':
        (root / COST).write_bytes(b'broken')
    else:
        path.write_text({'credential': 'token=example', 'deadline': '保留至 2028-10-01', 'paths': '/Users/example/data'}[kind])
    with pytest.raises(ValueError) as error:
        backup.backup(root)
    assert path.name not in str(error.value)
    assert [r['path'] for r in backup.history(root)] == [first['path']]


def test_absolute_permission_is_scoped_to_one_file(root):
    (root / NOTE).write_text('/Users/example/cost')
    with pytest.raises(ValueError, match='绝对路径'):
        workspace.execute(args(root, NOTE) + ['--grant', 'paths'])
    with pytest.raises(ValueError):
        workspace.execute(args(root, NOTE) + ['--file-paths', NOTE])
    grant(root, NOTE, REPORT, extra=['--grant', 'paths', '--file-paths', NOTE])
    assert backup.backup(root)['status'] == 'created'
    (root / REPORT).write_bytes(b'%PDF-1.4\n/Users/example/path')
    with pytest.raises(ValueError, match='绝对路径'):
        backup.backup(root)


@pytest.mark.parametrize('flags', [('--file', NOTE), ('--file', '../bad.md'), ('--file', '.agent-workflow/README.md'),
                                   ('--file', 'ideas'), ('--file', 'ideas/*'), ('--file', 'ideas/.env'),
                                   ('--file-paths', COST), ('--authorize',), ('--apply', 'x'),
                                   ('--remove-file', NOTE), ('--revoke',)])
def test_bad_requests_never_write_policy(root, flags):
    with pytest.raises(ValueError):
        workspace.execute([*args(root, NOTE), *flags])
    assert not store.storage().exists()


def test_consent_switch_and_return_to_legacy(root, monkeypatch):
    grant(root, NOTE, COST)
    old = store.settings_path(root)
    assert json.loads(old.read_bytes())['mode'] == 'files-v1'
    with pytest.raises(ValueError):
        store.configure(root, authorize=True, retention='rotate')
    with pytest.raises(ValueError):
        store.configure(root, remove_files=[NOTE, REPORT])
    cmd = args(root, COST)
    preview = workspace.execute(cmd)
    assert preview['removed'] == [NOTE]
    store.configure(root, remove_files=[COST])
    with monkeypatch.context() as stopped:
        stopped.setattr(inventory, 'external_parent', lambda *a: pytest.fail('撤销后不能重读'))
        with pytest.raises(ValueError):
            workspace.execute(cmd + ['--authorize', '--apply', preview['plan']])
        store.configure(root, remove_files=[NOTE])
    restored = json.loads(old.read_bytes())
    assert restored['mode'] == 'on' and not restored.get('file_bindings')
    assert backup.backup(root)['coverage']['external_count'] == 0


def test_no_snapshot_with_drift_then_retry_and_history_damage(root, monkeypatch):
    grant(root, NOTE)
    a = backup.backup(root)
    original = archive.write_archive
    def drift(*params):
        original(*params)
        (root / NOTE).write_bytes(b'v3')
    (root / NOTE).write_bytes(b'v2')
    with monkeypatch.context() as change:
        change.setattr(archive, 'write_archive', drift)
        with pytest.raises(ValueError):
            backup.backup(root)
    assert len(backup.history(root)) == 1
    b = backup.backup(root)
    Path(b['path']).write_bytes(b'bad')
    result = workspace.execute(['history', str(root), '--file', NOTE])
    assert result['unchecked'] == 1 and result['versions'][0]['path'] == a['path']


def test_creation_closeout_and_retry_use_same_policy(root, capsys):
    from experiments.frontier import activity_closeout
    import finalize_context
    grant(root, NOTE)
    item = task_context.create_work_item(root, 'W-files', '报告', '调研', '')
    assert '工作流外成果 1 件' in capsys.readouterr().err
    task_context.set_status(root, 'W-files', 'in_progress')
    simple = finalize_context.finalize(root, 'W-files', '阶段一')
    assert simple['backup']['coverage']['external_count'] == 1
    (root / NOTE).unlink()
    op = (root, 'W-files', 'second', '2026-12-31', '阶段二', 'completed')
    combined = activity_closeout.closeout(*op)
    assert combined['recorded'] and combined['backup']['status'] == 'failed'
    (root / NOTE).write_bytes(b'again')
    assert backup.backup(root)['status'] == 'created'
    assert not activity_closeout.closeout(*op)['recorded']
    assert len(task_context.read_state(item)['activity_records']) == 1


def test_cli_preview_apply_and_remove(root, capsys):
    cmd = args(root, NOTE, REPORT)
    assert workspace.main(cmd) == 0
    token = json.loads(capsys.readouterr().out)['plan']
    assert workspace.main(cmd + ['--authorize', '--apply', token]) == 0
    assert workspace.main(['policy', str(root), '--remove-file', NOTE, '--remove-file', REPORT]) == 0
    assert not store.policy(root).get('file_bindings')
    assert workspace.main(['history', str(root), '--file', NOTE, '--file', REPORT]) == 1


def test_export_does_not_restore_concurrently_revoked_grant(root, tmp_path, monkeypatch):
    grant(root, NOTE)
    pack = tmp_path / 'manual.awpack'
    plan = backup.export(root, pack)
    original = backup.capture
    def revoke_after_read(*params, **options):
        result = original(*params, **options)
        monkeypatch.setattr(backup, 'capture', original)
        store.configure(root, revoke=True)
        return result
    monkeypatch.setattr(backup, 'capture', revoke_after_read)
    with pytest.raises(ValueError, match='授权'):
        backup.export(root, pack, apply=plan['plan'], stopped=True, retain=True)
    assert not store.policy(root)['authorized'] and not pack.exists()


def test_apply_refuses_replaced_directory_before_read(root, monkeypatch):
    cmd = args(root, NOTE)
    plan = workspace.execute(cmd)
    folder = (root / NOTE).parent
    folder.rename(root / '移出')
    folder.mkdir()
    (root / NOTE).write_bytes(b'notes')
    monkeypatch.setattr(backup, 'capture', lambda *a, **k: pytest.fail('不应读取替代目录中的文件'))
    with pytest.raises(ValueError, match='上级目录'):
        workspace.execute(cmd + ['--authorize', '--apply', plan['plan']])


def test_old_policy_cannot_be_restored_by_import_protection(root, monkeypatch):
    grant(root, NOTE)
    previous = store.policy(root)
    store.configure(root, revoke=True)
    monkeypatch.setattr(backup, 'remember', lambda *a: pytest.fail('不得写回旧许可'))
    with pytest.raises(ValueError, match='授权'):
        backup.protection(root, previous, {}, {}, lambda: None)


@pytest.mark.parametrize('name', [NOTE, REPORT])
def test_unverifiable_replacement_blocks_rotation(root, name):
    grant(root, name)
    before = backup.backup(root)
    (root / name).write_bytes(b'\x00\xff')
    with pytest.raises(ValueError):
        backup.backup(root)
    assert [row['path'] for row in backup.history(root)] == [before['path']]


def watch_markdown(monkeypatch, name=NOTE):
    import workspace_assets as assets
    reads, screens = [], []
    read, check = assets._read, assets._check_text

    def observed_read(root, path, *args):
        data = read(root, path, *args)
        if path == name:
            reads.append(data)
        return data

    def observed_check(text, grants):
        if text.startswith('sample-'):
            screens.append(text)
        check(text, grants)

    monkeypatch.setattr(assets, '_read', observed_read)
    monkeypatch.setattr(assets, '_check_text', observed_check)
    return reads, screens


@pytest.mark.parametrize('after_save', [True, False])
def test_daily_markdown_rereads_but_screens_once_per_backup(root, monkeypatch, after_save):
    (root / NOTE).write_text('sample-a')
    reads, screens = watch_markdown(monkeypatch)
    grant(root, NOTE)
    assert screens == ['sample-a'] * 3  # 预览一次，授权确认仍独立复查两次
    for value, status in [('sample-a', 'created'), ('sample-a', 'unchanged'), ('sample-b', 'created')]:
        reads.clear()
        screens.clear()
        (root / NOTE).write_text(value)
        assert backup.backup(root, after_save=after_save)['status'] == status
        assert reads == [value.encode()] * 2
        assert screens == [value]
    assert len(backup.history(root)) == 2


@pytest.mark.parametrize('replacement', ['sample-b', 'sample-token=example', 'sample-保留至 2030-01-01',
                                         'sample- /Users/example/file'])
def test_markdown_changed_during_unchanged_recheck_is_screened_again(root, monkeypatch, replacement):
    (root / NOTE).write_text('sample-a')
    grant(root, NOTE)
    backup.backup(root)
    before = backup.history(root)
    reads, screens = watch_markdown(monkeypatch)
    stable = backup._stable

    def change(*args, **kwargs):
        (root / NOTE).write_text(replacement)
        stable(*args, **kwargs)

    monkeypatch.setattr(backup, '_stable', change)
    with pytest.raises(ValueError):
        backup.backup(root)
    assert screens == ['sample-a', replacement]
    assert reads == [b'sample-a', replacement.encode()]
    assert backup.history(root) == before


def test_markdown_permission_and_previous_dict_do_not_grant_reuse(root, monkeypatch):
    other = 'ideas/其他.MD'
    value = 'sample- /Users/example/path'
    (root / NOTE).write_text(value)
    (root / other).write_text('sample-b')
    grant(root, NOTE, other, extra=['--grant', 'paths', '--file-paths', NOTE])
    _, screens = watch_markdown(monkeypatch)
    backup.backup(root)
    assert sorted(screens) == sorted([value, 'sample-b'])
    (root / other).write_text(value)
    with pytest.raises(ValueError, match='绝对路径'):
        backup.backup(root)
    config = store.policy(root)
    with pytest.raises(ValueError, match='绝对路径'):
        backup.capture(root, config, grants=config['grants'], external=[other], bindings=config['file_bindings'],
                       file_paths=config['file_paths'], previous={other: value.encode()})


@pytest.mark.parametrize('change', ['revoke', 'directory', 'link', 'binary'])
def test_daily_recheck_rejects_changed_permission_or_source(root, monkeypatch, change):
    grant(root, NOTE)
    saved = backup.backup(root)
    stable = backup._stable
    path = root / NOTE

    def interrupt(*args, **kwargs):
        if change == 'revoke':
            original = backup.policy
            monkeypatch.setattr(backup, 'policy', lambda p: dict(original(p), authorized=False))
        elif change == 'directory':
            path.parent.rename(root / 'old')
            path.parent.mkdir()
            path.write_bytes(b'notes')
        elif change == 'link':
            path.rename(root / 'other')
            path.symlink_to(root / 'other')
        else:
            path.write_bytes(b'\xff')
        stable(*args, **kwargs)

    monkeypatch.setattr(backup, '_stable', interrupt)
    with pytest.raises(ValueError):
        backup.backup(root)
    assert archive.read_archive(Path(saved['path']))[0][NOTE] == b'notes'
