from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent-workflow" / "scripts"))
import document_baseline
import scaffold_workflow
import unified_upgrade


def test_baseline_requires_known_template_source(tmp_path: Path) -> None:
    scaffold_workflow.scaffold_project(tmp_path)
    (tmp_path / document_baseline.BASELINE_FILE).unlink()  # 模拟旧项目尚未建立基线
    (tmp_path / "AGENTS.md").write_text((tmp_path / "AGENTS.md").read_text(encoding="utf-8") + "\n用户规则\n", encoding="utf-8")
    plan = document_baseline.build_plan(tmp_path)
    assert plan["status"] == "review"
    assert plan["review"] and not plan["conflicts"]
    assert not (tmp_path / document_baseline.BASELINE_FILE).exists()


def test_three_way_merge_preserves_user_change_when_template_changes_elsewhere() -> None:
    base = "标题\n\n受管理规则\n"
    current = "用户标题\n\n受管理规则\n"
    target = "标题\n\n受管理规则\n新增规则\n"
    result = document_baseline.three_way_merge(base, current, target)
    assert result["status"] == "merged"
    assert result["content"] == "用户标题\n\n受管理规则\n新增规则\n"


def test_three_way_merge_marks_overlapping_changes() -> None:
    result = document_baseline.three_way_merge("原文\n", "当前修改\n", "模板修改\n")
    assert result["status"] == "conflict"
    assert "<<<<<<< 当前项目" in result["content"]
    assert result["conflicts"]


def test_unified_project_apply_records_transaction_and_baseline(tmp_path: Path) -> None:
    scaffold_workflow.scaffold_project(tmp_path)
    (tmp_path / document_baseline.BASELINE_FILE).unlink()  # 模拟旧项目尚未建立基线
    plan = unified_upgrade.build_plan(project=tmp_path)
    result = unified_upgrade.apply_plan(plan, tmp_path, None, None, False, True, False)
    assert result["results"]["project"]["transaction_status"] == "committed"
    assert (tmp_path / document_baseline.BASELINE_FILE).is_file()
    assert not document_baseline.build_plan(tmp_path)["conflicts"]
    assert any(path.name == "journal.json" for path in (tmp_path / ".agent-workflow/.upgrade-transactions" / result["results"]["project"]["transaction"]).iterdir())


