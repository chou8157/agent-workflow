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
    for parent in [first, second]:
        tree = registry.subtree(parent)
        assert tree['edges'] == [dict(source=parent, target=child, kind='contains')]
        assert tree['gaps'][0]['code'] == 'multiple_parents'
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
    assert registry.doctor()['automatic']['covered']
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


@pytest.mark.parametrize('phase', ['before_commit', 'first_before', 'first_after', 'last_before', 'last_after', 'sealed', 'completed', 'before_protection', 'opened'])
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
from experiments.frontier.registry_backup import RecoveryPoints
if phase == 'before_protection':
    RecoveryPoints.committed = lambda *a, **kw: stop('before_protection')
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
    def confirmed():
        return [b['path'] for b in registry.doctor()['backups'] if b['usable'] and
                b['revision'] == recovered['revision'] and Path(b['path']).name.startswith('protected-')]
    saved = confirmed()
    assert len(saved) == 1
    assert registry_migration.execute(registry, 'resume', transaction=transaction, writers_stopped=True) == recovered
    assert confirmed() == saved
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


def historical_item(project):
    api = registry_migration._upgrade().project_upgrade_transaction.task_context
    item = api.create_work_item(project, 'W-history', '旧记录', '需求', '')
    folder = item / 'evidence'
    folder.mkdir(exist_ok=True)
    (folder / 'raw.json').write_bytes(b'{}')
    return folder


@pytest.mark.parametrize('action', ['resume', 'rollback'])
@pytest.mark.parametrize('phase', ['prepared', 'partial'])
def test_recovery_across_expiry(registry, tmp_path, monkeypatch, capsys, action, phase):
    from datetime import date
    from hashlib import sha256
    policy = registry_migration._upgrade().upgrade_workflow.artifact_policy
    today = date(2026, 12, 17)

    class Clock(date):
        @classmethod
        def today(cls):
            return today

    monkeypatch.setattr(policy, 'date', Clock)
    source, projects = old_network(tmp_path, 2)
    folder = historical_item(projects[0])
    (folder / 'README.md').write_text('|路径|用户授权|用途|保留至|敏感性|SHA-256|\n'
                                      '|raw.json|模拟授权|测试|2026-12-17|普通|' + sha256(b'{}').hexdigest() + '|\n')
    original_files = {path: path.read_bytes() for path in folder.iterdir()}
    before = [(p / '.frontier-node.json').read_bytes() for p in projects]
    plan = registry_migration.plan(registry, source, projects)
    assert plan['can_apply']
    today = date(2026, 12, 18)
    assert not registry_migration.plan(registry, source, projects)['can_apply']
    today = date(2026, 12, 17)
    write = registry_migration._write_anchor

    def stop(*args):
        if phase == 'partial':
            write(*args)
        raise KeyboardInterrupt()

    with monkeypatch.context() as ctx:
        ctx.setattr(registry_migration, '_import' if phase == 'prepared' else '_write_anchor', stop)
        with pytest.raises(KeyboardInterrupt):
            registry_migration.execute(registry, 'apply', source=source, projects=projects,
                                       fingerprint=plan['plan_fingerprint'], writers_stopped=True)
    today = date(2026, 12, 18)
    with monkeypatch.context() as ctx:
        ctx.setattr(registry_migration, '_write_anchor', stop)
        with pytest.raises(KeyboardInterrupt):
            registry_migration.execute(registry, action, writers_stopped=True)
    pending = registry_migration.execute(registry, 'status')
    assert global_registry_cli.main(['migrate', 'status']) == 1
    progress = capsys.readouterr().out
    assert pending['state'] in progress and '无需' not in progress
    assert ('续办或回退' in progress) == (action == 'resume')
    # 回退中断后也用 resume 续办，展示应取实际终态，不能按命令名推断。
    assert global_registry_cli.main(['migrate', 'resume', '--writers-stopped']) == 1
    output = capsys.readouterr().out
    status_args = ['migrate', 'status', '--transaction', pending['transaction']]
    assert global_registry_cli.main(['--json', *status_args]) == 1
    envelope = json.loads(capsys.readouterr().out)
    result = envelope['data']
    assert envelope['status'] == 'partial' and envelope['warnings'] == result['warnings']
    assert result['state'] == ('completed' if action == 'resume' else 'rolled_back')
    assert 'evidence_retention_expired' in {warning['code'] for warning in result['warnings']}
    saved = registry_migration.execute(registry, 'status', transaction=pending['transaction'])
    expired = next(w for w in saved['warnings'] if w['code'] == 'evidence_retention_expired')
    assert '重新预检' in expired['recovery']
    expired['recovery'] = '请单独核对历史资料和留存授权，无需因警告重试迁移。'
    assert result == saved
    assert global_registry_cli.main(status_args) == 1
    for text in (output, capsys.readouterr().out):
        title = '迁移已完成' if action == 'resume' else '迁移已回退'
        assert text.startswith(title) and '2/2' in text.splitlines()[0] and '部分完成' not in text
        assert '无需因警告重试' in text and '留存授权' in text and 'evidence_retention_expired' in text
        assert '核对资料和授权后重新预检' not in text and 'raw.json' in text
        assert ('回退进度' in text.splitlines()[0]) == (action == 'rollback')
        assert result['transaction'] in text and result['state'] in text
    assert not (registry.home / '.migration-pending.json').exists()
    assert registry.overview()['total'] == (2 if action == 'resume' else 0)
    if action == 'rollback':
        assert before == [(p / '.frontier-node.json').read_bytes() for p in projects]
    assert len(node_workflow.aggregate(projects[0], tmp_path)['coverage']['succeeded']) == 2
    assert original_files == {path: path.read_bytes() for path in folder.iterdir()}


