"""登记簿演进的隔离回归。"""

import json
import fcntl
import signal
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from experiments.frontier import global_registry_cli, light_cli, light_report, mvp_light, node_workflow, registry_migration
from experiments.frontier.global_registry import GlobalRegistry, RegistryError
from experiments.frontier.sqlite_store import SQLiteRegistry


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(tmp_path / 'central'))
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')


@pytest.fixture
def registry():
    central = GlobalRegistry()
    central.init()
    return central


def workspace(root, name, version='7'):
    project = root / name
    workflow = project / '.agent-workflow'
    workflow.mkdir(parents=True)
    (workflow / 'WORKFLOW_VERSION').write_text(version + '\n')
    return project


def test_registration_feedback(registry, tmp_path, capsys):
    project = workspace(tmp_path, '项目')
    for name, title in [('原名', '新增'), ('新名', '更新'), ('新名', '无变化')]:
        assert global_registry_cli.main(['register', str(project), '--name', name]) == 0
        text = capsys.readouterr().out
        assert title in text and '{' not in text
    for args, hint in [(['doctor', '--json'], '子命令前'), (['scan', '.', '--max-depth', 'bad'], '整数')]:
        with pytest.raises(SystemExit) as caught:
            global_registry_cli.main(args)
        assert caught.value.code == 2 and hint in capsys.readouterr().err


def test_revisit_history(registry, tmp_path):
    first = workspace(tmp_path, 'first')
    second = tmp_path / 'second'
    registry.register(first)
    for source, target in [(first, second), (second, first), (first, second)]:
        source.rename(target)
        registry.repair(target)
    with sqlite3.connect(str(registry.database_path)) as connection:
        history = connection.execute('SELECT path,first_seen,last_seen FROM path_history ORDER BY path').fetchall()
        events = connection.execute('SELECT path,min(observed_at),max(observed_at) FROM lifecycle_events GROUP BY path ORDER BY path').fetchall()
    assert len(history) == 2 and history == events


@pytest.mark.parametrize('entry', ['connect', 'join', 'sqlite'])
def test_one_parent_across_writers(registry, tmp_path, entry):
    first, second, child = [workspace(tmp_path, name) for name in ('first', 'second', 'child')]
    old, new, target = [registry.register(project)['workflow_id'] for project in (first, second, child)]
    revision = registry.add_relation(old, target, 'contains')['revision']
    assert node_workflow.join(child, old)['registry_revision'] == revision
    assert light_cli.connect(child, parent=first)['registry_revision'] == revision
    anchor = child / '.frontier-node.json'
    before = anchor.read_bytes()
    with pytest.raises(ValueError, match='父节点'):
        if entry == 'connect':
            light_cli.connect(child, parent=second)
        elif entry == 'join':
            node_workflow.join(child, new)
        else:
            SQLiteRegistry(registry.database_path).apply(revision, add_edges=[{'source': new, 'target': target, 'kind': 'contains'}])
    assert registry.relations()['revision'] == revision and anchor.read_bytes() == before


def test_rejected_identity_never_rewrites_anchor(registry, tmp_path):
    original, copy = [workspace(tmp_path, name) for name in ('source', 'copy')]
    registered = registry.register(original)
    anchor = copy / '.frontier-node.json'
    raw = json.dumps({'schema_version': 1, 'node_id': registered['workflow_id'], 'custom': True}).encode()
    anchor.write_bytes(raw)
    with pytest.raises(RegistryError, match='副本'):
        registry.register(copy)
    assert anchor.read_bytes() == raw and registry.list_nodes()['revision'] == registered['revision']
    original_anchor = original / anchor.name
    original_anchor.unlink()
    with pytest.raises(RegistryError):
        registry.register(original)
    assert not original_anchor.exists()


