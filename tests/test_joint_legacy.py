"""阶段 5 联合验收，合成旧项目和真实的交付、升级与归档入口。"""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import check_workflow
import delivery_context as delivery
import scaffold_workflow
import upgrade_workflow as upgrade
import workspace_backup
import workspace_restore


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    root = tmp_path / '旧项目'
    scaffold_workflow.scaffold_project(root, capabilities=['work-items', 'delivery'])
    return root


def publish(root, name):
    delivery.write_artifact(root, name, 'weekly', '团队', '本周', '报告 ' + name)
    delivery.approve_artifact(root, name)
    return delivery.publish_artifact(root, name)


def archive_plan(root, monkeypatch, grants=('published',)):
    path = root.parent / '资料.awpack'
    options = {'grants': ('agents-user', 'agents-managed', 'baseline', *grants)}
    plan = workspace_backup.export(root, path, **options)
    workspace_backup.export(root, path, apply=plan['plan'], stopped=True, retain=True, **options)
    home = root.parent / '恢复端'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(home / 'registry'))
    return path, plan


def test_legacy_migration_requires_review_after_state_change(project):
    workflow = project / '.agent-workflow'
    version = workflow / 'WORKFLOW_VERSION'
    version.write_text('6\n')
    item = workflow / '30-records/work-items/W-hist'
    item.mkdir()
    source = item / 'work-item.md'
    source.write_text('- 标题：历史项目\n- 类型：任务\n- 状态：completed\n')
    plan = upgrade.build_upgrade_plan(project)
    assert plan['migration_pending']
    source.write_text('- 标题：另一项任务\n- 类型：任务\n- 状态：in_progress\n')
    with pytest.raises(ValueError, match='指纹失效'):
        upgrade.apply_safe_upgrade(project, plan['plan_fingerprint'])
    assert version.read_text() == '6\n' and not (item / '.state.json').exists()
    current = upgrade.build_upgrade_plan(project)
    assert upgrade.apply_safe_upgrade(project, current['plan_fingerprint'])['applied']
    assert json.loads((item / '.state.json').read_bytes())['status'] == 'in_progress'


def linked_pair(root):
    old = publish(root, 'old')
    new = publish(root, 'new')
    delivery.supersede_artifact(root, 'old', 'new')
    return old, new


def test_active_replacement_cannot_disappear_on_archive(project, monkeypatch):
    old, new = linked_pair(project)
    with pytest.raises(ValueError, match='撤回'):
        delivery.archive_artifact(project, 'new')
    assert old.exists() and new.exists()
    delivery.withdraw_artifact(project, 'new')
    archived = delivery.archive_artifact(project, 'new')
    assert archived.read_bytes() == new.read_bytes()
    assert delivery.archive_artifact(project, 'old').read_bytes() == old.read_bytes()
    assert not check_workflow.check_project(project)
    path, _ = archive_plan(project, monkeypatch)
    assert not workspace_restore.restore(path, project.parent / '恢复')['blockers']


def test_archive_reserves_id_even_with_previously_approved_staging(project):
    publish(project, 'done')
    archived = delivery.archive_artifact(project, 'done')
    original = archived.read_bytes()
    with pytest.raises(ValueError, match='归档'):
        delivery.publish_artifact(project, 'done')
    assert archived.read_bytes() == original


@pytest.mark.parametrize('action', ['generate', 'approve'])
def test_archive_protects_staging_from_id_reuse(project, action):
    publish(project, 'done')
    archived = delivery.archive_artifact(project, 'done')
    staging = archived.parent.parent / 'staging'
    before = {p: p.read_bytes() for p in staging.glob('done.*')}
    with pytest.raises(ValueError, match='归档'):
        if action == 'generate':
            delivery.write_artifact(project, 'done', 'weekly', '团队', '下周', '新内容')
        else:
            delivery.approve_artifact(project, 'done')
    assert before and all(p.read_bytes() == raw for p, raw in before.items())


@pytest.mark.parametrize('name,field', [('new', 'supersedes'), ('old', 'superseded_by')])
def test_one_sided_replacement_rejected_locally_and_on_restore(project, monkeypatch, name, field):
    old, new = linked_pair(project)
    meta = (old if name == 'old' else new).with_suffix('.json')
    data = json.loads(meta.read_bytes())
    del data[field]
    if name == 'old':
        data['status'] = 'published'
        del data['superseded_at']
    meta.write_text(json.dumps(data))
    issues = check_workflow.check_project(project)
    assert any(i.code == 'invalid_delivery_artifact' for i in issues)
    path, _ = archive_plan(project, monkeypatch)
    reasons = workspace_restore.restore(path, project.parent / '恢复')['blockers']
    assert len(reasons) == 1 and '发布' in reasons[0]


@pytest.mark.parametrize('name', ['.v6', '~旧版', 'v6.conflict', '.state'])
def test_nonstandard_published_id_round_trips_with_explicit_grant(project, monkeypatch, name):
    body = publish(project, name)
    publish(project, 'v6')
    (body.parent / '.other.json').write_text('{"artifact_id":"unrelated"}')
    (body.parent / '.other.md').write_text('无关配置')
    unapproved = workspace_backup.export(project, project.parent / '未授权.awpack')
    assert str(body.relative_to(project)) not in unapproved['paths']
    path, plan = archive_plan(project, monkeypatch)
    assert str(body.relative_to(project)) in plan['paths']
    assert not any('.other.' in n for n in plan['paths'])
    target = project.parent / '新根'
    preview = workspace_restore.restore(path, target)
    assert not preview['blockers']
    workspace_restore.restore(path, target, apply=preview['plan'], stopped=True, trust=True)
    for src in (body, body.with_suffix('.json')):
        assert (target / src.relative_to(project)).read_bytes() == src.read_bytes()
    assert not (target / body.parent.relative_to(project) / 'progress').exists()


@pytest.mark.parametrize('approve', [False, True])
def test_draft_gap_does_not_disclose_name_or_content(project, monkeypatch, approve):
    delivery.write_artifact(project, '内部稿名', 'weekly', '组内', '本周', '内部正文')
    if approve:
        delivery.approve_artifact(project, '内部稿名')
    path, plan = archive_plan(project, monkeypatch)
    for information in [plan, workspace_restore.inspect(path)]:
        assert any('草稿' in gap for gap in information['report']['gaps'])
        assert not any('/staging/' in name for name in information['paths'])
        assert '内部稿名' not in str(information) and '内部正文' not in str(information)
