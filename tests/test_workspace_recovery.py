"""试用 C。每项使用隔离 HOME 和新建工作空间，不读取真实业务样本。"""
from pathlib import Path
import hashlib
import json
import os
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'
sys.path.insert(0, str(SCRIPTS))
import scaffold_workflow
import task_context
import workspace
import workspace_archive
import workspace_backup as snapshots
import workspace_restore as restore
import workspace_store as store
from experiments.frontier import activity_closeout

FULL = ('agents-managed', 'agents-user', 'baseline', 'paths')


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    path = tmp_path / '原 用户' / '研究'
    scaffold_workflow.scaffold_project(path)
    return path


def add(root, name='W-one', parent=''):
    item = task_context.create_work_item(root, name, '研究 ' + name, '调研', parent)
    task_context.set_status(root, name, 'in_progress')
    return item


def finish(root, name='W-one'):
    return activity_closeout.closeout(root, name, 'check-' + name, '2026-12-23', '已核实合成问卷',
                                      'completed', tests=['两笔明细均相符'], lifecycle='completed')


def exported(root, output, **options):
    plan = snapshots.export(root, output, **options)
    assert not output.exists()
    result = snapshots.export(root, output, apply=plan['plan'], retain=True, stopped=True, **options)
    assert result['status'] == 'exported'
    return output


def activate(path, target):
    plan = restore.restore(path, target)
    assert not plan['blockers'], plan
    return restore.restore(path, target, apply=plan['plan'], stopped=True, trust=True)


def test_switches_do_not_imply_permission_or_copy_old_work(root):
    assert not store.global_policy() and not store.storage().exists()
    add(root)
    assert not store.storage().exists()
    store.global_policy('on')
    assert snapshots.backup(root)['status'] == 'unauthorized'
    store.configure(root, mode='off', authorize=True, retention='keep')
    store.global_policy('off')
    store.global_policy('on')
    assert snapshots.backup(root)['status'] == 'disabled'
    assert not snapshots.history(root)
    store.configure(root, mode='inherit')
    assert snapshots.backup(root)['status'] == 'created'
    store.global_policy('off')
    assert snapshots.backup(root)['status'] == 'disabled'
    store.configure(root, mode='on')
    assert snapshots.backup(root)['status'] == 'unchanged'
    store.configure(root, revoke=True)
    assert snapshots.backup(root)['status'] == 'unauthorized'
    assert len(snapshots.history(root)) == 1
    assert not (root / store.ANCHOR).exists()


def test_closeout_failure_retry_and_no_intermediate_snapshot(root, monkeypatch):
    store.configure(root, authorize=True, mode='on', retention='rotate', grants=FULL)
    item = add(root)
    assert len(snapshots.history(root)) == 1
    with monkeypatch.context() as scoped:
        def fail(*args):
            raise OSError('磁盘满')
        scoped.setattr(workspace_archive, 'write_archive', fail)
        assert finish(root)['backup']['status'] == 'failed'
    assert len(snapshots.history(root)) == 1
    path = Path(snapshots.backup(root)['path'])
    assert snapshots.backup(root)['status'] == 'unchanged'
    assert not finish(root)['recorded']
    assert len(snapshots.history(root)) == 2
    files, meta = workspace_archive.read_archive(path)
    state = json.loads(files[store.ITEMS + 'W-one/.state.json'])
    assert state == task_context.read_state(item)
    assert len(state['activity_records']) == 1 and state['status'] == 'completed'
    assert not meta['report']['blocked_items']
    assert not any(p.endswith(('.lock', '.tmp', '.finalize-pending.json')) for p in files)
    root.rename(root.with_name('已离线'))
    result = activate(path, root)
    assert result['registry'] == 'not_applied' and not store.policy(root)['authorized']
    assert task_context.read_state(item) == state
    assert not finish(root)['recorded']


@pytest.mark.parametrize('retention,count', [('keep', 10), ('rotate', 5)])
def test_rotation_and_no_writes_during_idle(root, monkeypatch, retention, count):
    item = add(root)
    config = store.configure(root, authorize=True, mode='on', retention=retention)
    folder = Path(config['directory'])
    for name in ('manual.awpack', 'protect-test.awpack', 'auto-other.awpack'):
        (folder / name).write_bytes('用户文件'.encode())
    clock = [1790000000]
    monkeypatch.setattr(snapshots.time, 'time', lambda: clock[0])
    for i, delta in enumerate([0, 30, 40, snapshots.WEEK-1, snapshots.WEEK, 2*snapshots.WEEK,
                               2*snapshots.WEEK+1, 2*snapshots.WEEK+2, 2*snapshots.WEEK+3, 2*snapshots.WEEK+4]):
        clock[0] = 1790000000 + delta
        (item / 'current-status.md').write_text('第 %s 轮' % i)
        saved = snapshots.backup(root)
        assert saved['marked'] == (i in (0, 4, 5))
    clock[0] += 10 * snapshots.WEEK
    assert snapshots.backup(root)['status'] == 'unchanged'
    history = snapshots.history(root)
    assert len(history) == count and all(h['valid'] for h in history)
    assert len(list(folder.glob('*.awpack'))) == count + 3
    if retention == 'rotate':
        assert sum(h['marked'] for h in history) == 2
    (folder / history[-1]['name']).write_bytes('损坏'.encode())
    result = snapshots.backup(root)
    assert result['damaged'] == 1 and result['removed'] == 0
    assert len(snapshots.history(root)) == count + 1


