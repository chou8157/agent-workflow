"""合成工作空间及临时中央库。校验自动恢复点与业务提交的独立性。"""
import datetime as dt
import json
import sqlite3
from pathlib import Path

import pytest

from experiments.frontier import global_registry_cli, registry_backup
from experiments.frontier.global_registry import GlobalRegistry
from experiments.frontier.registry_backup import retention
from experiments.frontier.sqlite_store import SQLiteRegistry, change_months
from experiments.frontier.test_global_registry import project, hashes


@pytest.fixture
def registry(tmp_path):
    registry = GlobalRegistry(tmp_path / 'registry')
    registry.init()
    return registry


def snapshots(registry):
    return sorted(registry.recovery_points.root.glob('*.sqlite3'))


def test_month_without_any_snapshot_and_months_without_changes(tmp_path, registry, monkeypatch):
    # 旧库没有月份资料。只读检查或事务回滚都不应补造历史。
    initial = hashes(registry.home)
    assert registry.doctor()['gaps'] == [] and hashes(registry.home) == initial
    with pytest.raises(RuntimeError):
        with registry._transaction() as connection:
            registry._bump(connection)
            raise RuntimeError('回滚')
    with registry._transaction(readonly=True) as connection:
        assert not change_months(connection)
        assert not connection.execute("SELECT 1 FROM sqlite_master WHERE name='backup_change_months'").fetchone()

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()
    with monkeypatch.context() as patch:
        patch.setattr(registry.recovery_points, 'create', interrupt)
        with pytest.raises(KeyboardInterrupt):
            registry.register(project(tmp_path, 'first'))
    assert not snapshots(registry) and not registry.recovery_points.index.exists()
    with registry._transaction(readonly=True) as connection:
        month, = change_months(connection)
    first = dt.date.fromisoformat(month + '-01')

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(first.year + 1, first.month, 1, tzinfo=tz)

    before = hashes(registry.home)
    monkeypatch.setattr(dt, 'datetime', Clock)
    gaps = registry.doctor()['gaps']
    assert [(gap['code'], gap['month']) for gap in gaps] == [('missing_backup_month', month)]
    assert hashes(registry.home) == before


def test_backup_batch_replay_and_compatibility_writer(tmp_path, registry):
    assert not registry.doctor()['backups'] and not registry.recovery_points.root.exists()
    paths = [project(tmp_path, key) for key in ('a', 'b')]
    with registry.recovery_points.batch():
        a, b = [registry.automatic(p)['workflow_id'] for p in paths]
    assert len(snapshots(registry)) == 1
    registry.automatic(paths[0])
    assert registry.recovery_points.create()['status'] == 'unchanged'
    assert len(snapshots(registry)) == 1
    store = SQLiteRegistry(registry.database_path)
    rev = store.snapshot()['revision']
    rev = store.apply(rev)
    assert len(snapshots(registry)) == 1
    store.apply(rev, add_edges=[dict(source=a, target=b, kind='contains')])
    assert len(snapshots(registry)) == 2 and registry.doctor()['automatic']['covered']
    original = hashes(paths[0]), hashes(paths[1])
    saved = max(registry.doctor()['backups'], key=lambda row: row['revision'])
    registry.unregister(a)
    assert len(snapshots(registry)) == 4
    registry.restore(saved['path'])
    result = registry.doctor()
    assert result['automatic']['covered'] and result['automatic']['generation'] != 'initial'
    assert registry.show(a)['item']['lifecycle'] == 'active'
    assert registry.relations()['edges'][0]['target'] == b
    assert (hashes(paths[0]), hashes(paths[1])) == original


