"""报告保存只能修改指定的外部报告，不能写入其他项目的工作流。"""

import os
from pathlib import Path
import shutil

import pytest

from experiments.frontier import light_cli, light_report, node_workflow


@pytest.fixture(params=['self', 'subtree', 'light-report'])
def save_report(tmp_path, request):
    project = tmp_path / '来源项目'
    shutil.copytree(Path(__file__).parent / 'fixtures/p4/nodes/root', project)
    registry = tmp_path / 'registry.json'
    node_workflow.network_initialize(registry, 'file')
    node_workflow.enable(project, registry, 'file')
    node_workflow.join(project, None)

    def save(target):
        args = ['--project', str(project), '--source-root', str(project), '--output', str(target)]
        if request.param == 'light-report':
            return light_report.main(args)
        return light_cli.main(['report', *args, '--scope', request.param, '--week', 'this'])

    return save


@pytest.mark.parametrize('link', ['symlink', 'hardlink'])
def test_output_link_cannot_replace_another_projects_state(tmp_path, save_report, link):
    state = tmp_path / '其他项目/.agent-workflow/30-records/work-items/W-a/.state.json'
    state.parent.mkdir(parents=True)
    state.write_bytes(b'{"activity_records": []}')
    report = tmp_path / '周报.md'
    if link == 'symlink':
        report.symlink_to(state)
    else:
        os.link(state, report)

    assert save_report(report) == 2
    assert report.samefile(state)
    assert report.is_symlink() == (link == 'symlink')
    assert state.read_bytes() == b'{"activity_records": []}'


@pytest.mark.parametrize('relative', [
    '.agent-workflow/30-records/work-items/W-a/.state.json',
    '.agent-workflow/30-records/current-status.md',
    '.agent-workflow-shared/README.md',
    '.frontier-node.json',
    '.frontier-backup.json',
    '.frontier-exit-backup.json',
])
def test_direct_output_cannot_replace_another_projects_workflow(tmp_path, save_report, relative):
    target = tmp_path / '其他项目' / relative
    target.parent.mkdir(parents=True)
    target.write_bytes(b'original')

    assert save_report(target) == 2
    assert target.read_bytes() == b'original'


def test_workflow_parent_alias_rejected_before_mkdir(tmp_path, save_report):
    workflow = tmp_path / '其他项目/.agent-workflow'
    workflow.mkdir(parents=True)
    alias = tmp_path / '报表'
    alias.symlink_to(workflow, target_is_directory=True)

    assert save_report(alias / '新增目录/周报.md') == 2
    assert not list(workflow.iterdir())


def test_external_report_can_be_created_and_replaced(tmp_path, save_report):
    output = tmp_path / '外部 报告/周报.md'
    assert save_report(output) == 0
    assert output.stat().st_size > 0
    output.write_text('旧报告')
    assert save_report(output) == 0
    assert output.read_text() not in ('', '旧报告')
    assert list(output.parent.iterdir()) == [output]


def test_save_rejects_temporary_root_inside_other_workflow(tmp_path, monkeypatch):
    workflow = tmp_path / '其他项目/.agent-workflow'
    workflow.mkdir(parents=True)
    project = tmp_path / '来源项目'
    shutil.copytree(Path(__file__).parent / 'fixtures/p4/nodes/root/.agent-workflow', project / '.agent-workflow')
    monkeypatch.setattr(light_cli.tempfile, 'gettempdir', lambda: str(workflow))

    assert light_cli.main(['report', '--project', str(project), '--source-root', str(project),
                           '--scope', 'self', '--week', 'this', '--save']) == 2
    assert not list(workflow.iterdir())


@pytest.mark.parametrize('with_root', [False, True])
def test_writer_rechecks_links_after_flush_and_cleans_up(tmp_path, monkeypatch, with_root):
    workflow = tmp_path / '其他项目/.agent-workflow'
    workflow.mkdir(parents=True)
    state = workflow / 'current-status.md'
    state.write_text('原文')
    output = tmp_path / '报告/周报.md'
    monkeypatch.setattr(light_report.os, 'fsync', lambda fd: os.link(state, output))

    kwargs = {'source_root': tmp_path / '来源项目'} if with_root else {}
    with pytest.raises(ValueError, match='硬链接'):
        light_report.write_report('新报告', output, **kwargs)
    assert list(output.parent.iterdir()) == [output]
    assert output.samefile(state) and state.read_text() == '原文'


@pytest.mark.parametrize('kind', ['symlink', 'dangling', 'hardlink', 'workflow', 'parent', 'registry'])
def test_two_argument_writer_rejects_unsafe_destinations(tmp_path, monkeypatch, kind):
    workflow = tmp_path / '其他项目/.agent-workflow'
    workflow.mkdir(parents=True)
    state = workflow / '.state.json'
    state.write_bytes(b'{}')
    output = tmp_path / '报告.md'
    if kind == 'symlink':
        output.symlink_to(state)
    elif kind == 'dangling':
        output.symlink_to(tmp_path / 'missing/report.md')
    elif kind == 'hardlink':
        os.link(state, output)
    elif kind == 'workflow':
        output = state
    elif kind == 'parent':
        output.symlink_to(workflow, target_is_directory=True)
        output = output / 'missing/report.md'
    else:
        monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(tmp_path / 'registry'))
        output = tmp_path / 'registry/policy.json'

    with pytest.raises(ValueError):
        light_report.write_report('报告', output)
    assert state.read_bytes() == b'{}'
    assert not (tmp_path / 'missing').exists()
    assert not (workflow / 'missing').exists()
    assert not (tmp_path / 'registry').exists()
