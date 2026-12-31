"""只列举已授权目录的直接子文件，按当前清单转为逐文件保护。"""
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import scaffold_workflow
import workspace
import workspace_archive as archive
import workspace_assets as assets
import workspace_backup as backup
import workspace_inventory as inventory
import workspace_restore as restore
import workspace_store as store
from test_workspace_coverage import workbook


DIR = '成果/本周'
NOTE = DIR + '/a 笔记.md'
SHEET = DIR + '/b 成本.XLSX'
SCOPE = ['--directory', DIR, '--type', 'xlsx', '--type', 'md']


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    root = tmp_path / '我的项目'
    scaffold_workflow.scaffold_project(root)
    (root / DIR).mkdir(parents=True)
    (root / NOTE).write_text('修改记录')
    (root / SHEET).write_bytes(workbook())
    return root


def listing(root, *scope):
    return workspace.execute(['candidates', str(root), *(scope or SCOPE)])


def batch(root, token, *picks):
    return ['policy', str(root), '--mode', 'on', '--retention', 'rotate', *SCOPE,
            '--selection', token, *[part for number in picks for part in ('--pick', str(number))]]


def apply(cmd):
    preview = workspace.execute(cmd)
    assert preview['status'] == 'preview'
    return workspace.execute(cmd + ['--authorize', '--apply', preview['plan']])


def fail(*args, **kwargs):
    pytest.fail('不应访问此范围')


def test_listing_metadata_only_without_full_inventory(root, monkeypatch):
    folder = root / DIR
    (root / '成果/邻居.md').write_bytes(b'neighbor')
    (folder / '子目录').mkdir()
    (folder / '子目录/内部.md').write_text('other')
    (folder / 'secret.md').write_text('credentials')
    (folder / '.hidden.md').write_bytes(b'private')
    (folder / '报告.pdf').write_bytes(b'%PDF-')
    (folder / '链接.md').symlink_to(root / NOTE)
    (folder / '目录.md').mkdir()
    os.link(root / '成果/邻居.md', folder / '硬链接.md')
    os.mkfifo(folder / '管道.md')
    with (folder / '过大.md').open('wb') as large:
        large.truncate(archive.MAX_FILE_BYTES + 1)
    scan = os.scandir
    visits = []
    def only_here(where):
        info = os.fstat(where) if isinstance(where, int) else os.stat(where)
        assert os.path.samestat(info, folder.stat())
        visits.append(True)
        return scan(where)
    with monkeypatch.context() as guard:
        guard.setattr(inventory, 'inventory', fail)
        guard.setattr(inventory, '_file', fail)
        guard.setattr(assets, '_read', fail)
        guard.setattr(backup, 'capture', fail)
        guard.setattr(os, 'scandir', only_here)
        result = listing(root)
    assert visits == [True] and not store.storage().exists()
    assert result['files'] == [dict(index=i, path=p, bytes=(root / p).stat().st_size)
                               for i, p in enumerate((NOTE, SHEET), 1)]
    assert result['excluded'] == 9 and result['status'] == 'candidates'
    assert result['bytes'] == sum((root / p).stat().st_size for p in (NOTE, SHEET))
    assert all(s not in json.dumps(result, ensure_ascii=False) for s in
               ('邻居', '内部', '子目录', '报告', 'secret', 'hidden', '链接', '管道', '过大', '目录.md'))
    assert [x['path'] for x in listing(root, '--directory', DIR, '--type', 'md')['files']] == [NOTE]


