"""PF-003：从公开检查、收口、活动写入和升级入口验收产物边界。"""
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import check_workflow
import finalize_context
import scaffold_workflow
import task_context
import upgrade_workflow
from experiments.frontier import activity_closeout, light_cli


def project(root):
    scaffold_workflow.scaffold_project(root)
    task_context.create_work_item(root, 'W-policy', '产物治理', '缺陷', '')
    return root / '.agent-workflow/30-records/work-items/W-policy'


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*')
            if p.is_file() and not p.is_symlink()}


def manifest(item, path='trace.log', authorization='用户在本次会话明确要求保存故障日志',
             expiry='2999-12-31', digest=None):
    folder = item / 'evidence'
    folder.mkdir(exist_ok=True)
    raw = folder / 'trace.log'
    raw.write_text('故障原始输出\n', encoding='utf-8')
    digest = digest or hashlib.sha256(raw.read_bytes()).hexdigest()
    (folder / 'README.md').write_text(
        '# 用户授权保留的原始证据\n\n'
        '| 路径 | 用户授权 | 用途 | 保留至 | 敏感性 | SHA-256 |\n'
        '| --- | --- | --- | --- | --- | --- |\n'
        f'| {path} | {authorization} | 复核故障 | {expiry} | 已脱敏 | {digest} |\n', encoding='utf-8')
    return raw


@pytest.mark.parametrize('name', ['trace.log', 'full-py38.json', 'result.txt', 'result.xml', 'probe.py', 'nested/raw.bin'])
def test_progress_raw_files_are_diagnosed_without_deleting_them(tmp_path, name):
    item = project(tmp_path)
    raw = item / 'progress' / name
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text('临时结果\n', encoding='utf-8')
    before = snapshot(tmp_path)
    issues = check_workflow.check_project(tmp_path)
    assert any(i.code == 'progress_artifact_forbidden' and i.path.endswith(name) for i in issues)
    check_workflow.fix_low_risk(tmp_path)
    assert snapshot(tmp_path) == before


def test_finalize_refuses_raw_files_before_any_write_even_on_retry(tmp_path):
    item = project(tmp_path)
    finalize_context.finalize(tmp_path, 'W-policy', '同一摘要')
    (item / 'progress/run.log').write_text('临时输出')
    before = snapshot(tmp_path)
    with pytest.raises(ValueError, match='产物'):
        finalize_context.finalize(tmp_path, 'W-policy', '同一摘要')
    assert snapshot(tmp_path) == before


def test_record_rejects_json_before_mutating_activity_state(tmp_path):
    item = project(tmp_path)
    raw = item / 'result.json'
    raw.write_text('{"ok": true}\n')
    before = snapshot(tmp_path)
    with pytest.raises(ValueError, match='Markdown'):
        light_cli.record(tmp_path, item.name, '2026-12-10', '结果', 'completed',
                         raw.relative_to(tmp_path).as_posix(), 1, 1)
    assert snapshot(tmp_path) == before


def test_valid_markdown_and_authorized_evidence_keep_existing_workflows(tmp_path):
    item = project(tmp_path)
    manifest(item)
    assert check_workflow.check_project(tmp_path) == []
    assert finalize_context.finalize(tmp_path, item.name, '合法收口')['recorded']
    note = item / 'validation-log.md'
    result = light_cli.record(tmp_path, item.name, '2026-12-10', '验证通过', 'completed',
                              note.relative_to(tmp_path).as_posix(), 1, 1)
    assert result['status'] == 'created'
    assert json.loads((item / '.state.json').read_text())['status'] == 'planned'


@pytest.mark.parametrize('case', ['missing', 'unlisted', 'blank', 'expired', 'invalid_date',
                                  'traversal', 'glob', 'hash', 'duplicate', 'stale_entry', 'symlink'])
