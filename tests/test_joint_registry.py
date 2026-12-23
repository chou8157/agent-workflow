"""阶段 5：恢复代次、历史活动和跨工作项往返。仅使用临时目录。"""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import scaffold_workflow
import task_context
import workspace_backup
import workspace_incremental
import workspace_restore
from experiments.frontier import light_cli, light_report, mvp_light
from experiments.frontier.global_registry import GlobalRegistry
from experiments.frontier.test_global_registry import project
from experiments.frontier.test_mvp_light import _copy_network, _survey_records


def test_manual_backup_cannot_mask_reused_revision_after_restore(tmp_path):
    registry = GlobalRegistry(tmp_path / 'central')
    registry.init()
    key = registry.register(project(tmp_path, 'sample'))['workflow_id']
    first = registry.backup()['destination']
    registry.rename(key, '旧三')
    registry.rename(key, '旧四')
    old = registry.backup()
    # 停写后移走权威库，恢复点只有修订 2，后续修订号可以复用。
    for path in registry.home.glob('registry.sqlite3*'):
        path.rename(tmp_path / path.name)
    assert registry.restore(first)['revision'] == 3
    registry.recovery_points.policy('off')
    assert registry.rename(key, '新四')['revision'] == old['revision'] == 4
    report = registry.doctor()
    assert not report['automatic']['covered']
    assert [(w['code'], w['backup_revision']) for w in report['warnings']] == [('stale_backup', 3)]
    assert Path(old['destination']).exists()
    manual = registry.backup()
    report = registry.doctor()
    assert report['warnings'] == [] and not report['automatic']['covered']
    registry.rename(key, '新五')
    assert registry.doctor()['warnings'][0]['path'] == manual['destination']


@pytest.mark.parametrize('scope', ['self', 'subtree'])
@pytest.mark.parametrize('missing', [True, False])
def test_legacy_dates_stay_readable_but_unverified_activities_are_gaps(tmp_path, scope, missing):
    nodes, _ = _copy_network(tmp_path)
    leaf = nodes / 'leaf'
    log = _survey_records(leaf, [('old', '2026-12-01', '旧摘要'), ('ok', '2026-12-02', '有据摘要')])
    state = log.parent / '.state.json'
    facts = json.loads(state.read_bytes())
    old = facts['activity_records'][0]
    if missing:
        del old['evidence_refs']
    else:
        old['evidence_refs'] = []
    state.write_text(json.dumps(facts), encoding='utf-8')
    before = state.read_bytes()
    start, end = '2026-12-01', '2026-12-31'
    origin = leaf if scope == 'self' else nodes / 'root'
    result, report = light_report.generate(origin, nodes, start_date=start, end_date=end, scope=scope)
    assert result['status'] == 'partial'
    assert result['layer_status']['overall_status'] == 'partial'
    window = mvp_light.activity_window(result, start, end)
    assert [r['summary'] for r in window['records']] == ['旧摘要', '有据摘要']
    assert 'leaf/' + log.parent.name not in window['unknown_date_work_items']
    assert '旧摘要' not in report and '有据摘要' in report
    assert 'old（2026-12-01）证据缺口' in report and '缺少证据引用' in report
    _, overview = light_report.generate(origin, nodes, scope=scope)
    assert '旧摘要' not in overview and '缺少证据引用' in overview
    assert state.read_bytes() == before


def test_same_default_activity_key_in_separate_items_round_trips(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    root, target, pack = tmp_path / '原件', tmp_path / '新根', tmp_path / '全量.awpack'
    scaffold_workflow.scaffold_project(root)
    evidence = '.agent-workflow/30-records/current-status.md'
    ids = []
    for name in ('W-one', 'W-two'):
        item = task_context.create_work_item(root, name, name, '测试', '')
        args = (root, name, '2026-12-01', '联合验证', 'completed', evidence, 1, 1)
        assert light_cli.record(*args)['status'] == 'created'
        assert light_cli.record(*args)['status'] == 'unchanged'
        ids.append(task_context.read_state(item)['activity_records'][0]['id'])
    assert ids[0] == ids[1]
    for dates in ({}, dict(start_date='2026-12-01', end_date='2026-12-31')):
        result, report = light_report.generate(root, root, scope='self', **dates)
        assert len(mvp_light.extract_activity_records(result)) == 2
        assert report.count('联合验证') == 1
        assert 'W-one/.state.json' in report and 'W-two/.state.json' in report
        if dates:
            assert report.count('  - 工作项：') == report.count('  - 证据：') == 1
            assert all(row['source_sha256'] in report for row in mvp_light.extract_activity_records(result))
    grants = ('agents-managed', 'agents-user', 'baseline', 'paths')
    plan = workspace_backup.export(root, pack, grants=grants)
    assert plan['report']['blocked_items'] == []
    workspace_backup.export(root, pack, grants=grants, apply=plan['plan'], stopped=True, retain=True)
    assert workspace_restore.restore(pack, target)['blockers']
    monkeypatch.setenv('HOME', str(tmp_path / '新用户'))
    (tmp_path / '新用户').mkdir()
    plan = workspace_restore.restore(pack, target)
    assert plan['blockers'] == []
    workspace_restore.restore(pack, target, apply=plan['plan'], stopped=True, trust=True)
    for name in ('W-one', 'W-two'):
        relative = Path('.agent-workflow/30-records/work-items') / name / '.state.json'
        assert (root / relative).read_bytes() == (target / relative).read_bytes()
    assert workspace_restore.incremental(pack, target, grants=grants)['identical'] == ['W-one', 'W-two']


def test_restored_registry_accepts_independent_network_and_still_rejects_unknown_tables(tmp_path, monkeypatch):
    from experiments.frontier import registry_migration
    from experiments.frontier.test_registry_evolution import old_network

    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(tmp_path / 'central'))
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    registry = GlobalRegistry()
    registry.init()
    registry.restore(registry.backup()['destination'])
    source, projects = old_network(tmp_path, 2)
    preview = registry_migration.plan(registry, source, projects)
    assert preview['can_apply']
    result = registry_migration.execute(registry, 'apply', source=source, projects=projects,
                                        fingerprint=preview['plan_fingerprint'], writers_stopped=True)
    assert result['state'] == 'completed'
    assert registry.overview()['total'] == 2 and len(registry.relations()['edges']) == 1
    assert registry.doctor()['automatic']['covered']
    with registry._transaction() as connection:
        before = registry_migration._database_hash(connection)
        connection.execute("UPDATE backup_generation SET generation='changed'")
        assert registry_migration._database_hash(connection) != before
        connection.execute('CREATE TABLE unexpected(value TEXT)')
        with pytest.raises(ValueError, match='未知数据表'):
            registry_migration._database_hash(connection)
        connection.rollback()