def test_overview_and_atomic_reparent(registry, tmp_path):
    first, second, child, leaf = [registry.register(workspace(tmp_path, name))['workflow_id']
                                  for name in ('first', 'second', 'child', 'leaf')]
    registry.add_relation(first, child, 'contains')
    registry.add_relation(child, leaf, 'contains')
    page = registry.overview(2)
    assert page['total'] == 4 and page['independent_count'] == 1
    following = registry.overview(2, page['next_offset'], page['revision'])
    assert len({item['workflow_id'] for item in page['items'] + following['items']}) == 4
    for expected, replacement in [(second, first), (first, leaf)]:
        with pytest.raises(RegistryError):
            registry.reparent(child, expected, replacement)
        assert registry.overview()['revision'] == page['revision']
    assert registry.reparent(child, first, second)['revision'] == page['revision'] + 1
    with pytest.raises(RegistryError):
        registry.overview(2, 2, page['revision'])
    registry.rename(child, '展示名称')
    assert registry.show(child)['item']['display_name'] == '展示名称'
    registry.unregister(child)
    preview = registry.register_checked(tmp_path / 'child')
    assert preview['status'] == 'partial' and len(preview['edges']) == 2
    assert registry.register_checked(tmp_path / 'child', confirmation=preview['revision'])['status'] == 're-registered'


def test_imported_multiple_parents_can_be_repaired(registry, tmp_path):
    first, second, child = [registry.register(workspace(tmp_path, name))['workflow_id'] for name in ('first', 'second', 'child')]
    registry.add_relation(first, child, 'contains')
    with sqlite3.connect(str(registry.database_path)) as connection:
        connection.execute("INSERT INTO edges VALUES (?,?,'contains')", (second, child))
    assert registry.doctor()['gaps'][0]['code'] == 'multiple_parents'
    assert registry.overview()['gaps'][0]['workflow_id'] == child
    registry.remove_relation(second, child, 'contains')
    assert not registry.doctor()['gaps']


def test_overview_large_offline_and_private_report_targets(registry, tmp_path):
    assert registry.overview()['total'] == 0
    for index in range(101):
        registry.register(workspace(tmp_path, 'example-' + str(index)))
    (tmp_path / 'example-0').rename(tmp_path / 'moved')
    first = registry.overview()
    second = registry.overview(offset=first['next_offset'], revision=first['revision'])
    assert first['gaps'] and first['listed'] == 100 and second['listed'] == 1
    assert len({item['workflow_id'] for item in first['items'] + second['items']}) == 101
    for target in (registry.policy_path, registry.database_path, registry.home / '.migration-pending.json'):
        with pytest.raises(ValueError):
            light_report._outside(target, tmp_path / 'moved')


def old_network(root, count):
    scripts = registry_migration._upgrade()
    source = root / 'old.sqlite3'
    projects = [root / ('project-' + str(index)) for index in range(count)]
    for index, project in enumerate(projects):
        scripts.scaffold_workflow.scaffold_project(project)
        light_cli.connect(project, registry=source, parent=projects[0] if index else None)
    return source, projects


def test_old_network_all_roots_and_reserved_edges(tmp_path, registry):
    source, projects = old_network(tmp_path, 4)
    store = SQLiteRegistry(source)
    tree = store.snapshot()
    store.apply(tree['revision'], remove_edges=tree['edges'][1:], add_edges=[
        dict(source='project-1', target='project-2', kind='related'),
        dict(source='project-2', target='project-1', kind='related')])
    preview = registry_migration.plan(registry, source, projects)
    assert preview['can_apply'] and len(preview['items']) == 4 and len(preview['edges']) == 2
    partial = registry_migration.plan(registry, source, projects[:2])
    assert not partial['can_apply'] and len(partial['gaps']) == 2
    store.apply(store.snapshot()['revision'], add_edges=[dict(source='project-2', target='project-1', kind='contains')])
    conflict = registry_migration.plan(registry, source, projects)
    assert not conflict['can_apply'] and conflict['gaps'][0]['code'] == 'graph_conflict'