def test_failure_separate_retry_and_protected_precondition(tmp_path, registry, monkeypatch, capsys):
    path = project(tmp_path, 'root')
    def fail(*args):
        raise OSError('磁盘满')
    args = ['--json', '--registry-home', str(registry.home)]
    with monkeypatch.context() as patch:
        patch.setattr(GlobalRegistry, '_copy_database', fail)
        assert global_registry_cli.main(args + ['register', str(path)]) == 1
        response = json.loads(capsys.readouterr().out)
        assert response['warnings'][0]['code'] == 'automatic_backup_failed'
        key = response['data']['workflow_id']
        before = registry.doctor()
        assert not before['automatic']['covered']
        with pytest.raises(OSError):
            registry.unregister(key)
        assert registry.show(key)['item']['lifecycle'] == 'active'
    assert global_registry_cli.main(args + ['backup-policy', 'retry']) == 0
    restored = registry.doctor()
    assert restored['revision'] == before['revision'] and restored['automatic']['covered']


def test_rotation_private_files_and_damaged_latest(tmp_path, registry):
    points = registry.recovery_points
    points.policy('off')
    key = registry.register(project(tmp_path, 'a'))['workflow_id']
    assert not snapshots(registry)
    points.policy('on')
    points.policy('cleanup-off')
    manual = Path(registry.backup()['destination'])
    for i in range(12):
        registry.rename(key, '项目' + str(i))
    assert len(snapshots(registry)) == 12
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in snapshots(registry))
    unknown = points.root / ('ordinary-' + '0' * 32 + '.sqlite3')
    unknown.write_bytes(b'other')
    damaged = Path(max(registry.doctor()['backups'], key=lambda row: row['revision'])['path'])
    damaged.write_bytes(b'broken')
    result = registry.doctor()
    assert not result['automatic']['covered'] and any(w['code']=='stale_backup' for w in result['warnings'])
    points.policy('cleanup-on')
    registry.rename(key, '最终名称')
    result = registry.doctor()
    assert len([row for row in result['backups'] if row['usable'] and 'generation' in row]) == 10
    assert damaged.read_bytes() == b'broken' and manual.is_file() and unknown.read_bytes() == b'other'
    assert result['automatic']['covered']


def ordinary_history(tmp_path, registry, last):
    points = registry.recovery_points
    key = registry.register(project(tmp_path, '修订2'))['workflow_id']
    for revision in range(3, last + 1):
        registry.rename(key, '修订' + str(revision))
    catalog = json.loads(points.index.read_text())
    rows = {row['revision']: row for row in catalog['entries']}
    assert set(rows) == set(range(2, last + 1))
    return key, catalog, rows


@pytest.mark.parametrize('damage', [None, 'file', 'generation'])
def test_rotation_counts_only_restorable_snapshots(tmp_path, registry, damage):
    points = registry.recovery_points
    key, catalog, rows = ordinary_history(tmp_path, registry, 11)
    fifth = points.root / rows[5]['name']
    if damage == 'generation':
        rows[5]['generation'] = 'initia1'
        points.index.write_text(json.dumps(catalog))
    elif damage == 'file':
        fifth.write_bytes(b'broken')
    original = fifth.read_bytes()
    registry.rename(key, '修订12')
    result = registry.doctor()
    expected = {2, 3, 4, 6, 7, 8, 9, 10, 11, 12} if damage else set(range(3, 13))
    assert {row['revision'] for row in result['backups'] if row['usable']} == expected
    assert result['automatic']['covered'] and fifth.read_bytes() == original
    assert len(snapshots(registry)) == (11 if damage else 10)
    assert [w['code'] for w in points.warnings] == (['invalid_backup'] if damage else [])
    if damage == 'generation':
        with pytest.raises(ValueError, match='清单'):
            registry.restore(fifth)
    revision = min(expected)
    restored = registry.restore(points.root / rows[revision]['name'])
    assert restored['source_revision'] == revision and restored['revision'] == 13
    assert registry.show(key)['item']['display_name'] == '修订' + str(revision)