def test_evidence_exceptions_require_exact_valid_authorization(tmp_path, case):
    item = project(tmp_path)
    raw = manifest(item, authorization='' if case == 'blank' else '用户明确要求保存，2026-12-10',
                   expiry='2000-01-01' if case == 'expired' else ('明天' if case == 'invalid_date' else '2999-12-31'),
                   path='../trace.log' if case == 'traversal' else ('*.log' if case == 'glob' else 'trace.log'),
                   digest='0' * 64 if case == 'hash' else None)
    index = item / 'evidence/README.md'
    if case == 'missing': index.unlink()
    if case == 'unlisted': (item / 'evidence/extra.json').write_text('{}')
    if case == 'duplicate': index.write_text(index.read_text() + index.read_text().splitlines()[-1] + '\n')
    if case == 'stale_entry': raw.unlink()
    if case == 'symlink':
        raw.unlink()
        raw.symlink_to(item / 'work-item.md')
    before = snapshot(tmp_path)
    assert any(i.code.startswith('evidence_') or i.code == 'unsafe_artifact_path'
               for i in check_workflow.check_project(tmp_path))
    with pytest.raises(ValueError, match='产物'):
        finalize_context.finalize(tmp_path, item.name, '不能收口')
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize('location', ['progress', 'evidence', 'item'])
def test_symbolic_link_directories_are_never_followed(tmp_path, location):
    item = project(tmp_path)
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'result.log').write_text('不可读取或清理')
    target = item if location == 'item' else item / location
    if target.exists(): target.rename(target.with_name(target.name + '-kept'))
    target.symlink_to(outside, target_is_directory=True)
    before = snapshot(outside)
    assert any(i.code == 'unsafe_artifact_path' for i in check_workflow.check_project(tmp_path))
    assert snapshot(outside) == before


def test_direct_activity_writer_cannot_bypass_progress_policy(tmp_path):
    item = project(tmp_path)
    (item / 'progress/raw.log').write_text('原始输出')
    relative = (item / 'work-item.md').relative_to(tmp_path).as_posix()
    ref = activity_closeout.evidence_ref(tmp_path, relative, 1, 1)
    payload = dict(id='policy', date='2026-12-10', summary='不得写入', status='completed', evidence_refs=[ref])
    before = snapshot(tmp_path)
    with pytest.raises(ValueError, match='产物'):
        activity_closeout.append_activity(tmp_path, item.name, payload)
    assert snapshot(tmp_path) == before


def test_v6_upgrade_preserves_raw_files_and_reports_governance_gap(tmp_path):
    item = project(tmp_path)
    version = tmp_path / '.agent-workflow/WORKFLOW_VERSION'
    version.write_text('6\n')
    raw = item / 'progress/old.json'
    raw.write_text('{"historical": true}')
    before = snapshot(tmp_path)
    plan = upgrade_workflow.build_upgrade_plan(tmp_path)
    assert plan['version_path'] == [6, 7]
    assert plan['artifact_issues'] and plan['can_apply']
    assert snapshot(tmp_path) == before
    result = upgrade_workflow.apply_safe_upgrade(tmp_path)
    assert result['applied'] and not result['runtime_ready']
    assert result['artifact_issues']
    assert raw.read_bytes() == before[str(raw.relative_to(tmp_path))]
    after = snapshot(tmp_path)
    upgrade_workflow.apply_safe_upgrade(tmp_path)
    assert snapshot(tmp_path) == after


@pytest.mark.parametrize('kind', ['empty', 'binary', 'fifo', 'file_link', 'manifest_link'])
def test_hidden_or_nonreadable_artifacts_are_rejected(tmp_path, kind):
    item = project(tmp_path)
    path = item / 'progress/001-result.md'
    if kind == 'empty': path.write_bytes(b'')
    elif kind == 'binary': path.write_bytes(b'\xff\x00')
    elif kind == 'fifo':
        import os
        os.mkfifo(path)
    elif kind == 'file_link': path.symlink_to(item / 'work-item.md')
    else:
        manifest(item)
        path = item / 'evidence/README.md'
        path.unlink()
        path.symlink_to(item / 'work-item.md')
    assert check_workflow.check_project(tmp_path)
    with pytest.raises(ValueError, match='产物'):
        finalize_context.finalize(tmp_path, item.name, '拒绝非法产物')


def test_upgrade_suggests_policy_without_overwriting_custom_version_rules(tmp_path):
    project(tmp_path)
    rules = tmp_path / '.agent-workflow/00-core/versioning.md'
    rules.write_text('# 用户定制版本规则\n保留旧条款。\n')
    (tmp_path / '.agent-workflow/WORKFLOW_VERSION').write_text('6\n')
    before = snapshot(tmp_path)
    plan = upgrade_workflow.build_upgrade_plan(tmp_path)
    suggestions = [r for r in plan['review_actions'] if r['target'] == str(rules)]
    assert len(suggestions) == 1 and 'progress/' in suggestions[0]['content']
    assert snapshot(tmp_path) == before
    result = upgrade_workflow.apply_safe_upgrade(tmp_path)
    assert result['review_pending'] and not result['up_to_date']
    assert rules.read_bytes() == before[str(rules.relative_to(tmp_path))]
    assert Path(suggestions[0]['suggestion']).is_file()