def test_refuse_interruption_and_source_drift(root, monkeypatch):
    item = add(root)
    store.configure(root, authorize=True, mode='on', retention='rotate')
    original = workspace_archive.write_archive
    with store.directory_lock(root / store.FLOW, shared=True), pytest.raises(ValueError):
        snapshots.backup(root)
    pending = item / task_context.PENDING
    pending.write_text('{}')
    with pytest.raises(ValueError):
        snapshots.backup(root)
    pending.unlink()
    def changed(*args):
        original(*args)
        (item / 'work-item.md').write_text('并发修改')
    monkeypatch.setattr(workspace_archive, 'write_archive', changed)
    with pytest.raises(ValueError, match='变化'):
        snapshots.backup(root)
    assert not snapshots.history(root)


def test_offline_quick_and_full_new_home(root, tmp_path, monkeypatch):
    add(root, 'W-A')
    add(root, 'W-B')
    report = root / '报告.md'
    report.write_text('合成报告')
    finish(root, 'W-A')
    quick = exported(root, tmp_path / 'quick', items=['W-A'])
    full = exported(root, tmp_path / 'full', grants=FULL, inventory=True, external=['报告.md'])
    assert restore.restore(full, tmp_path / '其他路径')['blockers']
    assert restore.restore(quick, tmp_path / '参考')['blockers']
    assert not any('W-B' in key for key in restore.inspect(quick)['paths'])
    assert restore.inspect(quick, store.ITEMS + 'W-A/work-item.md')['text']
    key = store.policy(root)['id']
    old = root.with_name('原端')
    root.rename(old)
    target = tmp_path / '新用户'
    monkeypatch.setenv('HOME', str(tmp_path / '新家'))
    result = activate(full, target)
    assert result['local'] == 'ready' and store.policy(target)['id'] == key
    assert (target / report.name).read_text() == '合成报告'
    assert (target / 'AGENTS.md').read_bytes() == (old / 'AGENTS.md').read_bytes()
    assert not finish(target, 'W-A')['recorded']
    assert finish(target, 'W-B')['recorded']
    assert restore.restore(full, target)['blockers']


def test_incremental_selected_conflict_stale_retry_and_protection(root, tmp_path):
    a, b, c = [add(root, name) for name in ('W-A','W-B','W-C')]
    finish(root, 'W-A')
    archive = exported(root, tmp_path / 'old', grants=FULL)
    a.rename(tmp_path / '原端 A')
    (c / 'work-item.md').write_text('新机编辑')
    d = add(root, 'W-D')
    def preview():
        return restore.incremental(archive, root, items=['W-A'], grants=FULL)
    def apply(plan):
        return restore.incremental(archive, root, items=['W-A'], grants=FULL, apply=plan['plan'],
                                   stopped=True, trust=True, retain=True)
    plan = preview()
    assert [plan[k] for k in ('available','identical','conflicts','target_only')] == [['W-'+c] for c in 'ABCD']
    (d / 'current-status.md').write_text('新进展')
    with pytest.raises(ValueError):
        apply(plan)
    assert not a.exists()
    result = apply(preview())
    assert result['added'] == ['W-A']
    assert restore.inspect(Path(result['protection']['path']))['kind'] == 'protection'
    assert apply(preview())['status'] == 'unchanged'
    assert len(task_context.read_state(a)['activity_records']) == 1
    assert (c / 'work-item.md').read_text() == '新机编辑'
    assert (d / 'current-status.md').read_text() == '新进展'
    other = tmp_path / '同名异身份'
    scaffold_workflow.scaffold_project(other)
    with pytest.raises(ValueError, match='身份'):
        restore.incremental(archive, other)


def test_activation_race_preserves_arriving_data(root, tmp_path, monkeypatch):
    add(root)
    path = exported(root, tmp_path / 'test')
    root.rename(tmp_path / 'offline')
    original = restore._rename_new
    def race(source, dest):
        dest.mkdir()
        (dest / '新文件').write_text('不能覆盖')
        original(source, dest)
    monkeypatch.setattr(restore, '_rename_new', race)
    with pytest.raises(OSError):
        activate(path, root)
    assert (root / '新文件').read_text() == '不能覆盖'
    assert not (root / store.FLOW).exists()


def test_cli_readonly_and_ambiguous_flags(root, capsys):
    assert workspace.main(['policy', str(root)]) == 0
    assert not json.loads(capsys.readouterr().out)['authorized']
    assert workspace.main(['policy', str(root), '--mode=on', '--mode', 'off']) == 1
    assert not store.storage().exists()


@pytest.mark.parametrize('published', [True, False])
def test_crash_during_publish_resumes_exact_snapshot(root, monkeypatch, published):
    add(root)
    config = store.configure(root, mode='on', authorize=True, retention='rotate')
    original = workspace_archive.rename_new
    def interrupt(source, target):
        if published:
            original(source, target)
        raise InterruptedError('模拟故障')
    with monkeypatch.context() as patch:
        patch.setattr(workspace_archive, 'rename_new', interrupt)
        with pytest.raises(InterruptedError):
            snapshots.backup(root)
    assert snapshots.backup(root)['status'] == ('unchanged' if published else 'created')
    records = snapshots.history(root)
    assert len(records) == 1 and records[0]['valid'] and 'pending' not in records[0]
    assert set(Path(config['directory']).glob('*.awpack')) == {Path(records[0]['path'])}


