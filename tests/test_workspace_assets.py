"""V12/V17 只在临时目录生成真实工作流，所有文档及证据均为合成样本。"""
import hashlib
import json
import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import document_baseline
import scaffold_workflow
import task_context
import workspace_assets as assets

FLOW = '.agent-workflow'
RECORDS = FLOW + '/30-records'
ITEMS = RECORDS + '/work-items'
BASELINE = FLOW + '/.document-baseline.json'
AGENTS = ('agents-managed', 'agents-user')
ALL = (*AGENTS, 'baseline', 'published')
MANAGED = ('<!-- agent-workflow:managed:start id="workflow-upgrade" -->\r\n'
           '受管内容\r\n<!-- agent-workflow:managed:end id="workflow-upgrade" -->\r\n')


@pytest.fixture
def root(tmp_path, monkeypatch):
    home = tmp_path.resolve() / '独立用户'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(home / 'registry'))
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    yield home.parent / '临时 工作空间'
    assert not list(home.iterdir())


@pytest.fixture
def project(root):
    scaffold_workflow.scaffold_project(root)
    return root


def create(root, name='W-demo', parent=''):
    return task_context.create_work_item(root, name, '临时验证', '任务', parent)


def put(path, value='临时资料'):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(value if isinstance(value, bytes) else value.encode())
    return path


def state(item, **changes):
    payload = dict(task_context.read_state(item), **changes)
    put(item / '.state.json', json.dumps(payload))


def snapshot(root):
    return {p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, p.read_bytes())
            for p in root.rglob('*') if p.is_file()}


@pytest.mark.parametrize('profile', ['minimum', 'standard', 'advanced'])
def test_real_templates_with_and_without_descriptor_listing(root, profile, monkeypatch):
    scaffold_workflow.scaffold_project(root, profile=profile)
    create(root)
    before = snapshot(root)
    files, report = assets.collect(root, grants=ALL, inventory=True)
    assert not report['gaps'] and not report['blocked_items'] and not report['restricted']
    assert report['sizes'] == {k: len(v) for k, v in files.items()}
    assert all(before[k][1] == v for k, v in files.items())
    for key in ('AGENTS.md', BASELINE, FLOW + '/WORKFLOW_VERSION', FLOW + '/.capabilities.json',
                ITEMS + '/README.md', ITEMS + '/W-demo/.state.json', RECORDS + '/current-status.md'):
        assert key in files
    original = os.listdir

    def no_fd(path):
        if isinstance(path, int):
            raise TypeError('此平台不支持目录描述符')
        return original(path)

    monkeypatch.setattr(os, 'listdir', no_fd)
    assert assets.collect(root, grants=ALL, inventory=True) == (files, report)
    monkeypatch.setattr(assets.source, '_USE_FD', False)
    assert assets.collect(root, grants=ALL, inventory=True) == (files, report)
    assert snapshot(root) == before


def test_identity_local_files_and_drafts_never_leave(root, monkeypatch):
    scaffold_workflow.scaffold_project(root, profile='standard')
    item = create(root)
    baseline = assets.collect(root, grants=ALL)
    for path in ('.frontier-node.json', FLOW + '/.workspace-id.json', FLOW + '/.upgrade-transactions/a.md',
                 'src/main.py', '业务数据.csv', RECORDS + '/delivery/staging/草稿.md',
                 RECORDS + '/delivery/archive/旧稿.md', FLOW + '/00-core/cache/info.md'):
        put(root / path, '不在选择范围')
    put(item / '.state.json.lock')
    put(item / 'progress' / '草稿.tmp')
    before = snapshot(root)
    read = assets._read

    def guarded(root, name):
        assert name in baseline[0], name
        return read(root, name)

    monkeypatch.setattr(assets, '_read', guarded)
    files, report = assets.collect(root, grants=ALL)
    assert (files, report) == baseline
    assert snapshot(root) == before


@pytest.mark.parametrize('content,grants,included', [
    ('自写内容', ('agents-user',), True), ('自写内容', ('agents-managed',), False),
    (MANAGED, ('agents-managed',), True), (MANAGED, ('agents-user',), False),
    ('自写内容\n' + MANAGED, ('agents-managed',), False), (MANAGED + '用户尾注', ('agents-user',), False),
    (MANAGED + '用户尾注', AGENTS, True), ('```\n' + MANAGED + '```', AGENTS, False),
    (MANAGED + '保留至 2999-02-02', ALL, False),
])
def test_agents_whole_original_only(project, content, grants, included):
    original = put(project / 'AGENTS.md', content)
    files, report = assets.collect(project, grants=grants)
    assert ('AGENTS.md' in files) == included
    if included:
        assert files['AGENTS.md'] == original.read_bytes()
    assert not report['blocked_items']