@pytest.mark.parametrize('git', [True, False])
def test_batch_becomes_fixed_paths_and_restores_offline(root, tmp_path, monkeypatch, git):
    if git:
        (root.parent / '.git').mkdir()
    menu = listing(root)
    cmd = batch(root, menu['selection'], 'all')
    preview = workspace.execute(cmd)
    assert preview['files'] == [NOTE, SHEET] and not store.storage().exists()
    settings = apply(cmd)
    assert set(settings['file_bindings']) == {NOTE, SHEET}
    local = store.settings_path(root).read_text()
    assert menu['selection'] not in local and 'files-v1' in local
    assert not backup.history(root)
    first = backup.backup(root)
    later = root / DIR / '新文件.md'
    later.write_text('token=example')
    with monkeypatch.context() as guard:
        guard.setattr(inventory, 'direct_candidates', fail)
        assert backup.backup(root)['status'] == 'unchanged'
        (root / SHEET).write_bytes(workbook(n=8))
        second = backup.backup(root)
    assert first['path'] != second['path']
    pack = Path(second['path'])
    assert restore.inspect(pack)['external'] == [NOTE, SHEET]
    assert not backup.export(root, tmp_path / '独立包')['external']
    workspace.execute(['policy', str(root), '--remove-file', NOTE])
    assert restore.inspect(Path(backup.backup(root)['path']))['external'] == [SHEET]
    root.rename(tmp_path / '原端离线')
    assert workspace.execute(['history', str(root), '--file', NOTE])['coverage']['latest_file'] == str(pack)
    monkeypatch.setenv('HOME', str(tmp_path / '新账户'))
    target = tmp_path / '恢复'
    plan = restore.restore(pack, target)
    restore.restore(pack, target, apply=plan['plan'], stopped=True, trust=True)
    assert (target / NOTE).read_text() == '修改记录' and (target / SHEET).read_bytes() == workbook(n=8)
    assert not (target / DIR / later.name).exists() and not store.policy(target)['authorized']


def test_partial_choice_and_existing_paths_are_explicit(root, monkeypatch):
    outside = '原有.md'
    (root / outside).write_text('existing')
    apply(['policy', str(root), '--file', outside, '--retention', 'keep'])
    (root / SHEET).write_bytes(b'not a workbook')
    menu = listing(root)
    original = assets._read
    def protect(base, name, expected=None):
        assert name != SHEET
        return original(base, name, expected)
    with monkeypatch.context() as guard:
        guard.setattr(assets, '_read', protect)
        cmd = batch(root, menu['selection'], 1)
        assert workspace.execute(cmd)['removed'] == [outside]
        settings = apply(cmd + ['--file', outside])
        assert set(settings['file_bindings']) == {NOTE, outside}
        before = backup.backup(root)
    with pytest.raises(ValueError):
        workspace.execute(batch(root, listing(root)['selection'], 'all'))
    assert workspace.execute(['policy', str(root)]) == settings and backup.backup(root)['status'] == 'unchanged'
    assert restore.inspect(Path(before['path']))['external'] == sorted([NOTE, outside])


@pytest.mark.parametrize('name', ['.', '..', '', '/tmp', '成果/../本周', '成果/*', '.agent-workflow',
                                  '成果/隐藏/.cache', 'secret', '软链接', '另一个空间', '父级/子级'])
def test_directory_restrictions_before_enumeration(root, name, monkeypatch):
    (root / '软链接').symlink_to(root / DIR)
    (root / '另一个空间/.agent-workflow').mkdir(parents=True)
    (root / '父级/子级').mkdir(parents=True)
    (root / '父级/.git').mkdir()
    monkeypatch.setattr(inventory, 'direct_candidates', fail)
    with pytest.raises((ValueError, OSError)):
        listing(root, '--directory', name, '--type', 'md')


@pytest.mark.parametrize('change', ['added', 'renamed', 'deleted', 'edited', 'directory', 'revoke', 'types', 'root'])
@pytest.mark.parametrize('stage', ['preview', 'apply'])
def test_stale_selection_stops_before_body_read(root, tmp_path, change, stage, monkeypatch):
    cmd = batch(root, listing(root)['selection'], 'all')
    if stage == 'apply':
        cmd += ['--authorize', '--apply', workspace.execute(cmd)['plan']]
    folder = root / DIR
    if change == 'added':
        (folder / '另一份.md').write_text('new')
    elif change == 'edited':
        (root / NOTE).write_text('version 2')
    elif change == 'deleted':
        (root / SHEET).unlink()
    elif change == 'renamed':
        (root / NOTE).rename(folder / 'new.md')
    elif change == 'directory':
        folder.rename(root / '旧目录')
        folder.mkdir()
        (root / NOTE).write_text('替换件')
    elif change == 'types':
        del cmd[cmd.index('--type'):cmd.index('--type') + 2]
    elif change == 'root':
        other = tmp_path / '另一项目'
        scaffold_workflow.scaffold_project(other)
        (other / DIR).mkdir(parents=True)
        cmd[1] = str(other)
    else:
        store.configure(root, revoke=True)
    if change in ('directory', 'revoke', 'types', 'root'):
        monkeypatch.setattr(inventory, 'direct_candidates', fail)
    monkeypatch.setattr(backup, 'capture', fail)
    with pytest.raises(ValueError, match='重新列出候选'):
        workspace.execute(cmd)
    assert not store.policy(root)['authorized'] and not backup.history(root)