def test_history_after_loss_and_delivery_structure(tmp_path, monkeypatch):
    import check_workflow
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    root = tmp_path / '标准空间'
    scaffold_workflow.scaffold_project(root, profile='standard')
    add(root)
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=FULL)
    path = snapshots.backup(root)['path']
    root.rename(tmp_path / '原件离线')
    assert snapshots.history(root)[0]['path'] == path
    assert activate(Path(path), root)['local'] == 'ready'
    assert not check_workflow.check_project(root)
    for sub in ('archive', 'published', 'staging'):
        assert (root / store.FLOW / '30-records/delivery' / sub).is_dir()


def test_incomplete_snapshot_never_rotates_or_authorizes_export(root, tmp_path):
    item = add(root)
    store.configure(root, mode='on', authorize=True, retention='rotate')
    snapshots.backup(root)
    original = snapshots.history(root)
    plan = snapshots.export(root, tmp_path / 'archive')
    store.configure(root, revoke=True)
    with pytest.raises(ValueError):
        snapshots.export(root, tmp_path / 'archive', apply=plan['plan'], stopped=True, retain=True)
    store.configure(root, mode='on', authorize=True, retention='rotate')
    (item / 'current-status.md').write_text('到期 2027-03-11 必须销毁')
    with pytest.raises(ValueError):
        snapshots.backup(root)
    assert snapshots.history(root) == original


def test_save_waits_for_brief_snapshot_lock(root):
    import threading
    add(root)
    with store.directory_lock(root / store.FLOW):
        with pytest.raises(ValueError, match='备份'):
            with task_context.item_write(root, root / store.ITEMS / 'W-one', timeout=0):
                pytest.fail('不得越过目录锁')
    locked = threading.Event()
    release = threading.Event()
    def hold():
        with store.directory_lock(root / store.FLOW):
            locked.set()
            release.wait(0.2)
    thread = threading.Thread(target=hold)
    thread.start()
    try:
        assert locked.wait(2)
        assert finish(root)['recorded']
    finally:
        release.set()
        thread.join()
    assert not finish(root)['recorded']


@pytest.mark.parametrize('deleted', [True, False])
def test_rotation_interruption_resumes_without_false_damage(root, monkeypatch, deleted):
    item = add(root)
    folder = Path(store.configure(root, mode='on', authorize=True, retention='rotate')['directory'])
    for i in range(4):
        (item / 'current-status.md').write_text(str(i))
        snapshots.backup(root)
    previous = snapshots.history(root)
    retiring = Path(previous[1]['path'])
    unlink = Path.unlink
    def interrupt(path, *args, **kwargs):
        if path == retiring:
            if deleted:
                unlink(path)
            raise InterruptedError('模拟清理时中断')
        return unlink(path, *args, **kwargs)
    (item / 'current-status.md').write_text('4')
    with monkeypatch.context() as patch:
        patch.setattr(Path, 'unlink', interrupt)
        with pytest.raises(InterruptedError):
            snapshots.backup(root)
    result = snapshots.backup(root)
    assert result['status'] == 'unchanged' and not result['damaged']
    rows = snapshots.history(root)
    assert len(rows) == 4 and all(row['valid'] and not row.get('pending') for row in rows)
    assert not retiring.exists() and rows[:3] == [previous[0], *previous[2:]]
    assert set(folder.glob('*.awpack')) == {Path(row['path']) for row in rows}


def test_old_spaces_upgrade_without_copying_or_changing_consent(tmp_path, monkeypatch):
    import unified_upgrade
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    store.global_policy('on')
    for mode in ('inherit', 'on', 'off', None):
        root = tmp_path / str(mode)
        scaffold_workflow.scaffold_project(root)
        (root / store.FLOW / 'WORKFLOW_VERSION').write_text('6\n')
        if mode:
            store.configure(root, mode=mode, authorize=True, retention='keep', grants=FULL)
        original = store.policy(root)
        plan = unified_upgrade.build_plan(root)
        result = unified_upgrade.apply_plan(plan, root, None, None, False, True, False)
        assert result['results']['project']['transaction_status'] == 'committed'
        assert store.policy(root) == original and not snapshots.history(root)
        assert store.settings_path(root).exists() == bool(mode)
        assert (root / store.FLOW / 'WORKFLOW_VERSION').read_text().strip() == '7'
    assert not list(store.storage().rglob('*.awpack'))


def test_upgrade_refuses_to_retain_restricted_preimage(root):
    import project_upgrade_transaction as upgrade
    path = root / 'AGENTS.md'
    path.write_text('业务访谈，到期 2027-01-01 必须销毁')
    plan = {'safe_actions': [{'target': str(path)}]}
    with pytest.raises(ValueError, match='保护点'):
        upgrade.build_plan(root, plan, {})
    path = root / store.FLOW / '.document-baseline.json'
    path.write_text(json.dumps({'嵌入': '到期 2027-01-01 必须销毁'}))
    with pytest.raises(ValueError, match='保护点'):
        upgrade.build_plan(root, {'safe_actions': [{'target': str(path)}]}, {})
    assert not (root / upgrade.CONTROL_DIR).exists()