def test_real_baseline_and_published_have_separate_grants(root):
    scaffold_workflow.scaffold_project(root, profile='standard')
    path = RECORDS + '/delivery/published/报告.md'
    put(root / path)
    for grants, expected in [((), set()), (AGENTS, {'AGENTS.md'}), (('baseline',), set()),
                             (('published',), {path}), (ALL, {path, 'AGENTS.md', BASELINE})]:
        files, report = assets.collect(root, grants=grants)
        assert {path, 'AGENTS.md', BASELINE}.intersection(files) == expected
        assert report['restricted'] == bool(report['restricted_gaps']) == (grants != ALL)
        assert set(report['restricted_gaps']) <= set(report['gaps'])


@pytest.mark.parametrize('content,grants,allowed', [
    ('原用户秘密', ('baseline', 'agents-managed'), False),
    ('保留至：2999-02-01', (*ALL, 'paths'), False), ('token=synthetic', (*ALL, 'paths'), False),
    ('资料 /Users/sample/research', ALL, False), ('资料 /Users/sample/research', (*ALL, 'paths'), True),
])
def test_embedded_baseline_uses_original_text_not_current_file(project, content, grants, allowed):
    payload = document_baseline.read_baseline(project)
    payload['documents']['AGENTS.md'] = document_baseline._entry('AGENTS.md', 'AGENTS.md', '根入口', content)
    put(project / BASELINE, json.dumps(payload).replace('/', r'\/'))
    put(project / 'AGENTS.md', MANAGED)
    files, report = assets.collect(project, grants=grants)
    assert ('AGENTS.md' in files) and (BASELINE in files) == allowed
    assert report['restricted'] != allowed
    assert content not in str(report)


def test_baseline_with_adopted_block_or_hidden_entries(project):
    payload = {'schema_version': 2, 'documents': {}, 'adopted': {'workflow-upgrade': '受管内容'}}
    put(project / BASELINE, json.dumps(payload))
    assert BASELINE not in assets.collect(project, grants=['baseline', 'agents-user'])[0]
    assert BASELINE in assets.collect(project, grants=['baseline', 'agents-managed'])[0]
    payload['adopted']['workflow-upgrade'] = '销毁日期 2099-12-23'
    put(project / BASELINE, json.dumps(payload))
    assert BASELINE not in assets.collect(project, grants=ALL)[0]
    payload.pop('adopted')
    payload['documents']['unknown'] = {'content': '隐藏资料'}
    put(project / BASELINE, json.dumps(payload))
    assert BASELINE not in assets.collect(project, grants=ALL)[0]


def test_quick_visits_only_selected_chain_and_omits_history(project, monkeypatch):
    grand = create(project, 'W-grand')
    parent = create(project, 'W-parent', grand.name)
    child = create(project, 'W-child', parent.name)
    other = create(project, 'W-other', parent.name)
    put(other / 'history.md', '不应带出')
    for name in ('progress-log.md', 'decision-log.md', 'adr/old.md', 'delivery/published/旧报告.md', 'current-status.md'):
        put(project / RECORDS / name, '不应带出')
    full, _ = assets.collect(project, grants=ALL)
    assert ITEMS + '/W-other/history.md' in full and RECORDS + '/progress-log.md' in full
    read = assets._read

    def guarded(root, name):
        assert 'W-other' not in name
        assert not name.startswith(RECORDS + '/') or name.startswith(ITEMS + '/')
        return read(root, name)

    monkeypatch.setattr(assets, '_read', guarded)
    files, report = assets.collect(project, items=[child.name], grants=ALL)
    for item in [child, parent, grand]:
        assert ITEMS + '/' + item.name + '/.state.json' in files
    assert '不应带出'.encode() not in b''.join(files.values())
    assert report['gaps'] and not report['restricted'] and not report['blocked_items']


@pytest.mark.parametrize('selection', [[], ['../W-a'], 'W-a', [''], [1]])
def test_invalid_selection_never_falls_back_to_full(project, selection):
    with pytest.raises(ValueError):
        assets.collect(project, items=selection)