@pytest.mark.parametrize('sidecar', [None, '-shm', '-journal', '-wal'])
def test_cold_registry_read_is_guarded_and_never_ignores_logs(tmp_path, monkeypatch, sidecar):
    import sqlite3
    from experiments.frontier.global_registry import RegistryError
    from experiments.frontier.sqlite_store import SQLiteRegistry, registry_guard

    registry = GlobalRegistry(tmp_path / 'central')
    registry.init()
    path = registry.database_path
    for suffix in ('-wal', '-shm'):
        auxiliary = Path(str(path) + suffix)
        if auxiliary.exists():
            assert suffix == '-shm' or not auxiliary.stat().st_size
            auxiliary.rename(tmp_path / auxiliary.name)
    if sidecar:
        Path(str(path) + sidecar).write_bytes(b'pending')
    connect = sqlite3.connect

    def cold(database, *args, **kwargs):
        if str(database) in (path.as_uri() + '?mode=ro', path.as_uri() + '?mode=rw'):
            raise sqlite3.OperationalError('unable to open database file')
        return connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, 'connect', cold)
    before = {p.name: p.read_bytes() for p in registry.home.iterdir() if p.is_file()}
    with pytest.raises(RegistryError):
        with registry._transaction():
            pytest.fail('禁止写入降级')
    store = SQLiteRegistry(path)
    if sidecar:
        with pytest.raises(RegistryError, match='辅助文件'):
            store.snapshot(include_labels=True)
        with pytest.raises(RegistryError, match='辅助文件'):
            registry.overview()
    else:
        assert registry.overview()['total'] == 0
        assert store.snapshot(include_labels=True)['labels'] == {}
        assert store.snapshot()['nodes'] == []
        with registry._transaction(readonly=True) as reader:
            assert reader.execute('PRAGMA query_only').fetchone() == (1,)
            with pytest.raises(ValueError, match='锁定'):
                with registry_guard(path, timeout=0):
                    pytest.fail('冷读只允许独占核对')
        with pytest.raises(RegistryError, match='变化'):
            with registry._transaction(readonly=True):
                path.touch()
    assert before == {p.name: p.read_bytes() for p in registry.home.iterdir() if p.is_file()}


@pytest.mark.parametrize('protected', [False, True])
def test_backup_retry_and_protection_use_guarded_cold_read(tmp_path, monkeypatch, protected):
    import sqlite3
    from experiments.frontier.global_registry import RegistryError
    registry = GlobalRegistry(tmp_path / 'central')
    registry.init()
    path = registry.database_path
    for suffix in ('-wal', '-shm'):
        control = Path(str(path) + suffix)
        if control.exists():
            assert suffix != '-wal' or not control.stat().st_size
            control.rename(tmp_path / control.name)
    connect = sqlite3.connect

    def cold(database, *args, **kwargs):
        if str(database) == path.as_uri() + '?mode=ro':
            raise sqlite3.OperationalError('unable to open database file')
        return connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, 'connect', cold)
    points = registry.recovery_points
    result = points.create(protected=protected, explicit=True)
    assert result['status'] == 'backup_completed'
    assert points.create(protected=protected, explicit=True)['status'] == 'unchanged'
    assert registry.doctor()['automatic']['covered']
    Path(str(path) + '-journal').write_bytes(b'pending')
    with pytest.raises(RegistryError, match='辅助文件'):
        points.create(protected=protected, explicit=True)


def test_older_writer_restored_initial_database_cannot_claim_current_generation(tmp_path):
    import sqlite3
    registry = GlobalRegistry(tmp_path / 'central')
    registry.init()
    key = registry.register(project(tmp_path, 'sample'))['workflow_id']
    original = registry.backup()['destination']
    registry.restore(original)
    assert registry.doctor()['automatic']['covered']
    # 模拟旧版从初代备份恢复后只保留配置内的代次，修订号恰好重用。
    with sqlite3.connect(registry.database_path) as connection:
        connection.execute('DROP TABLE backup_generation')
    connection.close()
    report = registry.doctor()
    assert report['status'] == 'partial' and not report['automatic']['covered']
    assert any(gap['code'] == 'generation_mismatch' for gap in report['gaps'])
    with pytest.raises(ValueError, match='代次'):
        registry.recovery_points.create(explicit=True)
    with pytest.raises(ValueError, match='代次'):
        registry.rename(key, '不可覆盖')
    from experiments.frontier.sqlite_store import SQLiteRegistry
    with pytest.raises(ValueError, match='代次'):
        SQLiteRegistry(registry.database_path).apply(report['revision'])
    registry.restore(original)
    assert registry.doctor()['automatic']['covered']
