"""旧 v7 项目只提示人工核对，收口重放和交接均保留原文。"""
import sys

import pytest

from experiments.frontier import activity_closeout, handoff, node_workflow

sys.path.insert(0, str(node_workflow.STABLE_SCRIPT.parent))
import finalize_context
import scaffold_workflow
import task_context


LEGACY = '## 自动收口摘要\n\n- 最近收口：旧版私有内容\n'


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    monkeypatch.setattr(handoff, '_runtime', lambda: {'version': 'test', 'workflow_version': 7,
                                                     'content_sha256': 'a' * 64})
    directory = (tmp_path / '个人空间').resolve()
    scaffold_workflow.scaffold_project(directory)
    item = task_context.create_work_item(directory, 'W-one', '核对编号', '任务', '')
    task_context.set_status(directory, 'W-one', 'in_progress')
    return directory, item / 'current-status.md'


def snapshot(directory):
    return {p.relative_to(directory): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in directory.rglob('*') if p.is_file()}


def close(directory, mode):
    if mode == 'finalize':
        return finalize_context.finalize(directory, 'W-one', '已核对编号')
    options = {}
    if mode == 'handoff':
        review = handoff.inspect(directory, 'W-one')
        options = dict(expected_handoff=review['snapshot'], access='write', writers_stopped=True,
                       source_package=review['runtime']['content_sha256'])
    return activity_closeout.closeout(directory, 'W-one', 'one', '2026-12-23', '已核对编号',
                                      'completed', lifecycle='completed', **options)


@pytest.mark.parametrize('mode', ['finalize', 'closeout', 'handoff'])
def test_legacy_summary_warns_once_per_attempt_without_rewriting(project, mode, capsys):
    directory, page = project
    page.write_text(LEGACY, encoding='utf-8')
    assert close(directory, mode)['recorded'] is True
    assert capsys.readouterr().err.count('已保留原状态页') == 1
    assert page.read_bytes() == LEGACY.encode()
    before = snapshot(directory)
    assert close(directory, mode)['recorded'] is False
    assert snapshot(directory) == before
    assert capsys.readouterr().err.count('已保留原状态页') == 1


def test_handoff_advises_on_unmerged_entry_and_old_summary_without_blocking(project, capsys):
    directory, page = project
    agents = directory / 'AGENTS.md'
    agents.write_text('# 私有入口\n', encoding='utf-8')
    page.write_text(LEGACY, encoding='utf-8')
    before = snapshot(directory)
    review = handoff.inspect(directory, 'W-one')
    assert snapshot(directory) == before
    assert review['decision'] == 'resume'
    assert any('AGENTS.md' in gap and '.agent-workflow' in gap for gap in review['gaps'])
    assert any('自动收口摘要' in gap for gap in review['gaps'])
    assert '私有' not in str(review)
    assert close(directory, 'handoff')['recorded'] is True
    assert agents.read_text(encoding='utf-8') == '# 私有入口\n'
    assert page.read_bytes() == LEGACY.encode()
    capsys.readouterr()
    agents.write_text('# 私有入口\n请读 .agent-workflow/README.md\n', encoding='utf-8')
    page.write_text('```md\n' + LEGACY + '```\n', encoding='utf-8')
    review = handoff.inspect(directory, 'W-one')
    assert review['decision'] == 'reference' and not review['gaps']
    assert close(directory, 'handoff')['recorded'] is False
    assert '已保留原状态页' not in capsys.readouterr().err