@pytest.mark.parametrize('damage', ['cycle', 'missing_doc', 'missing_state', 'missing_parent', 'unsafe_parent'])
def test_only_affected_items_blocked(project, damage):
    parent = create(project, 'W-parent')
    child = create(project, 'W-child', parent.name)
    create(project, 'W-independent')
    if damage == 'cycle':
        state(parent, parent=child.name)
    elif damage == 'missing_doc':
        (parent / 'work-item.md').unlink()
    elif damage == 'missing_state':
        (parent / '.state.json').unlink()
    else:
        state(parent, parent='W-lost' if damage == 'missing_parent' else '../W-lost')
    _, report = assets.collect(project, grants=ALL)
    assert {'W-parent', 'W-child'} <= set(report['blocked_items'])
    assert 'W-independent' not in report['blocked_items']
    assert report['gaps'] and not report['restricted']


def manifest(item, entries):
    lines = ['| 路径 | 用户授权 | 用途 | 保留至 | 敏感性 | SHA-256 |',
             '| --- | --- | --- | --- | --- | --- |']
    for name, expiry, raw in entries:
        put(item / 'evidence' / name, raw)
        lines.append(f'| {name} | 合成会话确认 | 核查 | {expiry} | 已脱敏 | {hashlib.sha256(raw).hexdigest()} |')
    return put(item / 'evidence/README.md', '\n'.join(lines) + '\n')


def test_evidence_scoped_authorization_excludes_hard_deadlines_before_open(project, monkeypatch):
    item = create(project)
    manifest(item, [('log/a.log', '长期', b'authorized'), ('not-selected.log', '长期', b'private-sample'),
                    ('past.log', '2001-01-01', b'past-sample'), ('later.log', '2999-01-01', b'future-sample')])
    folder = ITEMS + '/W-demo/evidence/'
    grants = ['evidence:' + folder + name for name in ('log/a.log', 'past.log', 'later.log')]
    read = assets._read

    def guarded(root, name):
        if name.startswith(folder):
            assert name in (folder + 'README.md', folder + 'log/a.log')
        return read(root, name)

    monkeypatch.setattr(assets, '_read', guarded)
    assert not any(k.startswith(folder) for k in assets.collect(project)[0])
    files, report = assets.collect(project, grants=[*ALL, *grants, 'paths'])
    assert files[folder + 'log/a.log'] == b'authorized'
    assert not report['blocked_items'] and report['restricted']
    assert any('期限' in reason for reason in report['restricted_gaps'])
    assert b'not-selected' not in files[folder + 'README.md']
    assert b'2999-01-01' not in files[folder + 'README.md']
    assert not any(n in str(report) for n in ('past.log', 'later.log', 'not-selected.log'))
    restored = project.parent / '合成还原'
    for path, data in files.items():
        put(restored / path, data)
    assert assets.collect(restored, grants=[*ALL, *grants])[0] == files


@pytest.mark.parametrize('problem', ['none', 'duplicate', 'wrong_hash', 'missing', 'placeholder', 'secret', 'expired'])
def test_manifest_and_attachment_do_not_block_unrelated_activity(project, problem):
    item = create(project)
    raw = b'password=synthetic' if problem == 'secret' else b'log'
    index = manifest(item, [('trace.log', '2031-01-11' if problem == 'expired' else '长期', raw)])
    if problem == 'duplicate':
        put(index, index.read_text() * 2)
    elif problem == 'wrong_hash':
        put(index.parent / 'trace.log', '改动')
    elif problem == 'missing':
        index.unlink()
    elif problem == 'placeholder':
        put(index, index.read_text().replace('合成会话确认', '待补充'))
    path = ITEMS + '/W-demo/evidence/trace.log'
    files, report = assets.collect(project, grants=[*ALL, 'evidence:' + path])
    assert not report['blocked_items']
    if problem == 'none':
        assert files[path] == raw and files[ITEMS + '/W-demo/evidence/README.md'] == index.read_bytes()
        assert not report['gaps']
    else:
        assert path not in files and report['restricted']


