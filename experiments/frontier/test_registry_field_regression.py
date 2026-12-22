"""在临时中央库重演真实用法，同时检查没有发生的文件访问。"""
import hashlib
import json
from pathlib import Path
import sqlite3

import pytest

from experiments.frontier import global_registry_cli, light_cli, light_report, node_workflow, registry_migration
from experiments.frontier.global_registry import GlobalRegistry
from experiments.frontier.test_registry_evolution import old_network


@pytest.fixture
def central(monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    registry = GlobalRegistry()
    registry.init()
    return registry


def _registered(registry, root, name):
    project = root / name
    registry_migration._upgrade().scaffold_workflow.scaffold_project(project)
    (project / '.frontier-node.json').write_text(json.dumps(dict(schema_version=1, node_id=name)))
    registry.register(project)
    return project


@pytest.mark.parametrize('limit', [1, 3])
def test_aggregate_never_opens_unselected_identity(tmp_path, central, monkeypatch, limit):
    projects = {key: _registered(central, tmp_path, key) for key in ('root', 'child', 'denied', 'other', 'related')}
    for key in ('child', 'denied', 'related'):
        central.add_relation('root', key, 'related' if key == 'related' else 'contains')
    opened = set()
    original = node_workflow._read_bytes

    def observe(path, *args, **kwargs):
        if Path(path).name == '.frontier-node.json':
            opened.add(Path(path).parent.name)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(node_workflow, '_read_bytes', observe)
    result = node_workflow.aggregate(projects['root'], tmp_path, denied=['denied'], max_nodes=limit)
    assert result['status'] == 'partial'
    assert opened == ({'root'} if limit == 1 else {'root', 'child'})
    if limit == 1:
        reason = result['coverage']['skipped']['denied']
        assert '拒绝读取' in reason and 'node_budget' in reason


def test_conflicting_parent_is_visible_in_report(tmp_path, central):
    root, _, _ = [_registered(central, tmp_path, key) for key in ('root', 'child', 'other')]
    central.add_relation('root', 'child', 'contains')
    with sqlite3.connect(str(central.database_path)) as connection:
        connection.execute("INSERT INTO edges VALUES ('other','child','contains')")
    assert central.doctor()['gaps'][0]['code'] == 'multiple_parents'
    result, report = light_report.generate(root, tmp_path)
    assert result['layer_status']['relation_status'] == 'partial'
    assert result['layer_status']['overall_status'] == 'partial'
    assert '多个父节点' in report and 'child' in report


def test_existing_registry_weekly_uses_names_without_writes(tmp_path, central, capsys):
    root = _registered(central, tmp_path, 'root')
    child = _registered(central, tmp_path, 'child')
    central.add_relation('root', 'child', 'contains')
    names = root / '.agent-workflow/frontier/nodes.md'
    names.parent.mkdir()
    names.write_text('| 节点 ID | 中文名称 | 别名 |\n| --- | --- | --- |\n| root | 合成工作集 | 示例 |\n| child | 反馈系统／客服系统 | support |\n')
    tasks = registry_migration._upgrade().project_upgrade_transaction.task_context
    item = tasks.create_work_item(child, 'W-real', '核查', '需求', '')
    tasks.create_work_item(child, 'W-unknown', '缺少日期', '需求', '')
    note = item / 'progress/verify.md'
    note.parent.mkdir(exist_ok=True)
    note.write_text('核验通过\n')
    light_cli.record(child, item.name, '2026-12-17', '合成验证', 'completed', note.relative_to(child), 1, 1)
    anchor = child / '.frontier-node.json'
    def snapshot():
        details = central.show('child')
        details.pop('observed_at')
        return anchor.read_bytes(), details

    before = snapshot()
    args = ['report', '--project', str(root), '--source-root', str(tmp_path), '--start', '2026-12-14', '--end', '2026-12-20']
    assert light_cli.main(args) == 0
    report = capsys.readouterr().out
    assert '反馈系统 [child]' in report and '客服系统' in report and 'support' in report
    assert 'time_window_status=partial' in report and 'overall_status=partial' in report
    assert 'W-unknown' in report and 'evidence_status=not_checked' in report
    assert '合成工作集 [root]' in report and '别名：示例' in report
    _, outside = light_report.generate(root, tmp_path, start_date='2026-12-01', end_date='2026-12-02')
    assert any('反馈系统 [child]' in line and '客服系统' in line and '工作项 W-real' in line
               for line in outside.splitlines())
    unknown, dated = outside.split('## 仅在统计期外有记录')
    assert 'W-unknown' in unknown and 'W-real' not in unknown
    assert 'W-real' in dated and 'W-unknown' not in dated
    assert before == snapshot()
    local, _ = light_report.generate(child, tmp_path, scope='self')
    assert local['layer_status']['relation_status'] == 'not_checked'
    central.rename('child', '用户指定名')
    assert light_cli.main(args) == 0
    assert '用户指定名 [child]' in capsys.readouterr().out


def test_legacy_names_reject_redirect_and_handle_bad_cells(tmp_path, central):
    source, projects = old_network(tmp_path, 2)
    external = tmp_path / 'other'
    external.mkdir()
    table = external / 'nodes.md'
    table.write_text('| project-1 | 不应采纳 |\n')
    (projects[0] / '.agent-workflow/frontier').symlink_to(external, target_is_directory=True)
    plan = registry_migration.plan(central, source, projects)
    assert not plan['can_apply'] and '不应采纳' not in json.dumps(plan, ensure_ascii=False)
    table.write_text('| project-1 | ／ |\n| project-2 | ./dir | 备注 |\n')
    assert registry_migration._legacy_name_map(table, {'project-1', 'project-2'}) == {}


def test_doctor_only_counts_finished_layers_and_latest_usable_backup(tmp_path, central):
    absent = GlobalRegistry(tmp_path / 'missing').doctor()
    assert absent['status'] == 'error' and not absent['checked_layers']
    central.recovery_points.policy('off')  # 明确构造手动备份滞后
    central.backup()
    _registered(central, tmp_path, 'p')
    assert any(w['code'] == 'stale_backup' for w in central.doctor()['warnings'])
    central.backup()
    result = central.doctor()
    assert len(result['backups']) == 2 and not result['warnings']


def test_legacy_archive_and_unversioned_project_are_distinct(tmp_path):
    scripts = registry_migration._upgrade()
    folder = tmp_path / '.agent-workflow/30-records/work-items/W-old/evidence'
    archive = folder / 'upgrade-suggestions'
    (archive / '.agent-workflow/00-core').mkdir(parents=True)
    rows = ['| 路径 | 用户授权 | 用途 | 保留至 | 敏感性 | SHA-256 |', '| --- | --- | --- | --- | --- | --- |']
    for index in range(422):
        paths = ['AGENTS.md', '.agent-workflow/README.md', '.agent-workflow/00-core/workflow.md', '.agent-workflow/00-core/disclosure.md']
        file = archive / (paths[index] + '.agent-workflow-v6-suggestion') if index < 4 else folder / str(index)
        file.write_text(str(index))
        rows.append('| {} | 合成授权 | 测试 | 长期 | 内部 | {} |'.format(file.relative_to(folder), hashlib.sha256(file.read_bytes()).hexdigest()))
    (folder / 'README.md').write_text('\n'.join(rows) + '\n')
    result = scripts.evidence_plan([tmp_path])
    assert (result['count'], result['gaps'], result['content_checked']) == (422, [], False)
    for base in (folder, folder.parent / 'progress'):
        status = base / 'child/.agent-workflow/30-records/current-status.md'
        status.parent.mkdir(parents=True)
        status.write_text('模拟旧项目')
    issues = scripts.upgrade_workflow.artifact_policy.inspect_work_item(folder.parent)
    assert [issue['code'] for issue in issues] == ['unsafe_artifact_path'] * 2


def test_central_only_preflight_does_not_probe_any_project(tmp_path, central, monkeypatch, capsys):
    for key in ('root', 'denied'):
        _registered(central, tmp_path, key)
    central.add_relation('root', 'denied', 'contains')
    opened = []
    original = GlobalRegistry._read_identity

    def observe(project):
        opened.append(Path(project).name)
        return original(project)

    monkeypatch.setattr(GlobalRegistry, '_read_identity', staticmethod(observe))
    for args in (['overview'], ['query', 'list'], ['query', 'show', 'denied'], ['query', 'subtree', 'root']):
        assert global_registry_cli.main(['--json', *args, '--registry-only']) == 0
        result = json.loads(capsys.readouterr().out)['data']
        assert result['project_reachability'] == 'not_checked'
        assert global_registry_cli.main([*args, '--registry-only']) == 0
        assert '未核对项目身份' in capsys.readouterr().out
    page = ['--json', 'query', 'subtree', 'root', '--page-size', '1']
    assert global_registry_cli.main(page + ['--registry-only']) == 0
    cursor = json.loads(capsys.readouterr().out)['data']['next_cursor']
    assert global_registry_cli.main(page + ['--cursor', cursor]) == 2
    capsys.readouterr()
    assert global_registry_cli.main(page + ['--cursor', cursor, '--registry-only']) == 0
    assert json.loads(capsys.readouterr().out)['data']['items'][0]['workflow_id'] == 'denied'
    assert not opened
    assert global_registry_cli.main(['query', 'subtree', 'root']) == 0
    assert set(opened) == {'root', 'denied'}


def test_overview_continuation_cannot_silently_expand_reads(tmp_path, central, monkeypatch, capsys):
    for key in ('a', 'b'):
        _registered(central, tmp_path, key)
    monkeypatch.setattr(GlobalRegistry, '_read_identity', staticmethod(lambda project: pytest.fail('不得打开项目')))
    args = ['--json', 'overview', '--limit', '1']
    assert global_registry_cli.main(args + ['--registry-only']) == 1
    first = json.loads(capsys.readouterr().out)['data']
    more = args + ['--offset', str(first['next_offset']), '--revision', str(first['revision'])]
    assert global_registry_cli.main(more) == 2
    capsys.readouterr()
    assert global_registry_cli.main(more + ['--registry-only']) == 0
    assert json.loads(capsys.readouterr().out)['data']['items'][0]['workflow_id'] == 'b'


@pytest.mark.parametrize('scope', ['self', 'subtree'])
def test_denied_start_directory_does_not_open_its_anchor(tmp_path, central, monkeypatch, scope):
    project = _registered(central, tmp_path, 'root')
    monkeypatch.setattr(node_workflow, 'identity', lambda path: pytest.fail('不得打开身份锚点'))
    with pytest.raises(ValueError, match='拒绝读取'):
        light_report.generate(project, tmp_path, denied=['root'], scope=scope)