def test_retry_excludes_mismatched_revision_without_replaying_write(tmp_path, registry, capsys):
    points = registry.recovery_points
    points.policy('cleanup-off')
    key, catalog, rows = ordinary_history(tmp_path, registry, 12)
    rows[5]['revision'] = 55
    points.index.write_text(json.dumps(catalog))
    points.policy('cleanup-on')
    before = hashes(points.root)
    for _ in range(2):
        code = global_registry_cli.main(['--json', '--registry-home', str(registry.home), 'backup-policy', 'retry'])
        response = json.loads(capsys.readouterr().out)
        assert hashes(points.root) == before
        assert code == 1 and response['status'] == 'partial'
        assert response['data']['status'] == 'unchanged' and response['revision'] == 12
        assert [w['code'] for w in response['warnings']] == ['invalid_backup']
    assert registry.show(key)['item']['display_name'] == '修订12'
    assert registry.restore(points.root / rows[2]['name'])['source_revision'] == 2


@pytest.mark.parametrize('blocked', [5, 13])
def test_retry_stops_before_cleanup_or_duplicate_when_read_is_uncertain(tmp_path, registry, monkeypatch, blocked):
    points = registry.recovery_points
    points.policy('cleanup-off')
    _, _, rows = ordinary_history(tmp_path, registry, 13)
    points.policy('cleanup-on')
    before = hashes(points.root)
    reader = registry._backup_reader

    def busy(path, *args):
        if path.name == rows[blocked]['name']:
            raise sqlite3.OperationalError('副本暂时被锁定')
        return reader(path, *args)

    with monkeypatch.context() as patch:
        patch.setattr(registry, '_backup_reader', busy)
        with pytest.raises(ValueError, match='无法核验'):
            points.create(explicit=True)
        assert hashes(points.root) == before
    assert points.create(explicit=True)['status'] == 'unchanged'
    assert {row['revision'] for row in registry.doctor()['backups']} == set(range(4, 14))


def test_rotation_stops_if_a_retained_file_changes_during_verification(tmp_path, registry, monkeypatch):
    points = registry.recovery_points
    key, _, rows = ordinary_history(tmp_path, registry, 11)
    reader = registry._backup_reader

    def change_after_check(path, *args):
        if path.name == rows[2]['name']:
            (points.root / rows[5]['name']).write_bytes(b'changed')
        return reader(path, *args)

    with monkeypatch.context() as patch:
        patch.setattr(registry, '_backup_reader', change_after_check)
        assert registry.rename(key, '修订12')['revision'] == 12
    assert len(snapshots(registry)) == 11 and (points.root / rows[2]['name']).is_file()
    notice, = points.warnings
    assert notice['code'] == 'automatic_backup_failed' and 'backup-policy retry' in notice['message']
    assert notice['current_revision'] == notice['latest_revision'] == 12
    assert points.create(explicit=True)['status'] == 'unchanged'
    assert len(snapshots(registry)) == 11 and registry.doctor()['automatic']['covered']


def test_retry_rechecks_retained_files_between_deletions(tmp_path, registry, monkeypatch):
    points = registry.recovery_points
    points.policy('cleanup-off')
    _, _, rows = ordinary_history(tmp_path, registry, 13)
    points.policy('cleanup-on')
    unlink = Path.unlink

    def change_after_first_delete(path, *args, **kwargs):
        unlink(path, *args, **kwargs)
        if path.name == rows[3]['name']:
            (points.root / rows[5]['name']).write_bytes(b'changed')

    with monkeypatch.context() as patch:
        patch.setattr(Path, 'unlink', change_after_first_delete)
        with pytest.raises(ValueError, match='停止清理'):
            points.create(explicit=True)
    assert points.create(explicit=True)['status'] == 'unchanged'
    usable = {row['revision'] for row in registry.doctor()['backups'] if row['usable']}
    assert usable == {2, 4, 6, 7, 8, 9, 10, 11, 12, 13}