@pytest.mark.parametrize('text,paths_allowed', [
    ('python task_context.py /path/to/project /home/anon/key', True),
    ('/path/to/project/my-client', True), (r'来源 C:\Users\demo\note.txt', True),
    ('确认 /Users/sample/private', True), ('/tmp/demo', True),
    ('https://alice:synthetic@example.test/x', False), ('API_KEY = abc', False),
    ('Authorization: Bearer synthetic', False), ('保留至 2001-01-01', False),
    ('资料归档 2999-01-01 前销毁', False), ('{"expires_at":"2099-12-02"}', False),
])
def test_sensitive_data_never_in_report_and_paths_grant_is_narrow(project, text, paths_allowed):
    path = FLOW + '/00-core/说明.md'
    put(project / path, text)
    files, report = assets.collect(project, grants=ALL)
    assert path not in files and report['restricted'] and text not in str(report)
    assert (path in assets.collect(project, grants=[*ALL, 'paths'])[0]) == paths_allowed


def test_normal_links_and_relative_paths_do_not_require_paths_grant(project):
    doc = FLOW + '/00-core/说明.md'
    put(project / doc, '见 https://example.test/a/b ，参考 [链接](../docs/intro.md)。')
    assert doc in assets.collect(project, grants=ALL)[0]


def test_external_opt_in_cannot_override_scope_or_follow_links(project, monkeypatch):
    good = '资料/已选报告.txt'
    put(project / good)
    put(project / '资料/其他报告.txt', '无关')
    put(project / '资料/含路径.md', '/Users/sample/report')
    outside = put(project.parent / 'outside.md')
    (project / 'soft').symlink_to(outside)
    (project / 'alias').symlink_to(outside.parent, target_is_directory=True)
    os.link(outside, project / 'hard')
    os.mkfifo(project / 'pipe')
    put(project / '另一空间/.agent-workflow/README.md')
    put(project / '另一空间/其他报告.md')
    put(project / '.env')
    put(project / '.git/config')
    put(project / FLOW / '.workspace-id.json')
    rejected = ('../outside.md', str(outside), 'soft', 'hard', 'pipe', 'alias/outside.md', '资料/',
                '另一空间/其他报告.md', 'AGENTS.md', BASELINE, '.env', '.git/config', FLOW + '/.workspace-id.json',
                '资料//已选报告.txt', './资料/已选报告.txt', '资料/../资料/已选报告.txt', r'..\outside.md')
    read = assets._read

    def guarded(root, name):
        assert name not in rejected and name != '资料/其他报告.txt'
        return read(root, name)

    monkeypatch.setattr(assets, '_read', guarded)
    base, _ = assets.collect(project, inventory=True)
    assert good not in base
    files, report = assets.collect(project, external=[*rejected, good, '资料/含路径.md'])
    assert files == dict(base, **{good: (project / good).read_bytes()})
    assert report['restricted'] and not report['blocked_items'] and 'outside' not in str(report)


@pytest.mark.parametrize('damage', ['none', 'hash', 'out_of_bounds', 'unapproved', 'unsafe', 'missing', 'mixed'])
def test_activity_refs_verify_original_bytes_and_do_not_open_unselected(project, damage):
    parent = create(project, 'W-parent')
    create(project, 'W-child', parent.name)
    other = create(project, 'W-unselected')
    raw = b'context\r\noriginal\r\n'
    path = put(parent / 'progress/test.md', raw + b'append\n')
    if damage == 'unapproved':
        path = put(other / 'progress/test.md', raw)
    if damage == 'mixed':
        put(path, raw + b'password=synthetic')
    ref = dict(path=path.relative_to(project).as_posix(), line_start=2, line_end=2, hash_scope='lines',
               sha256=hashlib.sha256(b'original\r\n').hexdigest())
    if damage == 'hash':
        ref['hash_scope'] = 'file'
    elif damage == 'out_of_bounds':
        ref['line_end'] = 5
    elif damage == 'unsafe':
        ref['path'] = '../outside.md'
    elif damage == 'missing':
        path.unlink()
    state(parent, activity_records=[dict(id='activity', date='2026-12-23', summary='合成验证', status='completed',
                                         evidence_refs=[ref])])
    files, report = assets.collect(project, grants=ALL, items=['W-child'])
    assert not any('W-unselected' in k for k in files)
    if damage == 'none':
        assert files[ref['path']] == raw + b'append\n' and not report['blocked_items']
    else:
        assert report['blocked_items'] == ['W-child', 'W-parent']
    if damage == 'mixed':
        assert ref['path'] not in files and report['restricted']


def test_missing_entry_does_not_raise_restriction_flag(project):
    (project / 'AGENTS.md').unlink()
    (project / BASELINE).unlink()
    _, report = assets.collect(project)
    assert report['gaps'] and not report['restricted'] and not report['restricted_gaps']