def test_quick_read_reuse_gets_new_identity_and_empty_history(root, tmp_path):
    item = add(root)
    (item / 'progress/001-复用.md').write_text('仅获准复用这一条方法')
    finish(root)
    before = store.configure(root, mode='on', authorize=True, retention='rotate')
    package = exported(root, tmp_path / 'selected', items=['W-one'])
    root.rename(tmp_path / '离线空间')
    text = restore.inspect(package, store.ITEMS + 'W-one/progress/001-复用.md')['text']
    other = tmp_path / '新项目'
    scaffold_workflow.scaffold_project(other)
    target = add(other, 'W-new')
    (target / 'progress/001-新方法.md').write_text(text)
    assert store.policy(other)['id'] != before['id'] and not store.policy(other)['authorized']
    assert not snapshots.history(other) and not task_context.read_state(target).get('activity_records')
    assert not (other / store.ITEMS / 'W-one').exists()


def test_partial_incremental_retry_and_recover_pre_import_point(root, tmp_path, monkeypatch):
    original = add(root, 'W-existing')
    finish(root, 'W-existing')
    before = task_context.read_state(original)
    parent = add(root, 'W-parent')
    child = add(root, 'W-child', parent.name)
    package = exported(root, tmp_path / '增量', grants=FULL)
    child.rename(tmp_path / '子项离线')
    parent.rename(tmp_path / '父项离线')
    def apply():
        options = dict(items=['W-child', 'W-parent'], grants=FULL)
        plan = restore.incremental(package, root, **options)
        return restore.incremental(package, root, apply=plan['plan'], stopped=True, trust=True,
                                   retain=True, **options)
    rename = restore._rename_new
    def interrupt(source, target):
        if target == child:
            raise InterruptedError('模拟父项激活后中断')
        rename(source, target)
    with monkeypatch.context() as patch:
        patch.setattr(restore, '_rename_new', interrupt)
        with pytest.raises(InterruptedError):
            apply()
    assert parent.exists() and not child.exists()
    point, = Path(store.policy(root)['directory']).glob('protect-*.awpack')
    assert apply()['added'] == ['W-child']
    assert apply()['status'] == 'unchanged'
    assert task_context.read_state(child)['parent'] == 'W-parent'
    assert task_context.read_state(original) == before
    root.rename(tmp_path / '导入后另存')
    assert activate(point, root)['local'] == 'ready'
    assert task_context.read_state(original) == before and not parent.exists() and not child.exists()


@pytest.mark.parametrize('invalid', ['missing-rule', 'restricted-rule', 'unknown-capability'])
def test_unusable_source_cannot_rotate_away_good_snapshot(root, tmp_path, invalid):
    add(root)
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=FULL)
    snapshots.backup(root)
    previous = snapshots.history(root)
    rule = root / store.FLOW / '00-core/workflow.md'
    if invalid == 'missing-rule':
        rule.rename(tmp_path / '原工作流规则.md')
    elif invalid == 'restricted-rule':
        rule.write_text('研究材料，到期 2027-03-01 必须销毁')
    else:
        (root / store.FLOW / '.capabilities.json').write_text('{"enabled":["unknown"]}')
    with pytest.raises(ValueError):
        snapshots.backup(root)
    assert snapshots.history(root) == previous
    package = exported(root, tmp_path / '参考资料', grants=FULL)
    root.rename(tmp_path / '旧端离线')
    assert restore.restore(package, root)['status'] == 'blocked'
    assert activate(Path(previous[0]['path']), root)['local'] == 'ready'


def test_full_archive_includes_bug_records_and_reports_unrecognized_directories(root, tmp_path):
    add(root)
    records = root / store.FLOW / '30-records'
    bugs = records / 'fix-backlog'
    bugs.mkdir()
    (bugs / 'BUG-25.md').write_text('后续跟进已复现的显示错误')
    unknown = records / '其他资料'
    unknown.mkdir()
    (unknown / '日记.md').write_text('未授权内容')
    pack = exported(root, tmp_path / '备份', grants=FULL)
    details = restore.inspect(pack)
    assert not any('日记' in k for k in details['paths'])
    assert any('未识别' in reason for reason in details['report']['gaps'])
    root.rename(tmp_path / '离线')
    activate(pack, root)
    assert (bugs / 'BUG-25.md').read_text() == '后续跟进已复现的显示错误'
    assert not unknown.exists()


@pytest.mark.parametrize('problem', ['receipt', 'no-meta', 'wrong-body'])
def test_unfinished_or_invalid_publication_never_becomes_a_recovery_point(root, problem):
    add(root)
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=(*FULL, 'published'))
    snapshots.backup(root)
    previous = snapshots.history(root)
    pub = root / store.FLOW / '30-records/delivery/published'
    pub.mkdir(parents=True, exist_ok=True)
    if problem == 'receipt':
        (pub / ('.pending-' + 'a'*64)).write_text('{}')
    else:
        (pub / '访谈.md').write_text('未经核对的正文')
        if problem == 'wrong-body':
            (pub / '访谈.json').write_text(json.dumps(dict(artifact_id='访谈', artifact_type='report',
                audience='test', period='12', version=1, status='published', content_sha256='0'*64)))
    with pytest.raises(ValueError):
        snapshots.backup(root)
    assert snapshots.history(root) == previous