def test_invalid_source_and_legacy_inactive_are_not_adopted(tmp_path, registry, capsys):
    invalid = tmp_path / 'invalid.sqlite'
    invalid.write_bytes(b'invalid')
    assert global_registry_cli.main(['--json', 'migrate', 'plan', '--source', str(invalid)]) == 2
    assert not json.loads(capsys.readouterr().out)['data']['can_apply']
    project = workspace(tmp_path, 'inactive')
    node_workflow.initialize_node(project, 'old')
    assert registry.automatic(project)['status'] == 'skipped'
    assert registry.scan([project])['candidates'][0]['status'] == 'detached'
    with pytest.raises(RegistryError):
        registry.reconcile(project)
    assert registry.overview()['total'] == 0


def test_whole_network(registry, tmp_path, monkeypatch):
    for name in ('first', 'second'):
        registry.register(workspace(tmp_path, name))
    source, projects = old_network(tmp_path, 11)
    scripts = registry_migration._upgrade()
    for project in projects[1:3]:
        item = scripts.project_upgrade_transaction.task_context.create_work_item(project, 'W-sample', '示例', '需求', '')
        evidence = item / 'progress/verification.md'
        evidence.parent.mkdir(exist_ok=True)
        evidence.write_text('# 证据\n已核验\n')
        light_cli.record(project, item.name, '2026-12-12', '完成核验', 'completed',
                         evidence.relative_to(project), 2, 2, activity_id='check-' + project.name)
        anchor = project / '.frontier-node.json'
        anchor.write_text(json.dumps(dict(json.loads(anchor.read_text()), display_name='同名', aliases=['原名'])))

    def records():
        result = node_workflow.aggregate(projects[0], tmp_path)
        assert result['status'] == 'full'
        return mvp_light.activity_window(result, '2026-12-07', '2026-12-13')['records']

    original = records()
    assert len(original) == 2 and {record['node_id'] for record in original} == {'project-1', 'project-2'}
    assert len(registry.scan([projects[0]])['candidates']) == 1
    assert not registry_migration.plan(registry, source, projects[:1])['can_apply']
    version = projects[-1] / '.agent-workflow/WORKFLOW_VERSION'
    version.write_text('6\n')
    blocked = registry_migration.plan(registry, source, projects)
    assert not blocked['can_apply']
    assert len(node_workflow.aggregate(projects[0], tmp_path)['coverage']['succeeded']) == 11
    batch = scripts.batch_plan(projects)
    apply = scripts.project_upgrade_transaction.apply

    def fail_last(project, *args):
        if project == projects[-1]:
            raise ValueError('模拟子项目升级中断')
        return apply(project, *args)

    with monkeypatch.context() as context:
        context.setattr(scripts.project_upgrade_transaction, 'apply', fail_last)
        result = scripts.batch_apply(projects, batch['plan_fingerprint'])
    assert [item['path'] for item in result['items'] if item['status'] == 'failed'] == [str(projects[-1])]
    assert records() == original and not registry_migration.plan(registry, source, projects)['can_apply']
    retry = scripts.batch_plan(projects)
    assert [item['path'] for item in retry['items'] if item['status'] == 'planned'] == [str(projects[-1])]
    assert all(item['ready'] for item in scripts.batch_apply(projects, retry['plan_fingerprint'])['items'])
    preview = registry_migration.plan(registry, source, projects)
    assert preview['can_apply'], preview['gaps']
    assert (preview['projected_projects'], preview['projected_edges']) == (13, 10)
    assert preview == registry_migration.plan(registry, source, projects)
    with pytest.raises(ValueError, match='计划'):
        registry_migration.execute(registry, 'apply', source=source, projects=projects, fingerprint=blocked['plan_fingerprint'], writers_stopped=True)
    result = registry_migration.execute(registry, 'apply', source=source, projects=projects,
                                       fingerprint=preview['plan_fingerprint'], writers_stopped=True)
    assert result['state'] == 'completed'
    assert records() == original
    assert all(node_workflow.identity(project)['aliases'] == ['原名'] for project in projects[1:3])
    assert registry.overview()['total'] == 13 and len(registry.relations()['edges']) == 10
    assert len(node_workflow.aggregate(projects[0], tmp_path)['coverage']['succeeded']) == 11
    registry.remove_relation(projects[0].name, projects[1].name, 'contains')
    assert registry.overview()['total'] == 13
    assert len(node_workflow.aggregate(projects[0], tmp_path)['coverage']['succeeded']) == 10
    with pytest.raises(ValueError, match='封存'):
        SQLiteRegistry(source).snapshot()