@pytest.mark.parametrize('mismatch', [False, True])
def test_rotation_preserves_last_restorable_february_snapshot(tmp_path, registry, monkeypatch, mismatch):
    points = registry.recovery_points
    points.policy('cleanup-off')
    key, catalog, rows = ordinary_history(tmp_path, registry, 71)

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 10, 12, tzinfo=tz)

    monkeypatch.setattr(dt, 'datetime', Clock)
    # 70 份。1 至 11 月有 11 个月位（2 月两份），12 月与前 29 天重合，当天 29 份。
    now = Clock.now(dt.timezone.utc)
    dates = [now.replace(year=2025, month=m, day=27) for m in range(1, 12)]
    dates.insert(2, dates[1].replace(day=28))
    dates.extend(now - dt.timedelta(days=d) for d in range(29, 0, -1))
    dates.extend(now - dt.timedelta(minutes=m) for m in range(28, -1, -1))
    for revision, date in enumerate(dates, 2):
        rows[revision]['created'] = date.isoformat()
    catalog['months'] = sorted({date.strftime('%Y-%m') for date in dates})
    if mismatch:
        rows[4]['generation'] = 'initia1'
    points.index.write_text(json.dumps(catalog))
    points.policy('cleanup-on')
    assert points.create(explicit=True)['status'] == 'unchanged'
    result = registry.doctor()
    february = 3 if mismatch else 4
    expected = {2, february} | set(range(5, 43)) | set(range(62, 72))
    assert {row['revision'] for row in result['backups'] if row['usable']} == expected
    assert len(snapshots(registry)) == (51 if mismatch else 50)
    assert [g['code'] for g in result['gaps']] == (['invalid_backup'] if mismatch else [])
    restored = registry.restore(points.root / rows[february]['name'])
    assert restored['source_revision'] == february and restored['revision'] == 72
    assert registry.show(key)['item']['display_name'] == '修订' + str(february)
    assert registry.rename(key, '恢复后继续')['revision'] == 73
    assert registry.doctor()['automatic']['covered']


def test_retention_utc_calendar_union_and_fallback():
    now = dt.datetime(2026, 1, 10, 10, tzinfo=dt.timezone.utc)
    entries = [dict(name=str(i), created=(now - dt.timedelta(hours=i*4)).isoformat(), revision=3000-i)
               for i in range(2400)]
    chosen = retention(entries, now)
    assert len(chosen) <= 52 and {str(i) for i in range(10)} <= chosen
    assert '57' in chosen  # 12 月 31 日 22 时
    assert '58' in retention([row for row in entries if row['name'] != '57'], now)
    for month in range(1, 13):
        month_entries = [row for row in entries if row['created'].startswith('2025-%02d-' % month)]
        assert month_entries[0]['name'] in chosen


def test_committed_before_backup_and_rotation_interruption(tmp_path, registry, monkeypatch):
    points = registry.recovery_points
    key = registry.register(project(tmp_path, 'p'))['workflow_id']
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()
    with monkeypatch.context() as patch:
        patch.setattr(points, 'create', interrupt)
        with pytest.raises(KeyboardInterrupt):
            registry.rename(key, '提交后中断')
    previous = hashes(registry.home)
    assert not registry.doctor()['automatic']['covered'] and hashes(registry.home) == previous
    assert registry.show(key)['item']['display_name'] == '提交后中断'
    points.create(explicit=True)
    for i in range(8):
        registry.rename(key, str(i))
    with monkeypatch.context() as patch:
        unlink = Path.unlink
        def fail(path, *args, **kwargs):
            if path.suffix == '.sqlite3':
                raise PermissionError('轮换中断')
            unlink(path, *args, **kwargs)
        patch.setattr(Path, 'unlink', fail)
        registry.rename(key, '清理权限异常')
    assert points.warnings[-1]['code'] == 'automatic_backup_failed'
    assert len(snapshots(registry)) == 11 and registry.doctor()['automatic']['covered']
    registry.rename(key, '下一次写入')
    assert registry.doctor()['automatic']['covered']


def test_bad_snapshot_does_not_rotate_and_missing_month_is_visible(tmp_path, registry, monkeypatch):
    points = registry.recovery_points
    key = registry.register(project(tmp_path, 'root'))['workflow_id']
    saved, = snapshots(registry)
    old = saved.read_bytes()
    real = registry._copy_database
    def corrupt(reader, target):
        meta = real(reader, target)
        target.write_bytes(b'broken')
        return meta
    with monkeypatch.context() as patch:
        patch.setattr(registry, '_copy_database', corrupt)
        registry.rename(key, '损坏快照')
    assert saved.read_bytes() == old and not registry.doctor()['automatic']['covered']
    saved.unlink()
    assert any(g['code'] == 'missing_backup_month' for g in registry.doctor()['gaps'])
    points.create(explicit=True)
    assert registry.doctor()['automatic']['covered']