@pytest.mark.parametrize('method', ['register', 'register_checked', 'reconcile', 'repair'])
def test_pending_upgrade_blocks_identity_changes(registry, tmp_path, method):
    project = workspace(tmp_path, 'original')
    if method in ('reconcile', 'repair'):
        result = registry.register(project)
        if method == 'repair':
            project = project.rename(tmp_path / 'moved')
        else:
            registry.rename(result['workflow_id'], '保留名称')
    pending = project / '.agent-workflow/.upgrade-transactions/one'
    pending.mkdir(parents=True)
    journal = pending / 'journal.json'
    anchor = project / '.frontier-node.json'
    before = anchor.read_bytes() if anchor.exists() else None
    revision = registry.overview()['revision']
    for data in ('{"schema_version":1,"state":"running"}', '{'):
        journal.write_text(data)
        assert registry.automatic(project)['status'] == 'skipped'
        with pytest.raises(RegistryError):
            getattr(registry, method)(project)
        assert (anchor.read_bytes() if anchor.exists() else None) == before
        assert registry.overview()['revision'] == revision


def test_preflight_includes_artifact_gaps_once(registry, tmp_path, monkeypatch):
    source, projects = old_network(tmp_path, 2)
    historical_item(projects[0])
    (projects[0] / '.agent-workflow/WORKFLOW_VERSION').write_text('6\n')
    scripts = registry_migration._upgrade()
    build, calls = scripts.build_plan, []

    def count(*args, **kwargs):
        calls.append(args[0])
        return build(*args, **kwargs)

    monkeypatch.setattr(scripts, 'build_plan', count)
    plan = registry_migration.plan(registry, source, projects)
    assert not plan['can_apply']
    assert {'project_blocked', 'evidence_manifest_missing'} <= {gap['code'] for gap in plan['gaps']}
    issue = next(gap for gap in plan['gaps'] if gap['code'] == 'evidence_manifest_missing')
    assert issue['work_item_id'] == 'W-history' and issue['path'].endswith('/evidence/README.md')
    assert not Path(issue['path']).is_absolute()
    assert sorted(calls) == sorted(projects)
    (projects[0] / '.agent-workflow/WORKFLOW_VERSION').write_text('invalid')
    broken = registry_migration.plan(registry, source, projects)
    assert not broken['can_apply'] and broken['report_integrity'] == 'not_checked'
    assert any('版本文件无效' in gap['message'] for gap in broken['gaps'])
    assert any(gap['code'] == 'evidence_manifest_missing' for gap in broken['gaps'])