@pytest.mark.parametrize('cut', ['rename', 'owner', 'settings'])
def test_activation_interruption_preserves_unique_owner_and_allows_reauthorization(root, tmp_path, monkeypatch, cut):
    add(root)
    first = store.configure(root, mode='on', authorize=True, retention='keep', grants=FULL)
    package = exported(root, tmp_path / 'p', grants=FULL)
    root.rename(tmp_path / 'offline')
    rename, persist = restore._rename_new, store.persist
    def stop_after_rename(src, dst):
        rename(src, dst)
        if cut == 'rename':
            raise InterruptedError()
    def write(path, value):
        if root.exists() and (path.name == 'owner.json' if cut == 'owner' else path.name.startswith('space-')):
            raise OSError('暂时不可写')
        persist(path, value)
    with monkeypatch.context() as patch:
        patch.setattr(restore, '_rename_new', stop_after_rename)
        patch.setattr(store, 'persist', write)
        patch.setattr(restore, 'persist', write)
        if cut == 'rename':
            with pytest.raises(InterruptedError):
                activate(package, root)
        else:
            assert activate(package, root)['local'] == 'binding_pending'
    assert restore.restore(package, tmp_path / 'other')['status'] == 'blocked'
    assert not store.policy(root)['authorized']
    assert store.configure(root, revoke=True)['id'] == first['id']
    store.configure(root, mode='on', authorize=True, grants=FULL, retention='keep')
    assert snapshots.backup(root)['status'] == 'created'


@pytest.mark.parametrize('location', ['source', 'target'])
def test_partial_item_cannot_be_added_or_count_as_identical_parent(root, tmp_path, location):
    parent = add(root, 'W-A')
    child = add(root, 'W-B', 'W-A')
    if location == 'source':
        (child / 'progress/内部.md').write_text('本机 /Users/example/notes')
    package = exported(root, tmp_path / 'p')
    child.rename(tmp_path / 'offline')
    if location == 'target':
        (parent / 'progress/内部.md').write_text('另定 /Users/example/notes')
    plan = restore.incremental(package, root)
    assert 'W-B' in plan['incomplete']
    with pytest.raises(ValueError):
        restore.incremental(package, root, items=['W-B'])
    assert not child.exists()


@pytest.mark.parametrize('field', ['MAX_FILES', 'MAX_TOTAL_BYTES', 'MAX_HEADER_BYTES'])
def test_archive_size_limits_apply_before_preview_and_rotation(root, tmp_path, monkeypatch, field):
    add(root)
    store.configure(root, mode='on', authorize=True, retention='rotate')
    point = Path(snapshots.backup(root)['path'])
    before = point.read_bytes()
    (root / store.ITEMS / 'W-one/progress/new.md').write_text('变化')
    monkeypatch.setattr(workspace_archive, field, 2)
    with pytest.raises(ValueError, match='超限'):
        snapshots.export(root, tmp_path / 'too-big')
    assert task_context.backup_after_save(root)['reason'] == 'archive_limit'
    assert point.read_bytes() == before


def evidence(item, entries):
    import hashlib
    folder = item / 'evidence'
    folder.mkdir(exist_ok=True)
    lines = ['| 路径 | 用户授权 | 用途 | 保留至 | 敏感性 | SHA-256 |', '| --- ' * 6 + '|']
    for name, data in entries.items():
        (folder / name).write_bytes(data)
        lines.append(f'| {name} | 合成授权 | 复核 | 长期 | 已脱敏 | {hashlib.sha256(data).hexdigest()} |')
    (folder / 'README.md').write_text('\n'.join(lines) + '\n')
    return 'evidence:' + store.ITEMS + item.name + '/evidence/' + next(iter(entries))


def test_replaced_raw_file_needs_fresh_permission(root):
    item = add(root)
    grant = evidence(item, {'a.md': b'first'})
    def authorize():
        store.configure(root, mode='on', authorize=True, retention='rotate', grants=[grant])
    def latest():
        return workspace_archive.read_archive(Path(snapshots.backup(root)['path']))[0]
    authorize()
    path = grant[len('evidence:'):]
    assert latest()[path] == b'first'
    evidence(item, {'a.md': b'replaced'})
    assert path not in latest()
    authorize()
    assert latest()[path] == b'replaced'


def test_partial_manifest_comparison_and_original_bytes_after_import(root, tmp_path):
    parent = add(root, 'W-parent')
    child = add(root, 'W-child', 'W-parent')
    other = add(root, 'W-other')
    package = exported(root, tmp_path / 'full')
    child.rename(tmp_path / 'old-child')
    other.rename(tmp_path / 'old-other')
    grants = [evidence(parent, {'a.md': b'one', 'b.md': b'two'})]
    assert 'W-child' in restore.incremental(package, root)['incomplete']
    def apply(plan, grants):
        return restore.incremental(package, root, items=['W-other'], grants=grants, apply=plan,
                                   stopped=True, trust=True, retain=True)
    stale = restore.incremental(package, root, items=['W-other'])['plan']
    evidence(parent, {'a.md': b'one', 'b.md': b'changed'})
    with pytest.raises(ValueError):
        apply(stale, [])
    plan = restore.incremental(package, root, items=['W-other'], grants=grants)['plan']
    original = (parent / 'evidence/README.md').read_bytes()
    result = apply(plan, grants)
    assert result['added'] == ['W-other'] and (parent / 'evidence/README.md').read_bytes() == original
    files, meta = workspace_archive.read_archive(Path(result['protection']['path']))
    assert b'b.md' not in files[meta['report']['derived'][0]]