@pytest.mark.parametrize('old_json', [False, True])
def test_quick_shared_dependency_requires_whole_original(project, old_json):
    item = create(project)
    path = RECORDS + ('/archive.json' if old_json else '/validation-log.md')
    data = b'{"ok":true}\r\n' if old_json else b'answer\r\n'
    put(project / path, data)
    ref = dict(path=path, line_start=1, line_end=1, hash_scope='lines', sha256=hashlib.sha256(data).hexdigest())
    state(item, activity_records=[dict(id='record', date='2026-12-23', summary='验证', status='completed',
                                       evidence_refs=[ref])])
    files, report = assets.collect(project, items=[item.name], grants=ALL)
    assert files[path] == data and not report['blocked_items']
    more = data + (b'\n' if old_json else b'unrelated history\n')
    put(project / path, more)
    files, report = assets.collect(project, items=[item.name], grants=ALL)
    assert path not in files and report['blocked_items'] == [item.name]
    assert not report['restricted']
    full, report = assets.collect(project, grants=ALL)
    assert full[path] == more and not report['blocked_items']


def test_quick_omits_cross_item_index_and_mixed_agent_notes(project):
    item = create(project)
    create(project, 'W-old')
    put(project / 'AGENTS.md', '历史决策 W-old 不随本项对外')
    put(project / ITEMS / 'README.md', '[结论](W-old/validation-log.md)')
    files, report = assets.collect(project, items=[item.name], grants=ALL)
    assert not any(b'W-old' in content for content in files.values())
    assert report['gaps'] and not report['blocked_items'] and not report['restricted']


def test_evidence_copy_must_be_authorized_even_with_paths(project):
    item = create(project)
    raw = b'sample'
    index = manifest(item, [('sample.md', '长期', raw)])
    path = index.with_name('sample.md').relative_to(project).as_posix()
    for token in ('evidence:sample.md', 'evidence:' + path.replace('sample.md', '*'),
                  'evidence:' + path.replace('sample.md', 'other/../sample.md')):
        files, report = assets.collect(project, grants=[*ALL, 'paths', token])
        assert path not in files and report['restricted'] and not report['blocked_items']


def test_global_deadline_overrides_individual_long_term_row(project, monkeypatch):
    item = create(project)
    index = manifest(item, [('sample.log', '长期', b'withheld')])
    put(index, '整批资料必须于 2099-10-01 前销毁\n' + index.read_text())
    path = ITEMS + '/W-demo/evidence/sample.log'
    read = assets._read

    def guarded(root, name):
        assert name != path
        return read(root, name)

    monkeypatch.setattr(assets, '_read', guarded)
    files, report = assets.collect(project, grants=[*ALL, 'paths', 'evidence:' + path])
    assert path not in files and not report['blocked_items']
    assert any('期限' in reason for reason in report['restricted_gaps'])


@pytest.mark.parametrize('deadline', ['保留至：\n2026-01-01', '保留至：\n2999-01-01', '保存至 2026.12.01',
                                     '请于 2026-12-01 12:00 前销毁', '保留至：\r\n2030年1月1日'])
def test_multiline_and_dated_deadlines_apply_to_documents_and_manifest(project, deadline):
    item = create(project)
    index = manifest(item, [('one.txt', '长期', b'example')])
    put(index, deadline + '\n' + index.read_text())
    put(project / RECORDS / 'source.md', deadline)
    path = ITEMS + '/W-demo/evidence/one.txt'
    grants = [*ALL, 'paths', 'evidence:' + path]
    files, report = assets.collect(project, grants=grants)
    assert path not in files and RECORDS + '/source.md' not in files
    with pytest.raises(ValueError, match='期限'):
        assets.check_protection_deadline(json.dumps({'text': deadline}).encode(), 'file.json')


def test_declared_expiring_evidence_is_withheld_in_copies_without_opening_it(project, monkeypatch):
    data = b'# one\ntest contents\n'
    item = create(project)
    manifest(item, [('one.txt', '2026-01-01', data)])
    path = ITEMS + '/W-demo/evidence/one.txt'
    put(project / RECORDS / 'copy.md', data)
    put(project / RECORDS / 'mixed.md', b'prefix\n' + data + b'tail')
    read = assets._read
    def guarded(root, name):
        assert name != path
        return read(root, name)
    monkeypatch.setattr(assets, '_read', guarded)
    files, report = assets.collect(project, grants=[*ALL, 'paths', 'evidence:' + path])
    assert not any(data in raw for raw in files.values()) and report['restricted']