def test_unrelated_files_never_read_by_plan_or_report(tmp_path, monkeypatch):
    scripts = registry_migration._upgrade()
    project = tmp_path / 'parent'
    scripts.scaffold_workflow.scaffold_project(project)
    folder = historical_item(project)
    child = workspace(project, 'nested')
    extra = child / 'private.txt'
    extra.write_text('无关资料')
    forbidden = {extra, folder / 'raw.json'}
    opened = []
    original = Path.open

    def watch(path, *args, **kwargs):
        if path in forbidden:
            opened.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', watch)
    assert scripts.build_plan(project)['project']['artifact_issues']
    result, _ = light_report.generate(project, tmp_path, scope='self')
    assert not opened
    assert not any(Path(row['path']) in forbidden for row in result['_sources'])


def test_report_rejects_mid_read_relation_change(registry, tmp_path, monkeypatch):
    source, projects = old_network(tmp_path, 2)
    preview = registry_migration.plan(registry, source, projects)
    registry_migration.execute(registry, 'apply', source=source, projects=projects,
                               fingerprint=preview['plan_fingerprint'], writers_stopped=True)
    edge = registry.relations()['edges'][0]
    read = node_workflow.read_node

    def disconnect(*args, **kwargs):
        result = read(*args, **kwargs)
        monkeypatch.setattr(node_workflow, 'read_node', read)
        registry.remove_relation(edge['source'], edge['target'], 'contains')
        return result

    monkeypatch.setattr(node_workflow, 'read_node', disconnect)
    with pytest.raises(node_workflow.StaleRun):
        light_report.generate(projects[0], tmp_path)


@pytest.fixture
def subtree_query(registry, tmp_path):
    root, child, leaf = [registry.register(workspace(tmp_path, name))['workflow_id']
                         for name in ('root', 'child', 'leaf')]
    registry.add_relation(root, child, 'contains')
    registry.add_relation(child, leaf, 'contains')
    return ['query', 'subtree', root]


def test_subtree_cli_distinguishes_page_scope_and_gaps(subtree_query, tmp_path, capsys):
    query = subtree_query + ['--page-size', '2']
    assert global_registry_cli.main(['--json', *query]) == 0
    first = json.loads(capsys.readouterr().out)
    cursor = first['data']['next_cursor']
    assert first['status'] == 'ok' and not first['truncated'] and cursor
    assert global_registry_cli.main(query) == 0
    text = capsys.readouterr().out
    assert '本页返回 2 项' in text.splitlines()[0] and '本次选中 3 项' in text.splitlines()[0]
    assert '仍有下一页' in text.splitlines()[0] and '--cursor ' + cursor in text

    (tmp_path / 'child').rename(tmp_path / 'offline')
    assert global_registry_cli.main(query) == 1
    text = capsys.readouterr().out
    assert '本页有缺口' in text.splitlines()[0] and 'project_unavailable' in text and '--cursor ' + cursor in text
    assert text.count('project_unavailable') == 1 and text.index('project_unavailable') < text.index(subtree_query[-1])
    assert global_registry_cli.main(query + ['--cursor', cursor]) == 0
    text = capsys.readouterr().out
    assert '本页返回 1 项' in text and '已到末页' in text and '各页缺口' in text
    assert '--cursor' not in text and '完整覆盖' not in text
    assert global_registry_cli.main(query + ['--cursor', 'bad']) == 2
    assert '操作未完成' in capsys.readouterr().out


