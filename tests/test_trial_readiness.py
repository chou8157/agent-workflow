"""试用切换时，创建工作项须遵守与保存相同的目录和事务边界。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import scaffold_workflow
import task_context as tasks
import workspace_store


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    project = tmp_path / '个人 资料'
    scaffold_workflow.scaffold_project(project)
    return project


def snapshot(folder):
    return {path.relative_to(folder): (path.lstat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
            for path in folder.rglob('*')}


def create(project, parent='', kind='调研'):
    return tasks.create_work_item(project, 'W-analysis', '按门店核对', kind, parent)


def test_create_during_interrupted_upgrade_waits_for_recovery(root):
    transaction = root / '.agent-workflow/.upgrade-transactions/old'
    transaction.mkdir(parents=True)
    journal = transaction / 'journal.json'
    journal.write_text(json.dumps({'schema_version': 1, 'state': 'applying'}))
    prior = snapshot(root)
    with pytest.raises(ValueError, match='升级'):
        create(root)
    assert snapshot(root) == prior
    journal.write_text(json.dumps({'schema_version': 1, 'state': 'recovered'}))
    assert tasks.read_state(create(root))['status'] == 'planned'


@pytest.mark.parametrize('component', ['.agent-workflow', '.agent-workflow/30-records',
                                       '.agent-workflow/30-records/work-items'])
def test_create_never_follows_linked_records(root, component):
    records = root / component
    external = root.parent / '原有其他资料'
    records.rename(external)
    records.symlink_to(external, target_is_directory=True)
    before = snapshot(root.parent)
    with pytest.raises(ValueError, match='普通目录'):
        create(root)
    assert snapshot(root.parent) == before


def test_top_level_create_and_snapshot_exclude_each_other(root, monkeypatch):
    copy = tasks.copy_template_tree
    seen = []

    def observe(*args):
        with pytest.raises(ValueError, match='占用|稍后|重试|忙|锁'):
            with workspace_store.directory_lock(root / '.agent-workflow'):
                pytest.fail('创建尚未写完，快照不应取得独占锁')
        seen.append(True)
        copy(*args)

    monkeypatch.setattr(tasks, 'copy_template_tree', observe)
    create(root)
    assert seen == [True]
    with workspace_store.directory_lock(root / '.agent-workflow'):
        assert tasks.get_work_item(root, 'W-analysis')['status'] == 'planned'


@pytest.mark.parametrize('parent', ['', 'W-parent'])
def test_empty_item_type_cannot_leave_unreadable_state(root, parent):
    if parent:
        tasks.create_work_item(root, parent, '核对', '任务', '')
    before = snapshot(root)
    with pytest.raises(ValueError, match='类型'):
        create(root, parent, '   ')
    assert snapshot(root) == before


def test_standalone_migration_also_respects_pending_upgrade(root):
    item = create(root)
    tasks.state_path(item).unlink()
    body = item / 'work-item.md'
    body.write_text(body.read_text() + '\n- 状态：planned\n')
    transaction = root / '.agent-workflow/.upgrade-transactions/old'
    transaction.mkdir(parents=True)
    (transaction / 'journal.json').write_text(json.dumps({'schema_version': 1, 'state': 'running'}))
    before = snapshot(root)
    with pytest.raises(ValueError, match='升级'):
        tasks.migrate_legacy_items(root)
    assert snapshot(root) == before


def test_interrupted_create_never_leaves_unusable_work_item(root, monkeypatch):
    def fail(*args):
        raise OSError('写入中断')

    with monkeypatch.context() as patch:
        patch.setattr(tasks, 'write_json_atomic', fail)
        with pytest.raises(ValueError, match='写入中断'):
            create(root)
    assert tasks.list_work_items(root) == []
    assert tasks.read_state(create(root))['status'] == 'planned'