def test_managed_restore_refuses_changed_valid_database(tmp_path, registry):
    key = registry.register(project(tmp_path, 'p'))['workflow_id']
    saved, = snapshots(registry)
    db = sqlite3.connect(saved)
    try:
        db.execute('UPDATE nodes SET display_name=? WHERE id=?', ('改动后的内容', key))
        db.commit()
        assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
    finally:
        db.close()
    before = hashes(registry.home)
    assert not registry.doctor()['automatic']['covered']
    with pytest.raises(ValueError, match='摘要'):
        registry.restore(saved)
    assert hashes(registry.home) == before
    assert registry.show(key)['item']['display_name'] == 'p'


def test_central_noop_keeps_covered_revision(tmp_path, registry):
    registry.register(project(tmp_path, 'same'))
    store = SQLiteRegistry(registry.database_path)
    revision = store.snapshot()['revision']
    saved = hashes(registry.home)
    assert store.apply(revision) == revision
    assert hashes(registry.home) == saved and registry.doctor()['automatic']['covered']
    with pytest.raises(ValueError, match='版本已变化'):
        store.apply(revision - 1)


def test_unrestorable_multi_parent_snapshot_is_not_a_recovery_point(tmp_path, registry):
    parent, other, child = [registry.register(project(tmp_path, name))['workflow_id']
                            for name in ('parent', 'other', 'child')]
    registry.add_relation(parent, child, 'contains')
    # 历史独立网络允许多个父节点，中央恢复入口拒绝此类快照。
    with sqlite3.connect(str(registry.database_path)) as db:
        db.execute("INSERT INTO edges VALUES (?,?,'contains')", (other, child))
        db.execute('UPDATE meta SET revision=revision+1')
    manual = registry.backup()['destination']
    with pytest.raises(ValueError, match='多个父节点'):
        registry.restore(manual)
    registry.rename(child, '仍有冲突')
    check = registry.doctor()
    assert not check['automatic']['covered']
    assert not next(row['usable'] for row in check['backups'] if row['path'] == manual)
    assert registry.recovery_points.warnings[-1]['code'] == 'automatic_backup_failed'
    with pytest.raises(ValueError, match='多个父节点'):
        registry.unregister(child)
    registry.remove_relation(other, child, 'contains')
    assert registry.doctor()['automatic']['covered']


def test_retry_reports_last_verified_point_and_actual_revision(tmp_path, registry, monkeypatch):
    saved = registry.register(project(tmp_path, 'first'))
    saved_path, = snapshots(registry)
    latest = registry.rename(saved['workflow_id'], '第二次修改')
    other, = set(snapshots(registry)) - {saved_path}
    other.write_bytes(b'broken')
    def fail(*args):
        raise OSError('磁盘空间不足')
    monkeypatch.setattr(registry, '_copy_database', fail)
    committed = registry.rename(saved['workflow_id'], '第三次修改')
    notice = registry.recovery_points.warnings[-1]
    assert committed['revision'] > latest['revision']
    assert notice['latest_revision'] == saved['revision']
    assert notice['current_revision'] == committed['revision']
    assert 'backup-policy retry' in notice['message']


@pytest.mark.parametrize('field,bad', [('created', 'broken'), ('revision', -1), ('generation', ''),
                                       ('sha256', 'a'), ('months', ['0000-05'])])
def test_damaged_catalog_stops_rotation_with_chinese_diagnostic(tmp_path, registry, field, bad):
    key = registry.register(project(tmp_path, 'private'))['workflow_id']
    points = registry.recovery_points
    catalog = json.loads(points.index.read_bytes())
    (catalog if field == 'months' else catalog['entries'][0])[field] = bad
    points.index.write_text(json.dumps(catalog))
    before = hashes(points.root)
    check = registry.doctor()
    assert any(g['code'] == 'backup_catalog_unavailable' and '备份' in g['message'] for g in check['gaps'])
    registry.rename(key, '业务仍可提交')
    assert points.warnings[-1]['code'] == 'automatic_backup_failed'
    assert before == hashes(points.root)