@pytest.mark.parametrize('limit', [['--max-nodes', '2'], ['--max-depth', '1']])
def test_subtree_cli_truncation_is_independent_of_cursor(subtree_query, capsys, limit):
    query = subtree_query + limit
    assert global_registry_cli.main(query) == 1
    text = capsys.readouterr().out
    assert '截断' in text.splitlines()[0] and '子树共 3 项' in text and '--cursor' not in text
    query.extend(['--page-size', '1'])
    assert global_registry_cli.main(['--json', *query]) == 1
    first = json.loads(capsys.readouterr().out)
    cursor = first['data']['next_cursor']
    assert first['status'] == 'partial' and first['truncated'] and cursor
    for page, hint in [(query, '仍有下一页'), (query + ['--cursor', cursor], '已到末页')]:
        assert global_registry_cli.main(page) == 1
        text = capsys.readouterr().out
        assert hint in text.splitlines()[0] and '截断' in text.splitlines()[0]
        assert '本次选中 2 项' in text and '子树共 3 项' in text and 'subtree_truncated' in text
        assert ('--cursor' in text) == (page == query)


def test_subtree_budget_matches_report_and_paging(registry, tmp_path):
    for name in 'rabzcst':
        project = workspace(tmp_path, name)
        (project / node_workflow.ITEMS).mkdir(parents=True)
        (project / '.frontier-node.json').write_text(json.dumps(dict(schema_version=1, node_id=name)))
        registry.register(project)
    for parent, child in ('ra', 'rb', 'az', 'bc', 'zs', 'st'):
        registry.add_relation(parent, child, 'contains')
    report = node_workflow.aggregate(tmp_path / 'r', tmp_path, max_depth=3, max_nodes=4)
    tree = registry.subtree('r', max_nodes=4)
    assert sorted(x['workflow_id'] for x in tree['items']) == report['coverage']['visited'] == ['a', 'b', 'c', 'r']
    first = registry.subtree('r', max_depth=4, page_size=3)
    second = registry.subtree('r', max_depth=4, page_size=3, cursor=first['next_cursor'])
    final = registry.subtree('r', max_depth=4, page_size=3, cursor=second['next_cursor'])
    pages = [first, second, final]
    assert [x['workflow_id'] for page in pages for x in page['items']] == list('rabczst')
    assert [edge['target'] for page in pages for edge in page['edges']] == list('abczst')
    assert not final['next_cursor'] and not final['truncated']
    with pytest.raises(RegistryError):
        registry.subtree('a', max_depth=4, page_size=3, cursor=first['next_cursor'])
    registry.remove_relation('a', 'z', 'contains')
    with pytest.raises(RegistryError):
        registry.subtree('r', max_depth=4, page_size=3, cursor=first['next_cursor'])


def test_readonly_inventory_and_exact_location(registry, tmp_path, monkeypatch, capsys):
    source, projects = old_network(tmp_path, 1)
    project = projects[0]
    folder = historical_item(project)
    (folder / 'nested').mkdir()
    (folder / 'nested/README.md').write_text('原件')
    (folder / 'README.md').write_text('人工说明')
    api = registry_migration._upgrade()
    monkeypatch.setattr(api.upgrade_workflow.artifact_policy, '_digest', lambda path: pytest.fail('不得读取原件'))
    assert api.main(['evidence-plan', '--project', str(project), '--json']) == 2
    result = json.loads(capsys.readouterr().out)
    assert result['count'] == 2 and result['content_checked'] is False
    assert result['items'][0]['files'] == ['nested/README.md', 'raw.json']
    assert (folder / 'README.md').read_text() == '人工说明'
    assert registry.locate(project)['gaps'][0]['code'] == 'independent_network'
    other = workspace(tmp_path, '项目 2')
    key = registry.register(other)['workflow_id']
    assert global_registry_cli.main(['--json', 'query', 'locate', str(other)]) == 0
    assert json.loads(capsys.readouterr().out)['data']['workflow_id'] == key
    assert registry.overview()['total'] == 1