@pytest.mark.parametrize('action', ['resume', 'rollback'])
def test_interrupted_switch(registry, tmp_path, monkeypatch, action):
    source, projects = old_network(tmp_path, 2)
    before = [(project / '.frontier-node.json').read_bytes() for project in projects]
    preview = registry_migration.plan(registry, source, projects)
    original = registry_migration._write_anchor
    def stop(*args):
        original(*args)
        raise KeyboardInterrupt()
    with monkeypatch.context() as context:
        context.setattr(registry_migration, '_write_anchor', stop)
        with pytest.raises(KeyboardInterrupt):
            registry_migration.execute(registry, 'apply', source=source, projects=projects,
                                       fingerprint=preview['plan_fingerprint'], writers_stopped=True)
    with pytest.raises(ValueError, match='迁移'):
        registry.overview()
    result = registry_migration.execute(registry, action, writers_stopped=True)
    assert registry_migration.execute(registry, action, transaction=result['transaction'], writers_stopped=True) == result
    if action == 'rollback':
        assert registry.overview()['total'] == 0
        assert before == [(project / '.frontier-node.json').read_bytes() for project in projects]
    else:
        assert registry.overview()['total'] == 2
    assert node_workflow.aggregate(projects[0], tmp_path)['status'] == 'full'


def test_central_parent_competition_and_legacy_version(registry, tmp_path):
    projects = [workspace(tmp_path, name) for name in ('first', 'second', 'child')]
    first, second, child = [registry.register(project)['workflow_id'] for project in projects]
    version = projects[-1] / '.agent-workflow/WORKFLOW_VERSION'
    version.write_text('6\n')
    with pytest.raises(RegistryError, match='版本'):
        registry.add_relation(first, child, 'contains')
    version.write_text('7\n')

    def add(parent):
        try:
            registry.add_relation(parent, child, 'contains')
            return True
        except RegistryError as error:
            assert '父节点' in str(error)
            return False

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sum(executor.map(add, [first, second])) == 1
    assert len(registry.relations()['edges']) == 1
    with pytest.raises(ValueError):
        node_workflow.enable(projects[-1], tmp_path / 'other.sqlite3', 'sqlite')


@pytest.mark.parametrize('change', ['source', 'target', 'anchor', 'backup', 'lock'])
def test_switch_refuses_stale_plan_or_unsafe_prepare(tmp_path, registry, monkeypatch, change):
    source, projects = old_network(tmp_path, 2)
    plan = registry_migration.plan(registry, source, projects)
    if change == 'source':
        SQLiteRegistry(source).apply(plan['source_revision'])
    elif change == 'target':
        registry.register(workspace(tmp_path, 'external'))
    elif change == 'anchor':
        anchor = projects[1] / '.frontier-node.json'
        anchor.write_bytes(anchor.read_bytes() + b'\n')
    elif change == 'backup':
        def fail_backup(*args):
            raise OSError('模拟备份磁盘空间不足')
        monkeypatch.setattr(registry_migration, '_backup', fail_backup)
    before = [node_workflow.identity(project) for project in projects]
    with registry.lock_path.open('rb') as lock:
        if change == 'lock':
            fcntl.flock(lock.fileno(), fcntl.LOCK_SH)
        with pytest.raises((ValueError, OSError)):
            registry_migration.execute(registry, 'apply', source=source, projects=projects,
                                       fingerprint=plan['plan_fingerprint'], writers_stopped=True)
    assert not (registry.home / '.migration-pending.json').exists()
    assert before == [node_workflow.identity(project) for project in projects]
    assert node_workflow.aggregate(projects[0], tmp_path)['status'] == 'full'