def test_cli_reports_snapshot_revision_even_if_another_writer_commits(tmp_path, registry, monkeypatch, capsys):
    first = registry.register(project(tmp_path, 'example'))
    from experiments.frontier.registry_backup import RecoveryPoints
    original = RecoveryPoints.committed
    def delayed(self, protected=False):
        with monkeypatch.context() as patch:
            patch.setattr(RecoveryPoints, 'committed', original)
            registry.rename(first['workflow_id'], '随后提交的内容')
        original(self, protected)
    monkeypatch.setattr(RecoveryPoints, 'committed', delayed)
    assert global_registry_cli.main(['--json', '--registry-home', str(registry.home), 'rename',
                                     first['workflow_id'], '首次提交']) == 0
    data = json.loads(capsys.readouterr().out)['data']
    assert data['backup_result']['revision'] == data['revision'] + 1 == registry.doctor()['revision']


def test_first_automatic_backup_notice_reaches_local_cli(tmp_path, monkeypatch):
    import subprocess
    import sys
    script = Path(__file__).resolve().parents[2] / 'agent-workflow/scripts/scaffold_workflow.py'
    home = tmp_path / '私有登记簿'
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '1')
    monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(home))
    def scaffold(name):
        return subprocess.run([sys.executable, '-B', script, tmp_path / name], check=True,
                              text=True, capture_output=True).stderr
    notice = scaffold('技术支持')
    info = GlobalRegistry(home).doctor()['automatic']
    assert info['covered'] and info['bytes'] > 0
    for text in ('仅备份登记簿', 'backup-policy off', str(info['bytes']), info['directory']):
        assert text in notice
    assert '待补' not in notice and 'backup-policy off' not in scaffold('运营')


def test_dense_rotation_does_not_reread_older_calendar_slots(tmp_path, registry, monkeypatch):
    points = registry.recovery_points
    key = registry.register(project(tmp_path, '首日'))['workflow_id']
    catalog = json.loads(points.index.read_text())
    old = catalog['entries'][0]
    yesterday = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
    old['created'] = yesterday.isoformat()
    points.index.write_text(json.dumps(catalog))
    checked, opened = [], []
    digest, reader = registry_backup._hash, registry._backup_reader

    def observe_hash(path):
        checked.append(path.name)
        return digest(path)

    def observe_reader(path, *args):
        opened.append(path.name)
        return reader(path, *args)

    monkeypatch.setattr(registry_backup, '_hash', observe_hash)
    monkeypatch.setattr(registry, '_backup_reader', observe_reader)
    for i in range(12):
        opened.clear()
        registry.rename(key, '密集变更' + str(i))
        assert len(opened) == len(set(opened)) <= 11
    assert len(opened) == 11 and not points.warnings
    assert old['name'] not in checked and len(snapshots(registry)) == 11
    assert registry.doctor()['automatic']['covered'] and old['name'] in checked


def test_wal_source_creates_standalone_snapshots_and_restores(tmp_path, registry):
    """系统 SQLite 3.43 在普通备份连接切换日志模式后可能遗留 -shm。"""
    key = registry.register(project(tmp_path, '店铺 订单'))['workflow_id']
    saved, = snapshots(registry)
    manual = Path(registry.backup()['destination'])
    for path in (saved, manual):
        assert not list(path.parent.glob(path.name + '-*'))
    assert registry.doctor()['automatic']['covered']
    assert registry.recovery_points.create()['status'] == 'unchanged'
    registry.unregister(key)
    registry.restore(saved)
    assert registry.show(key)['item']['lifecycle'] == 'active'
    assert registry.doctor()['automatic']['covered']
    assert not list(saved.parent.glob('*.sqlite3-*'))