def test_inventory_is_local_and_missing_entry_does_not_signal_resume(root, tmp_path):
    add(root)
    (root / '未选的文件.md').write_text('仅盘点')
    path = exported(root, tmp_path / 'full', inventory=True)
    assert '未选的文件' not in str(restore.inspect(path))
    root.rename(tmp_path / 'offline')
    result = activate(path, root)
    assert result['local'] == result['context']['decision'] == 'entry_pending'


LIMITED = b'simulated-raw-950abc\n'


def limited_copy(root, item, expiry='2030-01-01'):
    grant = evidence(item, {'proof.txt': LIMITED})
    index = item / 'evidence/README.md'
    index.write_text(index.read_text().replace('长期', expiry))
    (root / store.FLOW / '00-core/preferences.md').write_bytes(b'# updated\n' + LIMITED)
    return grant


def verification(item):
    row = (item / 'evidence/README.md').read_text().splitlines()[-1]
    return 'verify-expiring:' + hashlib.sha256(row.encode()).hexdigest() + ':' + store.ITEMS + item.name + '/evidence/proof.txt'


def test_bug29_closeout_preserves_snapshot_then_backup_only(root):
    item = add(root)
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=FULL)
    previous = Path(snapshots.backup(root)['path'])
    original = previous.read_bytes()
    grant = limited_copy(root, item)
    result = finish(root)
    assert result['recorded'] and result['backup']['status'] == 'failed'
    assert result['backup']['reason'] == 'retention_unverified'
    assert '期限' in result['backup']['coverage']['next']
    assert len(snapshots.history(root)) == 1 and previous.read_bytes() == original
    store.configure(root, revoke=True)
    assert snapshots.backup(root)['status'] == 'unauthorized'
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=[*FULL, grant])
    with pytest.raises(snapshots.RetentionUnverified):
        snapshots.backup(root)
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=[*FULL, verification(item)])
    # 原文混在必需文件时无法生成完整快照。用户另行核对并移除混入正文后，仅补备份。
    with pytest.raises(ValueError, match='preferences.md'):
        snapshots.backup(root)
    (root / store.FLOW / '00-core/preferences.md').write_text('# 已核对')
    backup = snapshots.backup(root)
    files, _ = workspace_archive.read_archive(Path(backup['path']))
    assert all(LIMITED not in raw for raw in files.values())
    assert len(task_context.read_state(item)['activity_records']) == 1
    assert snapshots.backup(root)['status'] == 'unchanged'


@pytest.mark.parametrize('mode', ['backup', 'full', 'quick', 'other'])
def test_bug29_unread_manifest_stops_copy_without_open(root, tmp_path, monkeypatch, mode):
    import workspace_assets as assets
    item = add(root)
    add(root, 'W-other')
    limited_copy(root, item, '2020-01-01')
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=FULL)
    read = assets._read

    def guarded(root, name, *args, **kwargs):
        assert '/evidence/' not in name
        if mode == 'other':
            assert '/W-one/' not in name
        return read(root, name, *args, **kwargs)

    monkeypatch.setattr(assets, '_read', guarded)
    output = tmp_path / 'manual.awpack'
    if mode == 'backup':
        with pytest.raises(ValueError, match='期限'):
            snapshots.backup(root)
        assert not snapshots.history(root)
    else:
        (root / 'approved.md').write_bytes(b'# note\n' + LIMITED)
        items = {'quick': ['W-one'], 'other': ['W-other']}.get(mode)
        with pytest.raises(ValueError, match='期限'):
            exported(root, output, grants=FULL, items=items, external=['approved.md'])
        assert not output.exists()


def test_bug29_import_target_needs_its_own_retention_check(root, tmp_path):
    item = add(root)
    other = add(root, 'W-other')
    package = exported(root, tmp_path / 'full')
    other.rename(tmp_path / 'offline')
    grant = limited_copy(root, item)

    def apply(grants):
        options = dict(items=['W-other'], grants=grants)
        plan = restore.incremental(package, root, **options)
        return restore.incremental(package, root, **options, apply=plan['plan'], stopped=True, trust=True, retain=True)

    with pytest.raises(ValueError, match='期限'):
        apply([])
    assert not other.exists() and not list(store.storage(root).rglob('protect-*.awpack'))
    with pytest.raises(snapshots.RetentionUnverified):
        apply([grant])
    grant = verification(item)
    with pytest.raises(ValueError, match='preferences.md'):
        apply([grant])
    assert not other.exists()
    (root / store.FLOW / '00-core/preferences.md').write_text('# 已核对')
    result = apply([grant])
    files, _ = workspace_archive.read_archive(Path(result['protection']['path']))
    assert other.is_dir() and all(LIMITED not in raw for raw in files.values())


@pytest.mark.parametrize('damage', ['missing', 'invalid', 'unknown_size', 'mixed'])
def test_bug29_unverifiable_manifest_or_length(root, tmp_path, damage):
    item = add(root)
    grant = limited_copy(root, item)
    index = item / 'evidence/README.md'
    if damage == 'missing':
        index.rename(tmp_path / 'offline')
    elif damage == 'invalid':
        index.write_text('没有有效的清单')
    elif damage == 'unknown_size':
        index.with_name('proof.txt').rename(tmp_path / 'offline')
    else:
        grant = evidence(item, {'ok.md': b'public', 'proof.txt': LIMITED})
        index.write_text(index.read_text().replace('| proof.txt | 合成授权 | 复核 | 长期',
                                                   '| proof.txt | 合成授权 | 复核 | 2030-01-01'))
    with pytest.raises(ValueError, match='期限'):
        exported(root, tmp_path / 'blocked', grants=[grant])
    assert not (tmp_path / 'blocked').exists()