def test_upgrade_lock_blocks_new_identity_and_edge(registry, tmp_path):
    other = registry.register(workspace(tmp_path, 'parent'))['workflow_id']
    project = workspace(tmp_path, 'child')
    lock = registry_migration._upgrade().project_upgrade_transaction.project_lock
    with lock(project):
        with pytest.raises(RegistryError, match='锁'):
            registry.register(project)
        assert not (project / '.frontier-node.json').exists()
    key = registry.register(project)['workflow_id']
    with lock(project):
        with pytest.raises(RegistryError, match='锁'):
            registry.add_relation(other, key, 'contains')
    assert not registry.relations()['edges']


def test_anchor_progress_is_advisory_and_bounded(registry, tmp_path, monkeypatch):
    source, projects = old_network(tmp_path, 11)
    plan = registry_migration.plan(registry, source, projects)
    save = registry_migration.central._atomic_json
    journals = []

    def interrupt(path, data, **kwargs):
        save(path, data, **kwargs)
        if path.name == 'journal.json':
            journals.append(path)
        if path.name == 'progress.json' and data['processed'] == 5:
            raise KeyboardInterrupt()

    with monkeypatch.context() as ctx:
        ctx.setattr(registry_migration.central, '_atomic_json', interrupt)
        with pytest.raises(KeyboardInterrupt):
            registry_migration.execute(registry, 'apply', source=source, projects=projects,
                                       fingerprint=plan['plan_fingerprint'], writers_stopped=True)
    assert registry_migration.execute(registry, 'status')['processed'] == 5
    assert len(journals) == 2
    # 进度提示损坏时从锚点复核，不能据数字跳过未完成的切换。
    journals[0].with_name('progress.json').write_text('broken')
    assert registry_migration.execute(registry, 'status')['processed'] == 0
    result = registry_migration.execute(registry, 'resume', writers_stopped=True)
    assert result['processed'] == 11 and result['state'] == 'completed'
    assert journals[0].with_name('progress.json').read_text() == 'broken'
    assert not registry.subtree(projects[0].name)['gaps']


@pytest.mark.parametrize('marker', ['source', 'central'])
def test_switch_never_clears_foreign_maintenance_token(registry, tmp_path, monkeypatch, marker):
    source, projects = old_network(tmp_path, 1)
    preview = registry_migration.plan(registry, source, projects)
    pending = registry.home / '.migration-pending.json'
    sealed = Path(str(source) + '.aw-migration')
    changed = sealed if marker == 'source' else pending
    write = registry_migration._write_anchor

    def replace_token(*args):
        write(*args)
        changed.write_text('{"id":"another"}')

    monkeypatch.setattr(registry_migration, '_write_anchor', replace_token)
    with pytest.raises(ValueError, match='维护'):
        registry_migration.execute(registry, 'apply', source=source, projects=projects,
                                   fingerprint=preview['plan_fingerprint'], writers_stopped=True)
    assert pending.exists() and sealed.exists() and json.loads(changed.read_text()) == {'id': 'another'}


def test_separate_network_checks_parent_before_creating_child(registry, tmp_path):
    source, projects = old_network(tmp_path, 1)
    parent = projects[0]
    journal = parent / '.agent-workflow/.upgrade-transactions/ab/journal.json'
    journal.parent.mkdir(parents=True)
    journal.write_text('{"schema_version":1,"state":"running"}')
    child = workspace(tmp_path, 'child')
    with pytest.raises(ValueError, match='事务'):
        light_cli.connect(child, parent=parent)
    assert not (child / node_workflow.IDENTITY).exists()
    assert not SQLiteRegistry(source).snapshot()['edges']