def test_project_transaction_failure_restores_write_set(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    scaffold_workflow.scaffold_project(tmp_path)
    (tmp_path / document_baseline.BASELINE_FILE).unlink()  # 模拟旧项目尚未建立基线
    plan = unified_upgrade.build_plan(project=tmp_path)
    before = {path.relative_to(tmp_path).as_posix(): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    def fail(*_args, **_kwargs):
        raise RuntimeError("模拟项目升级中断")

    monkeypatch.setattr(document_baseline, "apply_plan", fail)
    with pytest.raises(RuntimeError, match="模拟项目升级中断"):
        unified_upgrade.apply_plan(plan, tmp_path, None, None, False, True, False)
    after = {path.relative_to(tmp_path).as_posix(): path.read_bytes() for path in tmp_path.rglob("*") if path.is_file() and ".upgrade-transactions" not in path.parts and path.name not in (".upgrade-transaction.lock", ".upgrade.lock")}
    assert after == before
    assert not document_baseline.read_baseline(tmp_path)
    assert not document_baseline.build_plan(tmp_path)["conflicts"]


@pytest.mark.parametrize('custom', [True, False])
def test_scaffold_records_only_generated_documents(tmp_path, custom):
    agents = tmp_path / 'AGENTS.md'
    if custom:
        agents.write_bytes(b'private\r\n')
    scaffold_workflow.scaffold_project(tmp_path)
    baseline = document_baseline.read_baseline(tmp_path)
    assert baseline and len(baseline['documents']) == (2 if custom else 3)
    assert ('AGENTS.md' in baseline['documents']) != custom
    if custom:
        assert agents.read_bytes() == b'private\r\n'
        assert b'private' not in (tmp_path / document_baseline.BASELINE_FILE).read_bytes()
    assert document_baseline.build_plan(tmp_path)['up_to_date']


def test_conflict_preview_and_exclusive_export(tmp_path, monkeypatch):
    d = document_baseline
    scaffold_workflow.scaffold_project(tmp_path)
    d.initialize_baseline(tmp_path)
    agents = tmp_path / 'AGENTS.md'
    template = d._template
    agents.write_text('当前修改\n' + agents.read_text().split('\n', 1)[1])
    monkeypatch.setattr(d, '_template', lambda name: '模板修改\n' + template(name).split('\n', 1)[1])
    before = {p:p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    assert d.build_plan(tmp_path)['conflicts']
    plan = unified_upgrade.review_plan(tmp_path)
    action, = plan['documents']['actions']
    assert '当前修改' in action['content'] and '模板修改' in action['content']
    assert {p:p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == before
    unified_upgrade.apply_review(tmp_path, plan['fingerprint'])
    target = Path(action['path'])
    assert target.read_text() == action['content'] and all(p.read_bytes()==v for p,v in before.items())
    target.write_text('用户修改')
    with pytest.raises(ValueError):
        unified_upgrade.apply_review(tmp_path, plan['fingerprint'])
    assert target.read_text() == '用户修改'
    target.unlink()
    agents.write_text(template('AGENTS.md'))
    with pytest.raises(ValueError):
        unified_upgrade.apply_review(tmp_path, plan['fingerprint'])
    assert not target.exists()


def test_custom_block_adoption_keeps_unmanaged_bytes(tmp_path, monkeypatch):
    d = document_baseline
    name = 'workflow-upgrade'
    template = d._template
    start = '<!-- agent-workflow:managed:start id="workflow-upgrade" -->\n'
    end = '<!-- agent-workflow:managed:end id="workflow-upgrade" -->\n'
    original = d.managed_blocks(template('AGENTS.md'))[name]
    agents = tmp_path / 'AGENTS.md'
    agents.write_text('自定义\n' + start + '不同内容\n' + end + '附录')
    scaffold_workflow.scaffold_project(tmp_path)
    plan = unified_upgrade.review_plan(tmp_path, name)
    assert '不同内容' in plan['documents']['diff'] and not plan['documents']['actions']
    with pytest.raises(ValueError):
        unified_upgrade.apply_review(tmp_path, plan['fingerprint'], name)
    agents.write_text('自定义\n' + start + original + end + '附录')
    plan = unified_upgrade.review_plan(tmp_path, name)
    unified_upgrade.apply_review(tmp_path, plan['fingerprint'], name)
    assert '自定义' not in (tmp_path / d.BASELINE_FILE).read_text()
    monkeypatch.setattr(d, '_template', lambda path: template(path).replace(original, '新规则\n'))
    d.apply_plan(tmp_path, d.build_plan(tmp_path))
    assert agents.read_text() == '自定义\n' + start + '新规则\n' + end + '附录'


@pytest.mark.parametrize('marker', ['````', '~~~~'])
def test_adoption_respects_fenced_examples(tmp_path, marker):
    name = 'workflow-upgrade'
    agents = tmp_path / 'AGENTS.md'
    example = '  ' + marker + 'markdown\n' + marker[:3] + '\n'
    agents.write_text(example + document_baseline._template('AGENTS.md') + '\n' + marker)
    scaffold_workflow.scaffold_project(tmp_path)
    with pytest.raises(ValueError, match='受管段标记'):
        unified_upgrade.review_plan(tmp_path, name)
    agents.write_text(example + marker + '\n' + document_baseline._template('AGENTS.md'))
    plan = unified_upgrade.review_plan(tmp_path, name)
    assert plan['documents']['actions'][0]['action'] == 'adopt_block'


def test_untrusted_self_consistent_baseline_is_never_a_template(tmp_path):
    d = document_baseline
    scaffold_workflow.scaffold_project(tmp_path)
    agents = tmp_path / 'AGENTS.md'
    agents.write_text('自定义规则')
    (tmp_path / d.BASELINE_FILE).write_bytes(d._canonical(d._baseline_payload(tmp_path)))
    plan = d.build_plan(tmp_path)
    assert 'AGENTS.md' in plan['user_managed']
    d.apply_plan(tmp_path, plan)
    assert agents.read_text() == '自定义规则'
    scaffold_workflow.scaffold_project(tmp_path, overwrite=True)
    assert agents.read_text() == '自定义规则' and 'AGENTS.md' in d.build_plan(tmp_path)['user_managed']


def test_conflict_review_preserves_intermediate_lines():
    result = document_baseline.three_way_merge('a\nb\nc\n', 'A\nb\nC\n', 'D\n')
    assert 'A\nb\nC\n' in result['content'] and 'D\n' in result['content']


def test_adopted_block_removed_from_template_stays_with_user(tmp_path, monkeypatch):
    d = document_baseline
    agents = tmp_path / 'AGENTS.md'
    original = '用户说明\n' + d._template('AGENTS.md')
    agents.write_text(original)
    scaffold_workflow.scaffold_project(tmp_path)
    name = 'workflow-upgrade'
    plan = unified_upgrade.review_plan(tmp_path, name)
    unified_upgrade.apply_review(tmp_path, plan['fingerprint'], name)
    template = d._template
    monkeypatch.setattr(d, '_template', lambda path: '废弃原段\n' if path == 'AGENTS.md' else template(path))
    assert 'AGENTS.md' in d.build_plan(tmp_path)['user_managed']
    assert not d.apply_plan(tmp_path, d.build_plan(tmp_path))
    assert agents.read_text() == original


def test_overwrite_bad_baseline_rejected_before_copy(tmp_path):
    scaffold_workflow.scaffold_project(tmp_path)
    (tmp_path / document_baseline.BASELINE_FILE).write_bytes(b'partial')
    path = tmp_path / '.agent-workflow/README.md'
    path.write_bytes(b'custom')
    with pytest.raises(ValueError, match='基线'):
        scaffold_workflow.scaffold_project(tmp_path, overwrite=True)
    assert path.read_bytes() == b'custom'


def test_scaffold_preserves_existing_suggestion_and_custom_root(tmp_path):
    root = tmp_path / 'AGENTS.md'
    suggestion = tmp_path / 'AGENTS.md.agent-workflow-suggestion'
    root.write_bytes('客服接入\r\n生产操作先确认。'.encode())
    suggestion.write_bytes('人工核对过的旧建议\r\n'.encode())
    originals = {p: p.read_bytes() for p in (root, suggestion)}
    for overwrite in (False, True):
        _, warnings = scaffold_workflow.scaffold_project(tmp_path, overwrite=overwrite)
        assert warnings and all(p.read_bytes() == raw for p, raw in originals.items())
        assert 'AGENTS.md' not in document_baseline.read_baseline(tmp_path)['documents']


def test_adjacent_insertions_are_not_overlapping_replacements():
    merge = document_baseline.three_way_merge
    result = merge('标题\n', '业务说明\n标题\n附录\n', '新标题\n')
    assert result['content'] == '业务说明\n新标题\n附录\n' and not result['conflicts']
    assert merge('标题\n', '甲\n标题\n', '乙\n标题\n')['conflicts']


NAME = 'workflow-upgrade'
OTHER = '<!-- agent-workflow:managed:start id="other" -->\n额外规则\n<!-- agent-workflow:managed:end id="other" -->\n'


def change_root_template(monkeypatch, text):
    template = document_baseline._template
    monkeypatch.setattr(document_baseline, '_template', lambda path: text if path == 'AGENTS.md' else template(path))


def test_custom_root_only_tracks_adopted_block_on_template_expansion(tmp_path, monkeypatch):
    d = document_baseline
    root = tmp_path / 'AGENTS.md'
    template = d._template('AGENTS.md')
    body = template[template.index('<!-- agent-workflow:managed:start'):]
    original = '客服服务\r\n~~~md\r\n## 版本与增量更新\r\n~~~\r\n' + body + '本项目发布须二次确认。'
    root.write_bytes(original.encode())
    scaffold_workflow.scaffold_project(tmp_path, profile='standard')
    unified_upgrade.apply_review(tmp_path, unified_upgrade.review_plan(tmp_path, NAME)['fingerprint'], NAME)
    change_root_template(monkeypatch, template.replace('## 版本与增量更新', '## 增量检查') + OTHER)
    plan = unified_upgrade.build_plan(tmp_path)
    result = unified_upgrade.apply_plan(plan, tmp_path, None, None, False, True, False)
    assert result['status'] not in ('blocked', 'failed')
    assert root.read_bytes() == original.replace('## 版本与增量更新\n', '## 增量检查\n').encode()
    assert set(d.read_baseline(tmp_path)['adopted']) == {NAME}
    assert d.build_plan(tmp_path)['up_to_date']


@pytest.mark.parametrize('case', ['fenced', 'example_and_body', 'retired', 'duplicate', 'missing_end', 'nested'])
def test_full_baseline_preserves_unconfirmed_boundaries(tmp_path, monkeypatch, case):
    d = document_baseline
    scaffold_workflow.scaffold_project(tmp_path)
    root = tmp_path / 'AGENTS.md'
    original = root.read_text()
    target = original.replace('## 版本与增量更新', '## 增量检查')
    current = '本地审批规则\n' + original
    if case == 'fenced':
        current = '````markdown\n```\n' + original + '````\n'
    elif case == 'example_and_body':
        current = '~~~md\n' + original + '~~~\n' + current
    elif case == 'retired':
        target = target.split('<!-- agent-workflow:managed:start')[0]
    elif case == 'duplicate':
        target += OTHER.replace('other', NAME)
    elif case == 'missing_end':
        current = current.split('<!-- agent-workflow:managed:end')[0]
    else:
        current = OTHER.replace('额外规则\n', current)
    root.write_text(current)
    change_root_template(monkeypatch, target)
    before = (tmp_path / d.BASELINE_FILE).read_bytes()
    plan = d.build_plan(tmp_path)
    assert 'AGENTS.md' in plan['user_managed']
    assert not d.apply_plan(tmp_path, plan)
    assert root.read_bytes() == current.encode() and (tmp_path / d.BASELINE_FILE).read_bytes() == before


def test_adoption_rejects_nested_markers_and_duplicate_template(tmp_path, monkeypatch):
    template = document_baseline._template('AGENTS.md')
    root = tmp_path / 'AGENTS.md'
    root.write_text(OTHER.replace('额外规则\n', template))
    scaffold_workflow.scaffold_project(tmp_path)
    with pytest.raises(ValueError, match='受管'):
        unified_upgrade.review_plan(tmp_path, NAME)
    root.write_text(template)
    change_root_template(monkeypatch, OTHER.replace('other', NAME) + template)
    with pytest.raises(ValueError, match='受管'):
        unified_upgrade.review_plan(tmp_path, NAME)


def test_conflict_separators_for_missing_final_newline():
    result = document_baseline.three_way_merge('原版', '项目规则', '新模板')
    assert result['content'].splitlines() == ['<<<<<<< 当前项目', '项目规则', '=======', '新模板', '>>>>>>> 新模板']


def test_manually_resolved_document_advances_only_baseline(tmp_path, monkeypatch):
    d = document_baseline
    scaffold_workflow.scaffold_project(tmp_path)
    root = tmp_path / 'AGENTS.md'
    target = root.read_text().replace('# AGENTS.md', '# 新版规则')
    change_root_template(monkeypatch, target)
    root.write_text(target)
    plan = unified_upgrade.build_plan(tmp_path)
    assert [entry['path'] for entry in plan['project']['transaction']['write_set']] == [d.BASELINE_FILE]
    result = unified_upgrade.apply_plan(plan, tmp_path, None, None, False, True, False)
    assert result['status'] == 'complete'
    assert d.read_baseline(tmp_path)['documents']['AGENTS.md']['content'] == target
    assert not result['after']['project']['transaction']['write_set']


@pytest.mark.parametrize('prefix,suffix', [('\ufeff```md\n', '```\n'), ('<pre>\n', '</pre>\n'),
                                           ('<!-- 示例\n', '-->\n'), ('自写说明\u2028', '')])
def test_upgrade_rejects_example_boundaries(tmp_path, prefix, suffix):
    template = document_baseline._template('AGENTS.md')
    original = prefix + template[template.index('<!-- agent-workflow:managed:start'):] + suffix
    root = tmp_path / 'AGENTS.md'
    root.write_text(original)
    scaffold_workflow.scaffold_project(tmp_path)
    with pytest.raises(ValueError, match='受管'):
        unified_upgrade.review_plan(tmp_path, NAME)
    assert root.read_bytes() == original.encode()


def test_replacement_keeps_shared_document_permissions(tmp_path):
    path = tmp_path / 'AGENTS.md'
    path.write_text('旧规则')
    path.chmod(0o640)
    document_baseline._write_atomic(path, '新规则'.encode())
    assert path.stat().st_mode & 0o777 == 0o640