@pytest.mark.parametrize('picks', [(), ('all', '1'), ('0',), ('3',), ('1', '1'), ('-1',), ('01',)])
def test_pick_must_be_explicit_valid_and_unique(root, picks, monkeypatch):
    monkeypatch.setattr(backup, 'capture', fail)
    with pytest.raises(ValueError):
        workspace.execute(batch(root, listing(root)['selection'], *picks))
    assert not store.storage().exists()


def test_collision_empty_and_overflow_are_not_selectable(root, monkeypatch, capsys):
    folder = root / DIR
    # 全角与半角在文件系统中可分开，但归档归一化后冲突。
    (folder / 'Ａ 笔记.md').write_text('another')
    empty = listing(root, '--directory', DIR, '--type', 'md')
    assert empty['files'] == [] and empty['selection'] is None and empty['excluded'] == 3
    monkeypatch.setattr(archive, 'MAX_FILES', 2)
    assert workspace.main(['candidates', str(root), *SCOPE]) == 1
    captured = capsys.readouterr()
    assert not captured.out and '超过 2 项' in captured.err and '笔记' not in captured.err
    assert not store.storage().exists()


def test_replacement_between_listing_and_capture_never_reads_new_file(root, monkeypatch):
    menu = listing(root)
    capture = backup.capture
    def switch(*args, **kwargs):
        (root / DIR).rename(root / '原件')
        (root / DIR).mkdir()
        (root / NOTE).write_text('不可访问')
        return capture(*args, **kwargs)
    read = assets._read
    def guarded(base, name):
        assert name != NOTE
        return read(base, name)
    monkeypatch.setattr(backup, 'capture', switch)
    monkeypatch.setattr(assets, '_read', guarded)
    with pytest.raises(ValueError):
        workspace.execute(batch(root, menu['selection'], 1))
    assert not store.storage().exists()


def test_cli_selection_cannot_be_repurposed(root, capsys):
    assert workspace.main(['candidates', str(root), *SCOPE]) == 0
    selection = json.loads(capsys.readouterr().out)['selection']
    cmd = batch(root, selection, 2, 1)
    assert workspace.main(cmd) == 0
    plan = json.loads(capsys.readouterr().out)['plan']
    for invalid in [cmd + ['--directory', DIR], cmd + ['--revoke'], cmd + ['--file', NOTE],
                    cmd + ['--type', 'md'], cmd + ['--remove-file', NOTE],
                    cmd[:-2] + ['--apply', plan, '--authorize'],
                    ['policy', str(root), '--mode', 'on', '--selection', '']]:
        assert workspace.main(invalid) == 1
        assert not capsys.readouterr().out
    assert not store.policy(root)['authorized']
    assert workspace.main(cmd + ['--authorize', '--apply', plan]) == 0
    assert 'files-v1' not in capsys.readouterr().out
    assert set(store.policy(root)['file_bindings']) == {NOTE, SHEET}


def test_same_path_swap_during_preflight_does_not_read_replacement(root, monkeypatch):
    menu = listing(root)
    capture = backup.capture
    def switch(*args, **kwargs):
        replacement = root / '替换件'
        replacement.write_text('未确认版本')
        replacement.replace(root / NOTE)
        return capture(*args, **kwargs)
    opened = inventory._file
    def guard(parent, name, info):
        assert name != Path(NOTE).name, '清单复核后原件已被替换'
        return opened(parent, name, info)
    monkeypatch.setattr(backup, 'capture', switch)
    monkeypatch.setattr(inventory, '_file', guard)
    with pytest.raises(ValueError):
        workspace.execute(batch(root, menu['selection'], 1))
    assert not store.storage().exists()