@pytest.mark.parametrize('section', ['documents', 'adopted'])
def test_bug29_embedded_baseline_requires_check_even_without_live_copy(root, tmp_path, section):
    import document_baseline
    item = add(root)
    grant = limited_copy(root, item)
    (root / store.FLOW / '00-core/preferences.md').write_text('# 已核对')
    baseline = root / document_baseline.BASELINE_FILE
    text = '# 旧版\n' + LIMITED.decode()
    data = {'schema_version': 2, 'documents': {}}
    if section == 'documents':
        data['documents']['AGENTS.md'] = document_baseline._entry('AGENTS.md', 'AGENTS.md', '根入口', text)
    else:
        data['adopted'] = {'workflow-upgrade': text}
    baseline.write_text(json.dumps(data))
    output = tmp_path / 'manual'
    with pytest.raises(ValueError, match='期限'):
        exported(root, output, grants=FULL)
    assert not output.exists()
    with pytest.raises(snapshots.RetentionUnverified):
        exported(root, output, grants=[*FULL, grant])
    exported(root, output, grants=[*FULL, verification(item)])
    files, meta = workspace_archive.read_archive(output)
    assert document_baseline.BASELINE_FILE not in files
    assert any('原件副本' in gap for gap in meta['report']['restricted_gaps'])
    assert baseline.read_text() == json.dumps(data)


def test_bug29_changed_after_preview_and_cli_retry(root, tmp_path, capsys):
    item = add(root)
    store.configure(root, mode='on', authorize=True, retention='keep')
    output = tmp_path / 'manual'
    plan = snapshots.export(root, output)
    limited_copy(root, item)
    with pytest.raises(ValueError, match='期限'):
        snapshots.export(root, output, apply=plan['plan'], stopped=True, retain=True)
    assert not output.exists()
    capsys.readouterr()
    assert workspace.main(['backup', str(root)]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error['reason'] == 'retention_unverified' and '期限' in error['message']
    assert 'proof.txt' not in str(error) and '950abc' not in str(error)


def test_bug29_unreadable_evidence_appears_during_publication(root, tmp_path, monkeypatch):
    item = add(root)
    # 预览时没有清单，普通文档中的合成正文尚未标为限期。
    (root / store.FLOW / '00-core/preferences.md').write_bytes(LIMITED)
    original = workspace_archive.write_archive

    def add_manifest(*args, **kwargs):
        original(*args, **kwargs)
        evidence(item, {'proof.txt': LIMITED})
        index = item / 'evidence/README.md'
        index.write_text(index.read_text().replace('长期', '2030-01-01'))

    monkeypatch.setattr(workspace_archive, 'write_archive', add_manifest)
    with pytest.raises(ValueError, match='变化'):
        exported(root, tmp_path / 'manual')
    assert not (tmp_path / 'manual').exists() and not list(tmp_path.glob('.aw-pack-*'))


@pytest.mark.parametrize('mode', ['backup', 'full', 'quick', 'closeout', 'incremental'])
def test_bug31_changed_original_never_publishes_old_copy(root, tmp_path, mode):
    item = add(root)
    other = add(root, 'W-other')
    package = exported(root, tmp_path / 'source')
    if mode == 'incremental':
        other.rename(tmp_path / 'offline')
    grant = limited_copy(root, item)
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=[*FULL, grant])
    (item / 'evidence/proof.txt').write_bytes(LIMITED + b'extra')
    if mode == 'closeout':
        result = finish(root, 'W-other')
        assert result['recorded'] and result['backup']['reason'] == 'retention_unverified'
        assert len(task_context.read_state(other)['activity_records']) == 1
    else:
        with pytest.raises(snapshots.RetentionUnverified):
            if mode == 'backup':
                snapshots.backup(root)
            elif mode == 'incremental':
                options = dict(items=['W-other'], grants=[grant])
                plan = restore.incremental(package, root, **options)
                restore.incremental(package, root, **options, apply=plan['plan'], stopped=True, trust=True, retain=True)
            else:
                exported(root, tmp_path / 'out', grants=[grant], items=['W-one'] if mode == 'quick' else None)
    assert not (tmp_path / 'out').exists() and not snapshots.history(root)
    assert not list(store.storage(root).rglob('protect-*.awpack'))
    if mode == 'incremental':
        assert not other.exists()


