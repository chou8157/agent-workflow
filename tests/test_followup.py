"""项目待办与反馈只使用隔离目录、合成摘要和原有 v7 脚本。"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'
sys.path.insert(0, str(SCRIPTS))
import followup as app
import followup_sources as sources
import scaffold_workflow
import task_context
import workspace_backup
import workspace_restore
from experiments.frontier import activity_closeout

RECORDS = Path('.agent-workflow/30-records')
REPORT = dict(id='FB-cost', request='report-1', date='2026-11-30', action='report', source='用户试用',
              scene='基础备份恢复', version='2.0.0-beta.1', symptom='备份成功但找不到成本表', impact='测算结果无法恢复')
IDEA = '## 2026-11-29 · 持续保护（候选，未排期）\n- 跟进编号：IDEA-cost\n'
DETAIL = 'BUG-21-compressed.md'
TARGETS = {'W-scope': '范围说明', 'IDEA-cost': '持续保护建议', 'BUG-21': '单独选入时压缩误判'}


def board(root, status='已验证', fix='—', detail=None):
    folder = root / RECORDS / 'fix-backlog'
    folder.mkdir(exist_ok=True)
    line = f'| #21 | 压缩误判 | 必须修 | {status} | beta.1 | {fix} | [BUG-21]({DETAIL}) | W-scope | [验证]({DETAIL}#验证) | 仅压缩 |\n'
    (folder / 'README.md').write_text('## 旧快照\n' + line + '## 看板总表\n```\n' + line + '```\n' + line + '## 其他\n' + line)
    (folder / DETAIL).write_text('# BUG-21\n| 定级 | 状态 | 版本 |\n| --- | --- | --- |\n'
                                 f'| 必须修 | {detail or status} | {fix} |\n\n## 验证\n- 状态：历史记录\n')


@pytest.fixture
def root(tmp_path, monkeypatch):
    root = tmp_path / '课题'
    with monkeypatch.context() as clean:
        clean.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
        scaffold_workflow.scaffold_project(root)
        task_context.create_work_item(root, 'W-scope', '范围说明', '调研', '')
        task_context.set_status(root, 'W-scope', 'in_progress')
        activity_closeout.closeout(root, 'W-scope', 'one', '2026-11-30', '核对恢复提示', 'completed',
                                   tests=['提示已核对'], lifecycle='completed')
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '1')
    board(root)
    (root / RECORDS / sources.IDEAS).write_text(IDEA + '参见 BUG-21。\n## 旧讨论\nBUG-21\n')
    (root / RECORDS / sources.FIXES).write_text('## 待修复项\n参见 BUG-21\n## 已处理\n### PF-001 - 旧问题\n- 状态：done\n')
    yield root
    assert not Path(os.environ['AGENT_WORKFLOW_REGISTRY_HOME']).exists()


def event(action, request, key='FB-cost', **kw):
    return dict(id=key, date='2026-12-01', action=action, request=request, **kw)


def snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_project_in_place_and_conflict(root):
    before = snapshot(root)
    assert app.query(root)['counts'] == {'待核实': 0, '待处理': 1, '待验证': 0, '待发布': 1, '待回访': 0}
    assert app.query(root, limit=1, page=2)['items'][0]['id'] == 'BUG-21'
    assert app.query(root, history=True)['items'][0]['id'] == 'PF-001'
    assert app.query(root, key='#21')['evidence'] == '[验证](BUG-21-compressed.md#验证)'
    assert app.query(root, month='2026-11')['total'] == 1
    assert app.query(root)['warnings']
    assert snapshot(root) == before
    board(root, detail='已随版本发布')
    result = app.query(root, key='BUG-21')
    assert result['stage'] == '待核实' and len(result['sources']) == 2
    assert '已随版本发布' in result['conflicts'][0]
    assert not app.query(root, stage='待发布')['items']
    board(root, status='修复完成待验证')
    assert app.query(root, stage='待验证')['total'] == 1


def test_dedup_and_history_sources(root):
    path = root / RECORDS / sources.IDEAS
    path.write_text(IDEA + '- 跟进去向：#21\n- 原因：转看板\n- 证据：复核记录\n'
                    '## 2026-12-01 · 暂停（搁置）\n- 复查条件：到货后\n'
                    '## 2026-12-01 · 其他（已放弃）\n- 原因：需求取消\n'
                    '## 2026-12-02 · 旧想法（已替代）\n- 跟进去向：W-scope\n')
    assert app.query(root, key='BUG-21')['origins'] == ['IDEA-cost']
    assert app.query(root, key='IDEA-cost')['fields']['原因'] == '转看板'
    assert app.query(root, history=True, kind='IDEA')['total'] == 3
    assert app.query(root)['total'] == 2
    only = app.query(root, kind='IDEA')['items'][0]
    assert app.query(root, key=only['id'])['fields']['复查条件'] == '到货后'
    path.write_text(IDEA + IDEA)
    assert 'conflicts' in app.query(root, key='IDEA-cost')


def test_cost_table_journey_and_recurrence(root):
    assert app.record(root, REPORT)['recorded']
    original = snapshot(root)
    assert not app.record(root, REPORT)['recorded']
    with pytest.raises(ValueError):
        app.record(root, dict(REPORT, version='其他版本'))
    assert original == snapshot(root)
    assert app.query(root, stage='待核实')['total'] == 1
    link = event('link', 'link-1', targets=TARGETS)
    app.record(root, link)
    assert app.query(root)['total'] == 2
    assert app.query(root, kind='FB', month='2026-11')['total'] == 1
    assert app.query(root, kind='FB', month='2026-12')['total'] == 1
    case = app.query(root, key='FB-cost')
    assert {r['id']: r['stage'] for r in case['links']} == {'W-scope': '历史', 'IDEA-cost': '待处理', 'BUG-21': '待发布'}
    assert 'impact' not in str(app.query(root))
    visit = event('visit', 'visit-1', result='新版本已恢复合成表格')
    with pytest.raises(ValueError):
        app.record(root, visit)
    (root / RECORDS / sources.IDEAS).write_text(IDEA + '- 跟进状态：已完成\n')
    assert app.query(root, kind='FB')['items'][0]['stage'] == '待发布'
    board(root, '已随版本发布', 'beta.2')
    assert app.query(root, stage='待回访')['total'] == 1
    app.record(root, visit)
    assert app.query(root)['total'] == 0
    assert app.query(root, history=True, kind='FB')['total'] == 1
    again = dict(REPORT, version='2.0.0-beta.2', date='2026-12-03', request='report-2', reason='升级后再次发生')
    app.record(root, again)
    assert not app.record(root, link)['recorded']
    case = app.query(root, key='FB-cost')
    assert case['reports'] == 2 and case['stage'] == '待核实'
    assert [e['version'] for e in case['events'] if 'version' in e] == ['2.0.0-beta.1', '2.0.0-beta.2']
    assert app.query(root, key='BUG-21')['fix'] == 'beta.2'
    assert app.query(root, history=True, kind='BUG')['total'] == 1


def test_merge_and_close_preserve_basis(root):
    app.record(root, REPORT)
    app.record(root, dict(REPORT, id='FB-other', request='second'))
    app.record(root, event('merge', 'merge', 'FB-other', target='FB-cost', reason='同一复现步骤'))
    assert app.query(root, key='FB-cost')['reports'] == 2
    assert app.query(root, key='FB-other')['target'] == 'FB-cost'
    assert app.query(root, history=True, kind='FB')['total'] == 1
    with pytest.raises(ValueError):
        app.record(root, event('merge', 'cycle', target='FB-other', reason='不得循环'))
    app.record(root, event('defer', 'defer', reason='暂缓', review='下次升级后'))
    assert app.query(root, key='FB-cost')['events'][-1]['review'] == '下次升级后'
    app.record(root, event('close', 'close', reason='已确认结束跟进'))
    assert app.query(root, history=True, kind='FB')['total'] == 2


@pytest.mark.parametrize('value', ['密码：test', '路径 /Users/example/a', 'file:///etc/test', 'a@b.com', 'x\n正文',
                                   '保留至 2026-12-30', 'a' * 241, {}, ''])
def test_minimal_input(root, value):
    with pytest.raises(ValueError):
        app.record(root, dict(REPORT, impact=value))
    assert not (root / RECORDS / app.LOG).exists()


@pytest.mark.parametrize('change', [dict(action='unknown'), dict(date='2026-02-29'), dict(id='../test'),
                                    dict(log='业务原件'), dict(request='')])
def test_bad_event(root, change):
    with pytest.raises(ValueError):
        app.record(root, dict(REPORT, **change))
    assert not (root / RECORDS / app.LOG).exists()


def test_rejects_unsafe_or_missing_references(root, tmp_path):
    app.record(root, REPORT)
    for targets in ({'BUG-99': '未登记'}, {'W-../../other': '越界'}, {'BUG-21': ''}, {}, {'W-missing': '未登记'}):
        with pytest.raises(ValueError):
            app.record(root, event('link', 'link', targets=targets))
    app.record(root, event('link', 'ok', targets={'IDEA-cost': '持续保护'}))
    (root / RECORDS / sources.IDEAS).write_text('')
    assert app.query(root, key='FB-cost')['stage'] == '待核实'
    folder = root / RECORDS / 'fix-backlog'
    board_file = folder / 'README.md'
    board_file.write_text(board_file.read_text().replace(f'({DETAIL})', '(../../private.md)'))
    assert app.query(root, key='#21')['conflicts']


def test_protect_existing_files(root, tmp_path):
    path = root / RECORDS / app.LOG
    for body in ('用户自己的记录', app.HEADER + '坏数据\n' + app.END, app.HEADER + app.END):
        path.write_text(body)
        with pytest.raises(ValueError):
            app.record(root, REPORT)
        assert path.read_text() == body
    other = tmp_path / 'other'
    path.rename(other)
    path.symlink_to(other)
    with pytest.raises(ValueError):
        app.record(root, REPORT)
    assert path.is_symlink()
    path.unlink()
    os.link(other, path)
    with pytest.raises(ValueError):
        app.record(root, REPORT)
    assert other.read_text() == body


def test_concurrent_retries_and_atomic_failure(root, monkeypatch):
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: app.record(root, REPORT), range(4)))
    assert sum(result['recorded'] for result in results) == 1
    before = snapshot(root)
    def fail(*args):
        raise OSError('磁盘已满')
    monkeypatch.setattr(os, 'replace', fail)
    with pytest.raises(OSError):
        app.record(root, event('link', 'link', targets=TARGETS))
    assert snapshot(root) == before


def test_export_restore_does_not_rewrite_history(root, tmp_path):
    before = snapshot(root)
    app.record(root, REPORT)
    app.record(root, event('link', 'link', targets=TARGETS))
    for path, raw in before.items():
        assert (root / path).read_bytes() == raw
    detail = app.query(root, key='FB-cost')
    quick = workspace_backup.export(root, tmp_path / 'quick', items=['W-scope'])
    assert (RECORDS / app.LOG).as_posix() not in quick['paths']
    package = tmp_path / 'offline'
    grants = ('agents-managed', 'agents-user', 'baseline', 'paths')
    plan = workspace_backup.export(root, package, grants=grants)
    workspace_backup.export(root, package, grants=grants, apply=plan['plan'], stopped=True, retain=True)
    old = root.rename(tmp_path / '原端已离线')
    target = tmp_path / '新端'
    plan = workspace_restore.restore(package, target)
    assert not plan['blockers']
    workspace_restore.restore(package, target, apply=plan['plan'], stopped=True, trust=True)
    assert app.query(target, key='FB-cost') == detail
    for path in [app.LOG, sources.IDEAS, sources.FIXES, sources.BOARD, 'fix-backlog/' + DETAIL, 'work-items/W-scope/.state.json']:
        assert (target / RECORDS / path).read_bytes() == (old / RECORDS / path).read_bytes()
    assert not app.record(target, REPORT)['recorded']


def test_cli_is_local_to_git_subdirectory(root, tmp_path):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    cli = [sys.executable, '-B', str(SCRIPTS / 'followup.py')]
    before = snapshot(root)
    result = subprocess.run(cli + ['record', str(root)], input=b'{"id":"secret", "id":"other"}', capture_output=True)
    assert result.returncode == 1 and b'secret' not in result.stderr and b'Traceback' not in result.stderr
    assert snapshot(root) == before
    result = subprocess.run(cli + ['record', str(root)], input=json.dumps(REPORT).encode(), capture_output=True, check=True)
    assert json.loads(result.stdout)['recorded']
    assert json.loads(subprocess.check_output(cli + ['show', str(root), 'FB-cost']))['reports'] == 1
    assert not (tmp_path / RECORDS).exists()


def test_version_owner_and_repeated_sources(root):
    detail = root / RECORDS / 'fix-backlog' / DETAIL
    detail.write_text('# BUG-21\n- 状态：已验证\n- 修复版本：beta.2\n- 认领工作项：W-different\n')
    result = app.query(root, key='#21')
    assert result['stage'] == '待核实' and len(result['conflicts']) == 2
    assert result['sources'][-1].endswith(':4')
    detail.write_text('# BUG-21\n- 状态：已验证\n- 发现版本：beta.1，实验分支 `abc`\n'
                      '- 认领工作项：[第一批](../work-items/W-scope/README.md)\n')
    assert app.query(root, key='#21')['stage'] == '待发布'
    (root / RECORDS / sources.IDEAS).write_text(IDEA + '- 跟进状态：待处理\n- 跟进状态：已关闭\n')
    assert app.query(root, key='IDEA-cost')['stage'] == '待核实'


def test_one_issue_one_daily_row(root, monkeypatch):
    with monkeypatch.context() as clean:
        clean.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
        task_context.set_status(root, 'W-scope', 'in_progress', reason='再次核对')
    (root / RECORDS / sources.IDEAS).write_text(IDEA + '- 跟进去向：BUG-21\n- 原因：转入看板\n')
    app.record(root, REPORT)
    app.record(root, event('link', 'links', targets={'BUG-21': '已确认', 'W-scope': '认领事项'}))
    assert [i['id'] for i in app.query(root)['items']] == ['BUG-21']
    assert app.query(root, kind='W')['total'] == 1
    assert app.query(root, kind='FB')['total'] == 1
    assert app.query(root, key='BUG-21')['feedback'] == ['FB-cost']


def test_unknown_version_and_nested_project_fail_closed(root):
    version = root / '.agent-workflow/WORKFLOW_VERSION'
    version.write_text('8\n')
    with pytest.raises(ValueError):
        app.record(root, REPORT)
    assert not (root / RECORDS / app.LOG).exists()
    version.write_text('7\n')
    (root / RECORDS / 'fix-backlog/.agent-workflow').mkdir()
    with pytest.raises(ValueError):
        app.query(root)


def test_month_filter_follows_linked_feedback_without_double_counting(root):
    app.record(root, REPORT)
    app.record(root, event('link', 'linked', targets={'BUG-21': '复核相符'}))
    for month in ('2026-11', '2026-12'):
        assert [item['id'] for item in app.query(root, month=month, kind='BUG')['items']] == ['BUG-21']
        assert app.query(root, month=month, stage='待发布')['total'] == 1
    assert app.query(root, month='2026-10')['total'] == 0