def test_nested_project_in_work_item_is_not_read(tmp_path, monkeypatch):
    scripts = registry_migration._upgrade()
    project = tmp_path / 'project'
    scripts.scaffold_workflow.scaffold_project(project)
    folder = historical_item(project)
    item = folder.parent
    (item / '.agent-workflow').mkdir()
    (folder / 'README.md').write_text('其他项目')
    opened = []
    real_open = Path.open

    def watch(path, *args, **kwargs):
        if item in path.parents:
            opened.append(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', watch)
    upgrade = scripts.batch_plan([project])
    inventory = scripts.evidence_plan([project])
    assert not opened
    assert upgrade['status'] == 'blocked' and inventory['count'] == 0 and inventory['gaps']
    assert light_report.generate(project, tmp_path, scope='self')[0]['status'] == 'partial'


def test_inventory_keeps_other_projects_and_warns_on_unsafe_item(tmp_path):
    scripts = registry_migration._upgrade()
    project = tmp_path / 'ok'
    scripts.scaffold_workflow.scaffold_project(project)
    folder = historical_item(project)
    (folder.parent.parent / 'W-invalid').symlink_to(tmp_path)
    result = scripts.evidence_plan([tmp_path / 'absent', project])
    assert result['count'] == 1 and result['items'][0]['files'] == ['raw.json']
    assert {gap['code'] for gap in result['gaps']} >= {'evidence_unchecked', 'evidence_manifest_missing'}
    assert {gap['project'] for gap in result['gaps']} == {str(project), str(tmp_path / 'absent')}


def test_report_rechecks_graph_with_unchanged_revision(registry, tmp_path):
    source, projects = old_network(tmp_path, 2)
    result, report = light_report.generate(projects[0], tmp_path)
    destination = tmp_path.parent / (tmp_path.name + '-output.md')
    with sqlite3.connect(str(source)) as connection:
        connection.execute('DELETE FROM edges')
    with pytest.raises(node_workflow.StaleRun):
        light_report.write_report(report, destination, source_root=tmp_path, registry=result['_registry'],
                                  sources=result['_sources'], result=result)
    assert not destination.exists()


def test_paging_refuses_changed_range_with_same_revision(registry, tmp_path):
    parent, child, new = [registry.register(workspace(tmp_path, name))['workflow_id']
                          for name in ('root', 'child', 'new')]
    registry.add_relation(parent, child, 'contains')
    page = registry.subtree(parent, page_size=1)
    with sqlite3.connect(str(registry.database_path)) as connection:
        connection.execute('UPDATE edges SET target=? WHERE target=?', (new, child))
    with pytest.raises(RegistryError, match='游标'):
        registry.subtree(parent, page_size=1, cursor=page['next_cursor'])


def test_migration_inherits_legacy_workset_names_and_aliases(tmp_path, registry):
    source, projects = old_network(tmp_path, 2)
    names = projects[0] / '.agent-workflow/frontier/nodes.md'
    names.parent.mkdir(parents=True, exist_ok=True)
    names.write_text(
        '| 节点 ID | 中文名称 | 别名 |\n'
        '| --- | --- | --- |\n'
        '| project-0 | 晓宇工作集 | 工作集 |\n'
        '| project-1 | 反馈系统／客服系统 | feedbackserver |\n',
        encoding='utf-8',
    )
    preview = registry_migration.plan(registry, source, projects)
    assert preview['can_apply']
    by_id = {item['workflow_id']: item for item in preview['items']}
    assert by_id['project-1']['display_name'] == '反馈系统'
    assert by_id['project-1']['aliases'] == ['客服系统', 'feedbackserver']
    result = registry_migration.execute(
        registry, 'apply', source=source, projects=projects,
        fingerprint=preview['plan_fingerprint'], writers_stopped=True,
    )
    assert result['state'] == 'completed'
    assert registry.show('project-1')['item']['display_name'] == '反馈系统'
    anchor = json.loads((projects[1] / '.frontier-node.json').read_text(encoding='utf-8'))
    assert anchor['display_name'] == '反馈系统'
    assert anchor['aliases'] == ['客服系统', 'feedbackserver']