@pytest.mark.parametrize('damage', ['append', 'shorten', 'equal', 'wrong-digest', 'expired', 'changed-row', 'long', 'link'])
def test_bug31_verify_only_refuses_changes(root, tmp_path, monkeypatch, damage):
    import workspace_assets as assets
    item = add(root)
    limited_copy(root, item, '2000-01-01' if damage == 'expired' else '2099-01-01')
    index = item / 'evidence/README.md'
    proof = index.with_name('proof.txt')
    if damage == 'wrong-digest':
        index.write_text(index.read_text().replace(hashlib.sha256(LIMITED).hexdigest(), '0' * 64))
    grant = verification(item)
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=[*FULL, grant])
    if damage in ('append', 'shorten', 'equal'):
        changed = {'append': LIMITED + b'more', 'shorten': LIMITED[:-2], 'equal': b'!' + LIMITED[1:]}[damage]
        proof.write_bytes(changed)
        (root / store.FLOW / '30-records/copy.md').write_bytes(b'prefix\n' + changed)
    elif damage == 'changed-row':
        index.write_text(index.read_text().replace('复核', '更改用途'))
    elif damage == 'long':
        index.write_text(index.read_text().replace('2099-01-01', '长期'))
    elif damage == 'link':
        proof.rename(tmp_path / 'elsewhere')
        proof.symlink_to(tmp_path / 'elsewhere')
    read = assets._read

    def guard(base, name, *args):
        if damage in ('expired', 'changed-row', 'long'):
            assert not name.endswith('proof.txt')
        return read(base, name, *args)

    monkeypatch.setattr(assets, '_read', guard)
    with pytest.raises(snapshots.RetentionUnverified):
        snapshots.backup(root)
    with pytest.raises(snapshots.RetentionUnverified):
        exported(root, tmp_path / 'blocked', grants=[grant])
    assert not snapshots.history(root) and not (tmp_path / 'blocked').exists()


def test_bug31_stable_verify_only_omits_copy_and_authorization(root, tmp_path, monkeypatch):
    import workspace_assets as assets
    item = add(root)
    old = limited_copy(root, item)
    grant = verification(item)
    read = assets._read
    opened = []

    def watch(base, name, *args):
        if name.endswith('proof.txt'):
            opened.append(name)
        return read(base, name, *args)

    monkeypatch.setattr(assets, '_read', watch)
    with pytest.raises(snapshots.RetentionUnverified):
        exported(root, tmp_path / 'legacy', grants=[old])
    assert not opened
    with pytest.raises(ValueError, match='不能同时'):
        snapshots.export(root, tmp_path / 'mixed', grants=[old, grant])
    for scope in (None, ['W-one']):
        output = tmp_path / ('quick' if scope else 'full')
        exported(root, output, grants=[*FULL, grant], items=scope)
        files, meta = workspace_archive.read_archive(output)
        assert all(LIMITED not in raw for raw in files.values())
        assert grant not in str(meta) and 'proof.txt' not in str(meta)
        assert all('/evidence/' not in name for name in files)
    assert opened
    opened.clear()
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=[grant])
    store.configure(root, revoke=True)
    assert snapshots.backup(root)['status'] == 'unauthorized' and not opened


def test_bug31_change_during_publication(root, tmp_path, monkeypatch):
    item = add(root)
    limited_copy(root, item)
    write = workspace_archive.write_archive

    def change(*args, **kwargs):
        write(*args, **kwargs)
        (item / 'evidence/proof.txt').write_bytes(LIMITED + b'!')

    monkeypatch.setattr(workspace_archive, 'write_archive', change)
    with pytest.raises(ValueError, match='变化'):
        exported(root, tmp_path / 'out', grants=[verification(item)])
    assert not (tmp_path / 'out').exists() and not list(tmp_path.glob('.aw-pack-*'))


@pytest.mark.parametrize('legacy', [True, False])
def test_bug31_missing_directory_keeps_snapshot(root, tmp_path, legacy):
    item = add(root)
    old = limited_copy(root, item)
    grant = verification(item)
    pref = root / store.FLOW / '00-core/preferences.md'
    pref.write_text('# 已核实')
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=[*FULL, grant])
    first = Path(snapshots.backup(root)['path'])
    saved = first.read_bytes()
    if legacy:
        store.configure(root, mode='on', authorize=True, retention='rotate', grants=[*FULL, old])
    pref.write_bytes(b'# changed\n' + LIMITED)
    (item / 'evidence').rename(tmp_path / 'missing')
    with pytest.raises(snapshots.RetentionUnverified):
        snapshots.backup(root)
    assert first.read_bytes() == saved and len(snapshots.history(root)) == 1


def test_bug32_bad_publication_cannot_be_restored_or_rotated(tmp_path, monkeypatch):
    import delivery_context as delivery
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    root = tmp_path / '发布工作空间'
    scaffold_workflow.scaffold_project(root, capabilities=['delivery'])
    add(root)
    delivery.write_artifact(root, 'memo', 'weekly', '团队', '2026-W40', '汇总')
    delivery.approve_artifact(root, 'memo')
    path = delivery.publish_artifact(root, 'memo').with_suffix('.json')
    grants = [*FULL, 'published']
    store.configure(root, mode='on', authorize=True, retention='rotate', grants=grants)
    previous = Path(snapshots.backup(root)['path'])
    saved = previous.read_bytes()
    metadata = json.loads(path.read_bytes())
    del metadata['version']
    path.write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match='发布资料'):
        snapshots.backup(root)
    assert previous.read_bytes() == saved and len(snapshots.history(root)) == 1
    package = exported(root, tmp_path / 'manual', grants=grants)
    target = tmp_path / 'restored'
    plan = restore.restore(package, target)
    assert any('发布资料' in reason for reason in plan['blockers'])
    with pytest.raises(ValueError, match='发布资料'):
        restore.restore(package, target, apply=plan['plan'], stopped=True, trust=True)
    assert not target.exists()