@pytest.mark.parametrize('phase', ['before_commit', 'first_before', 'first_after', 'last_before', 'last_after', 'sealed', 'completed', 'opened'])
def test_killed_switch_resume(tmp_path, registry, phase):
    source, projects = old_network(tmp_path, 2)
    preview = registry_migration.plan(registry, source, projects)
    script = '''
import os, signal, sys
from pathlib import Path
from experiments.frontier import registry_migration as migration
phase, fingerprint, source, *projects = sys.argv[1:]
def stop(position):
    if position == phase:
        os.kill(os.getpid(), signal.SIGKILL)
write = migration._write_anchor
def swap(path, *args):
    position = 'first' if str(path.parent) == projects[0] else 'last'
    stop(position + '_before')
    write(path, *args)
    stop(position + '_after')
migration._write_anchor = swap
save = migration.central._atomic_json
def checkpoint(path, data, **kwargs):
    save(path, data, **kwargs)
    if data.get('state') == 'prepared' and 'committed_hash' in data:
        stop('before_commit')
    if data.get('sealed'):
        stop('sealed')
    if data.get('state') == 'completed':
        stop('completed')
migration.central._atomic_json = checkpoint
migration.execute(migration.central.GlobalRegistry(), 'apply', source=source, projects=projects,
                  fingerprint=fingerprint, writers_stopped=True)
stop('opened')
'''
    result = subprocess.run([sys.executable, '-B', '-c', script, phase, preview['plan_fingerprint'], str(source),
                             *map(str, projects)], cwd=Path(__file__).resolve().parents[2])
    assert result.returncode == -signal.SIGKILL
    transaction = next((registry.home / 'migrations').iterdir()).name
    recovered = registry_migration.execute(registry, 'resume', transaction=transaction, writers_stopped=True)
    assert recovered['state'] == 'completed' and recovered['revision'] == preview['revision'] + 1
    assert registry.overview()['total'] == 2 and len(registry.relations()['edges']) == 1
    assert node_workflow.aggregate(projects[0], tmp_path)['status'] == 'full'
    with pytest.raises(ValueError, match='开放'):
        registry_migration.execute(registry, 'rollback', transaction=transaction, writers_stopped=True)


@pytest.mark.parametrize('change', ['anchor', 'config', 'database', 'backup'])
def test_recovery_never_overwrites_other_changes(registry, tmp_path, monkeypatch, change):
    source, projects = old_network(tmp_path, 2)
    preview = registry_migration.plan(registry, source, projects)
    def stop(*args):
        raise KeyboardInterrupt()
    with monkeypatch.context() as context:
        context.setattr(registry_migration, '_write_anchor', stop)
        with pytest.raises(KeyboardInterrupt):
            registry_migration.execute(registry, 'apply', source=source, projects=projects,
                                       fingerprint=preview['plan_fingerprint'], writers_stopped=True)
    if change == 'database':
        with sqlite3.connect(str(registry.database_path)) as connection:
            connection.execute("UPDATE nodes SET display_name='人工修改'")
    else:
        target = {'anchor': projects[1] / '.frontier-node.json', 'config': projects[1] / '.agent-workflow/.capabilities.json',
                  'backup': next((registry.home / 'migrations').glob('*/central.sqlite3'))}[change]
        target.write_text('已变更')
    for action in ('rollback', 'resume'):
        with pytest.raises((ValueError, sqlite3.Error)):
            registry_migration.execute(registry, action, writers_stopped=True)
    assert (registry.home / '.migration-pending.json').is_file()
    if change == 'database':
        with sqlite3.connect(str(registry.database_path)) as connection:
            assert connection.execute('SELECT DISTINCT display_name FROM nodes').fetchall() == [('人工修改',)]
    else:
        assert target.read_text() == '已变更'
