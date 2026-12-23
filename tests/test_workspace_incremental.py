"""V13：内存中的两个隔离工作空间。真实模板和收口写入器，禁止访问用户项目。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'agent-workflow/scripts'))
from workspace_incremental import compare, selected_files, validate_records
import task_context
from experiments.frontier import activity_closeout, node_workflow


BASE = '.agent-workflow/30-records/work-items/'
SHARED = '.agent-workflow/30-records/validation-log.md'
WHEN = '2026-12-23T10:00:00+08:00'
A, B, C, D = ('W-A', 'W-B', 'W-C', 'W-D')
PROOF = 'progress/001-验证.md'


def path(item, name='.state.json'):
    return BASE + item + '/' + name


def encoded(value):
    return json.dumps(value, ensure_ascii=False).encode()


def item_files(item=A, parent=None, result='验收完成'):
    root = Path('/隔离样本/旧设备')  # 只用于构造相对路径，无须真实目录。
    files = {}
    for template in task_context.TEMPLATE_ROOT.rglob('*.md'):
        name = template.relative_to(task_context.TEMPLATE_ROOT).as_posix()
        body = template.read_text(encoding='utf-8')
        for field, value in [('ID', item), ('PARENT', parent or '无'), ('TYPE', '验证'), ('TITLE', '试用')]:
            body = body.replace('{{WORK_ITEM_' + field + '}}', value)
        files[path(item, name)] = body.encode()
    state = dict(id=item, parent=parent, title='试用', type='验证', created_at=WHEN,
                 updated_at=WHEN, status='in_progress', completed_at=None, blocked_reason=None)
    proof = path(item, PROOF)
    files[proof] = ('# 验证\r\n' + result + '\r\n').encode()
    operation = activity_closeout.LocalActivity(root, item, item, WHEN[:10], result, 'completed', 'completed', None)
    files[path(item)] = operation.prepare(root / proof, files[proof], encoded(state), WHEN)
    return files


def edit(files, item=A, **fields):
    state = json.loads(files[path(item)])
    state.update(fields)
    files[path(item)] = encoded(state)


def activity(files, item=A):
    return json.loads(files[path(item)])['activity_records'][0]


def reference(files, **fields):
    row = activity(files)
    row['evidence_refs'][0].update(fields)
    edit(files, activity_records=[row])


def count(files):
    total = 0
    for name, raw in files.items():
        if not name.endswith('/.state.json'):
            continue
        state = json.loads(raw)
        rows = node_workflow.activity_records(state, state['id'], {'source': {}})
        for row in rows:
            for ref in row['evidence_refs']:
                assert node_workflow.evidence_digest(files[ref['path']], ref['line_start'], ref['line_end'],
                                                     ref.get('hash_scope', 'file')) == ref['sha256']
        total += len(rows)
    return total


def test_v13_only_a_added_conflicting_versions_preserved_and_retry_counts_once():
    a, b, d = item_files(A), item_files(B), item_files(D)
    old, new = item_files(C, result='已验证第一批'), item_files(C, result='第二批重新验证')
    old[path(C, '旧方案.md')] = b'old'
    new[path(C, '新方案.md')] = b'new'
    source = {**old, **b, **a, 'AGENTS.md': b'private', 'src/main.py': b'external'}
    target = {**new, **d, **b, 'AGENTS.md': b'local'}
    before = source.copy(), target.copy()
    assert validate_records(source) == validate_records(target) == {}
    assert compare(source, target) == {
        'available': [A], 'identical': [B], 'conflicts': [C], 'target_only': [D], 'incomplete': [],
        'differences': {C: sorted([path(C), path(C, PROOF), path(C, '旧方案.md'), path(C, '新方案.md')])},
    }
    with pytest.raises(ValueError, match='冲突'):
        selected_files(source, target, (), [A, C])
    delta = selected_files(source, target, (), [B, A])
    assert delta == a and not delta.keys() & target.keys()
    assert (source, target) == before
    restored = {**target, **delta}
    assert validate_records(restored) == {}
    assert count(target) == 3 and count(restored) == 4
    assert compare(source, restored)['identical'] == [A, B]
    assert selected_files(source, restored, (), [A]) == {}
    assert count(restored) == 4
    assert all(restored[name] == raw for name, raw in target.items())


def test_missing_evidence_blocked_items_and_interrupted_copy_are_not_available():
    a, b = item_files(), item_files(B)
    lost = a.copy()
    del lost[path(A, PROOF)]
    assert '缺少证据' in str(validate_records(lost)[A])
    assert compare({**lost, **b}, {})['incomplete'] == [A]
    assert selected_files({**lost, **b}, {}, (), [B]) == b
    assert compare({**a, **b}, {}, [B, A])['incomplete'] == [A, B]
    partial = {path(A): a[path(A)]}
    assert compare(a, partial)['conflicts'] == [A]
    for source, target, blocked, selected in [(lost, {}, (), A), (a, partial, (), A), (a, {}, [A], A),
                                               (a, a, [A], A), (a, b, (), B), (a, {}, (), '../W-A')]:
        with pytest.raises(ValueError):
            selected_files(source, target, blocked, [selected])


def test_line_evidence_preserves_crlf_and_full_original_with_only_necessary_dependencies():
    a = item_files()
    proof = a.pop(path(A, PROOF))
    a[SHARED] = proof + b'appended\n'
    reference(a, path=SHARED, hash_scope='lines', line_start=2,
              sha256=sha256('验收完成\r\n'.encode()).hexdigest())
    source = {**a, '.agent-workflow/30-records/decision-log.md': b'not referenced'}
    assert validate_records(source) == {} and count(source) == 1
    assert selected_files(source, {}, (), [A]) == a
    assert selected_files(source, {SHARED: a[SHARED]}, (), [A]) == {k: v for k, v in a.items() if k != SHARED}
    for raw in (a[SHARED].replace(b'\r\n', b'\n'), b'new\n' + a[SHARED], b'\xff'):
        assert A in validate_records({**source, SHARED: raw})
    # 即便引用行相同，目标另有进展也不能覆盖或截断。
    changed = {SHARED: proof + b'new progress\n'}
    assert compare(source, changed)['differences'] == {A: [SHARED]}
    with pytest.raises(ValueError):
        selected_files(source, changed, (), [A])


def test_old_file_digest_json_and_unknown_dates_stay_unchanged():
    a = item_files()
    old = '.agent-workflow/30-records/old.json'
    a[old] = b'{"old":1}\n'
    reference(a, path=old, line_end=1, sha256=sha256(a[old]).hexdigest())
    edit(a, created_at=None, completed_at=None, completed_at_unknown=True)
    assert selected_files(a, {}, (), [A]) == a
    assert A in validate_records({**a, old: a[old] + b'\n'})
    state = json.loads(a[path(A)])
    del state['activity_records']
    a[path(A)] = encoded(state)
    assert validate_records(a) == {}
    assert old not in selected_files(a, {}, (), [A])


def test_parent_chain_requires_explicit_selection_or_identical_target():
    a, b, c = item_files(A, B), item_files(B, C), item_files(C)
    source = {**c, **b, **a}
    assert compare(source, {})['available'] == [A, B, C]
    assert selected_files(source, {}, (), [C, A, B]) == source
    assert selected_files(source, {**c, **b}, (), [A]) == a
    assert selected_files(source, c, (), [A, B]) == {**a, **b}
    assert selected_files(source, {}, (), [C]) == c
    for selection in ([A], [A, C], [A, B]):
        with pytest.raises(ValueError, match='父项'):
            selected_files(source, {}, (), selection)
    conflict = {**c, path(C, 'current-status.md'): b'updated'}
    preview = compare(source, conflict)
    assert preview['conflicts'] == [C] and preview['incomplete'] == [A, B]
    assert compare(source, {}, [C])['incomplete'] == [A, B, C]
    with pytest.raises(ValueError, match='父项'):
        selected_files(source, conflict, (), [A, B])
    assert set(validate_records({**a, **b})) == {A, B}
    edit(source, C, parent=B)
    assert set(validate_records(source)) == {A, B, C}


def test_identical_bytes_without_target_parent_do_not_satisfy_a_new_child():
    a, b, c = item_files(A, B), item_files(B, C), item_files(C)
    source = {**a, **b, **c}
    assert not compare(source, b)['identical']
    with pytest.raises(ValueError):
        selected_files(source, b, (), [A])


def test_cross_item_reference_cannot_pull_in_an_unselected_task_or_merge_into_one():
    a, b = item_files(), item_files(B)
    reference(a, path=path(B, PROOF))
    source = {**a, **b}
    with pytest.raises(ValueError):
        selected_files(source, {}, (), [A])
    assert selected_files(source, {}, (), [A, B]) == source
    assert selected_files(source, b, (), [A]) == a
    with pytest.raises(ValueError):
        selected_files(source, {**b, path(B, 'work-item.md'): b'updated'}, (), [A])
    assert compare(source, {}, [B])['incomplete'] == [A, B]


@pytest.mark.parametrize('summary', ['验收完成', '另一份结论'])
def test_activity_id_reuse_within_and_across_items(summary):
    a, d = item_files(), item_files(D)
    row = activity(a)
    duplicate = dict(row, summary=summary)
    invalid = a.copy()
    edit(invalid, activity_records=[row, duplicate])
    assert '重复' in str(validate_records(invalid)[A])
    edit(d, D, activity_records=[dict(activity(d, D), id=row['id'], summary=summary)])
    assert set(validate_records({**a, **d})) == {A, D}
    assert compare(a, d)['incomplete'] == [A]
    for source, target in [(invalid, {}), ({**a, **d}, {}), (a, d)]:
        with pytest.raises(ValueError, match='重复'):
            selected_files(source, target, (), [A])


@pytest.mark.parametrize('fields', [
    {'line_start': True}, {'line_end': False}, {'line_end': 3}, {'line_start': 0}, {'line_start': 2, 'line_end': 1},
    {'hash_scope': 'section'}, {'hash_scope': []}, {'sha256': '0' * 64}, {'sha256': 42},
    {'path': None}, {'path': '../root.md'}, {'path': '/tmp/input.md'}, {'path': 'external.md'},
    {'path': '.agent-workflow/a/../b.md'}, {'path': '.agent-workflow/.document-baseline.json'},
    {'path': path(B)}, {'path': path(A, 'evidence/data.md')}, {'path': path(A, 'progress//001-验证.md')},
])
def test_bad_reference_is_a_gap_even_with_matching_bytes(fields):
    a = item_files()
    candidate = fields.get('path')
    if candidate in ('external.md', '.agent-workflow/.document-baseline.json', path(A, 'evidence/data.md')):
        a[candidate] = a[path(A, PROOF)]
    reference(a, **fields)
    assert '证据' in str(validate_records(a)[A])
    assert compare(a, {})['incomplete'] == [A]
    with pytest.raises(ValueError):
        selected_files(a, {}, (), [A])


@pytest.mark.parametrize('fields', [
    {'status': 'done'}, {'status': 'blocked', 'completed_at': None, 'blocked_reason': []},
    {'completed_at': None, 'completed_at_unknown': 'false'}, {'id': D}, {'parent': A}, {'parent': '../W-B'},
    {'updated_at': '将来'}, {'type': ''}, {'activity_records': {}}, {'activity_records': [None]},
])
def test_invalid_state(fields):
    a = item_files()
    edit(a, **fields)
    assert validate_records(a).keys() == {A}
    assert compare(a, {})['incomplete'] == [A]
    with pytest.raises(ValueError):
        selected_files(a, {}, (), [A])


@pytest.mark.parametrize('fields', [
    {'date': '2026-02-29'}, {'id': '  '}, {'summary': ''}, {'status': []}, {'evidence_refs': []},
    {'evidence_refs': [None]}, {'evidence_refs': 'not-list'},
])
def test_activity_structure(fields):
    a = item_files()
    edit(a, activity_records=[dict(activity(a), **fields)])
    assert validate_records(a).keys() == {A}


def test_all_records_and_all_evidence_are_checked():
    a = item_files()
    row = activity(a)
    proof = row['evidence_refs'][0]
    records = [dict(row, id=str(n)) for n in range(5)]
    for bad in (proof, dict(proof, path=SHARED)):
        records[0]['evidence_refs'] = [proof, bad]
        edit(a, activity_records=records)
        assert '活动 1' in str(validate_records(a)[A])


@pytest.mark.parametrize('name', ['README.md', 'work-item.md', 'current-status.md', '.state.json'])
def test_required_documents(name):
    a = item_files()
    del a[path(A, name)]
    assert name in str(validate_records(a)[A])


def test_malformed_json_pending_transaction_and_hidden_material():
    a = item_files()
    for raw in [b'{', b'\xff', b'[]', b'null', b'{"parent":null,' + a[path(A)][1:]]:
        assert A in validate_records({**a, path(A): raw})
    for name in ('.finalize-pending.json', '.state.json.lock', 'progress/log.txt', 'nested/.agent-workflow/x.md'):
        with pytest.raises(ValueError):
            selected_files({**a, path(A, name): b'x'}, {}, (), [A])


@pytest.mark.parametrize('bad_path', [
    '../other.md', '/absolute', 'C:\\test.md', path(A, 'progress/../escape.md'), path(A, 'progress//log.md'),
    path(A, 'progress/./log.md'), path(A, 'x\x00.md'), path(A, 'progress'), path(A, 'Readme.md'),
    path('W-a', 'extra.md'), path(A, 'ｅｘｔｒａ/．．/escape.md'),
])
def test_reject_ambiguous_or_escaping_file_maps(bad_path):
    a = item_files()
    with pytest.raises(ValueError):
        selected_files({**a, bad_path: b'out'}, {}, (), [A])
    with pytest.raises(ValueError):
        selected_files(a, {bad_path: b'out'}, (), [A])


def test_raw_evidence_keeps_manifest_and_bytes_together():
    a = item_files()
    raw = b'\xff\x00'
    body = ('| 路径 | 用户授权 | 用途 | 保留至 | 敏感性 | SHA-256 |\n'
            '| result.bin | 仅隔离合成测试 | 验证 | 长期 | 公开 | ' + sha256(raw).hexdigest() + ' |\n')
    manifest, payload = path(A, 'evidence/README.md'), path(A, 'evidence/result.bin')
    files = {**a, manifest: body.encode(), payload: raw}
    assert selected_files(files, {}, (), [A]) == files
    for broken in ({**a, manifest: body.encode()}, {**a, payload: raw}, {**files, payload: b'broken'},
                   {**files, manifest: body.replace('长期', '2000-01-01').encode()}):
        assert A in validate_records(broken)
        with pytest.raises(ValueError):
            selected_files(broken, {}, (), [A])


def test_partial_batch_retry_after_complete_parent_is_present():
    parent, child, other = item_files(B), item_files(A, B), item_files(D)
    source = {**child, **parent}
    first = selected_files(source, other, (), [A, B])
    # 模拟按完整目录发布，父项成功后中断。次轮必须重算目标，不能重放原清单。
    halfway = {**other, **{k: v for k, v in first.items() if k.startswith(BASE + B + '/')}}
    assert count(halfway) == 2
    assert selected_files(source, halfway, (), [A, B]) == child
    assert count({**halfway, **child}) == 3
    halfway[path(B, 'current-status.md')] = b'newer'
    with pytest.raises(ValueError):
        selected_files(source, halfway, (), [A, B])


def test_mixed_parent_and_proof_dependency_has_no_safe_first_item():
    a, b = item_files(A, B), item_files(B)
    row = activity(b, B)
    row['evidence_refs'][0]['path'] = path(A, PROOF)
    edit(b, B, activity_records=[row])
    source = {**a, **b}
    assert compare(source, {})['incomplete'] == [A, B]
    with pytest.raises(ValueError, match='环'):
        selected_files(source, {}, (), [A, B])


def test_invalid_lifecycle_cannot_hide_conflicting_activity_id():
    a, d = item_files(), item_files(D)
    edit(d, D, status='unknown', activity_records=[dict(activity(d, D), id=activity(a)['id'])])
    assert set(validate_records({**a, **d})) == {A, D}
    with pytest.raises(ValueError, match='重复'):
        selected_files(a, d, (), [A])


def test_real_reopen_preserves_activity_links_and_rejects_broken_history():
    a = item_files()
    state = json.loads(a[path(A)])
    task_context.transition(state, 'in_progress', '重试', WHEN)
    a[path(A)] = encoded(state)
    assert validate_records(a) == {}
    state['completion_history'][0]['activity_ids'] = ['missing']
    a[path(A)] = encoded(state)
    assert A in validate_records(a)


@pytest.mark.parametrize('name', ['src/tool.py', 'notes/evidence/sample.md', 'extra.md', 'cache/.state.json'])
def test_item_cannot_smuggle_unreadable_or_non_workflow_content(name):
    files = {**item_files(), path(A, name): b'\xff' if name == 'extra.md' else b'example'}
    with pytest.raises(ValueError):
        selected_files(files, {}, (), [A])


def test_state_must_be_writable_by_existing_state_writer():
    a = item_files()
    for value in (b'NaN', b'Infinity', b'"\\ud800"'):
        raw = b'{"extra":' + value + b',' + a[path(A)][1:]
        assert A in validate_records({**a, path(A): raw})
