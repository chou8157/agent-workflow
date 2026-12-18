"""第一阶段只读报告入口验证。"""

import hashlib
import shutil
from pathlib import Path
import subprocess
import sys
import copy

import pytest

from experiments.frontier import node_workflow as workflow
from experiments.frontier import light_report, mvp_light


FIXTURES = Path(__file__).resolve().parent / "fixtures/p4"
SCRIPT = Path(__file__).resolve().parent / "light_report.py"


def _copy_network(tmp_path):
    nodes = tmp_path / "nodes"
    shutil.copytree(FIXTURES / "nodes", nodes)
    registry = tmp_path / "control/registry.sqlite"
    workflow.network_initialize(registry, "sqlite")
    parents = {"root": None, "middle": "root", "leaf": "middle"}
    for node_id, parent in parents.items():
        project = nodes / node_id
        workflow.enable(project, registry, "sqlite")
        workflow.join(project, parent)
    return nodes


def _hashes(root):
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*") if path.is_file()
    }


def _run(nodes, output, *extra):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--project", str(nodes / "root"),
         "--source-root", str(nodes), "--output", str(output), *extra],
        capture_output=True, text=True,
    )


def test_report_cli_writes_derived_markdown_without_mutating_nodes(tmp_path):
    nodes = _copy_network(tmp_path)
    before = _hashes(nodes)
    output = tmp_path / "derived/summary.md"

    result = _run(nodes, output)

    assert result.returncode == 0, result.stderr
    assert output.exists()
    report = output.read_text(encoding="utf-8")
    assert "# 多项目工作摘要" in report
    assert all("[{}]".format(node_id) in report for node_id in ("root", "middle", "leaf"))
    assert _hashes(nodes) == before


def test_report_cli_keeps_partial_status_visible_and_rejects_source_output(tmp_path):
    nodes = _copy_network(tmp_path)
    output = tmp_path / "derived/partial.md"

    result = _run(nodes, output, "--deny", "leaf")

    assert result.returncode == 2
    report = output.read_text(encoding="utf-8")
    assert "聚合状态：partial" in report
    assert "[leaf] 本次请求明确拒绝读取" in report

    failed = subprocess.run(
        [sys.executable, str(SCRIPT), "--project", str(nodes / "root"),
         "--source-root", str(nodes), "--output", str(nodes / "blocked.md")],
        capture_output=True, text=True,
    )
    assert failed.returncode == 2
    assert "授权来源目录之外" in failed.stderr
    assert not (nodes / "blocked.md").exists()


def test_report_cli_date_window_preserves_failed_skipped_and_unknown_date(tmp_path):
    nodes = _copy_network(tmp_path)
    output = tmp_path / "derived/weekly.md"
    before = _hashes(nodes)
    result = _run(nodes, output, "--start", "2026-10-13", "--end", "2026-10-19", "--deny", "middle", "--max-depth", "1")
    assert result.returncode == 2, result.stderr
    report = output.read_text(encoding="utf-8")
    assert "包含起止日" in report
    assert "[middle] 本次请求明确拒绝读取" in report
    assert "[leaf] depth_budget" in report
    assert "unknown_date" in report and "不能判断该范围内是否有工作" in report
    assert _hashes(nodes) == before


def test_report_cli_requires_both_dates(tmp_path):
    nodes = _copy_network(tmp_path)
    output = tmp_path / "derived/missing-date.md"
    result = _run(nodes, output, "--start", "2026-10-13")
    assert result.returncode == 2
    assert "同时提供" in result.stderr
    assert not output.exists()


@pytest.mark.parametrize("network", ["standalone", "connected", "broken"])
@pytest.mark.parametrize("window", [False, True])
def test_phase2_self_relation_notice_without_registry_access(tmp_path, monkeypatch, network, window):
    if network == "standalone":
        nodes = tmp_path / "nodes"
        shutil.copytree(FIXTURES / "nodes", nodes)
    else:
        nodes = _copy_network(tmp_path)
        if network == "broken":
            (tmp_path / "control/registry.sqlite").write_bytes(b"broken")

    def forbidden(*args, **kwargs):
        pytest.fail("self 报告不得连接关系库")

    monkeypatch.setattr(workflow, "registry_factory", forbidden)
    before = _hashes(tmp_path)
    dates = {"start_date": "2026-10-13", "end_date": "2026-10-19"} if window else {}
    result, text = light_report.generate(nodes / "root", nodes, scope="self", **dates)
    assert "关系版本：不适用（仅本项目）" in text
    assert result.get("registry_revision") is None
    assert result["status"] == "full"
    assert result["coverage"]["expected"] == ["root"]
    assert {f["origin_node_id"] for f in result["facts"]} == {"root"}
    assert _hashes(tmp_path) == before


@pytest.mark.parametrize("revision", [0, 17, None, "absent"])
@pytest.mark.parametrize("window", [False, True])
def test_phase2_subtree_revision_preserves_raw_result_and_old_renderer_calls(revision, window):
    result = {"status": "full", "facts": [], "coverage": {"expected": [], "succeeded": []}}
    if revision != "absent":
        result["registry_revision"] = revision
    before = copy.deepcopy(result)
    render = mvp_light.render_activity_window if window else mvp_light.render_markdown
    args = ("2026-10-13", "2026-10-19") if window else ()
    text = render(result, *args)
    expected = "未提供" if revision is None or revision == "absent" else str(revision)
    assert "关系版本：" + expected in text
    assert render(result, *args, scope="subtree") == text
    assert "关系版本：不适用（仅本项目）" in render(result, *args, scope="self")
    assert result == before


@pytest.mark.parametrize("window", [False, True])
def test_normal_subtree_report_keeps_real_revision_facts_and_coverage(tmp_path, window):
    nodes = _copy_network(tmp_path)
    original = workflow.aggregate(nodes / "root", nodes)
    before = _hashes(tmp_path)
    dates = {"start_date": "2026-10-13", "end_date": "2026-10-19"} if window else {}
    result, text = light_report.generate(nodes / "root", nodes, scope="subtree", **dates)
    assert "关系版本：" + str(original["registry_revision"]) in text
    # 读取证据携带本次 observed_at；比较稳定业务事实与覆盖，不把读取时刻当业务变化。
    expected = mvp_light.summarize(original)
    if window:
        # 同一组事实，日期筛选后有缺日期项，唯有日期检查和整体结论变化。
        expected['layer_status'].update(time_window_status='partial', overall_status='partial')
        expected['checked_layers'].append('report_date_window')
        expected['omitted_layers'].remove('report_date_window')
        assert 'time_window_status=partial' in text and 'overall_status=partial' in text
    assert mvp_light.summarize(result) == expected
    assert _hashes(tmp_path) == before


# 第三阶段：真实临时关系库，独立断言来源与输出保护。
import json
import os
from experiments.frontier import light_cli


def _phase3_network(tmp_path, backend):
    nodes = tmp_path / 'nodes'; shutil.copytree(FIXTURES / 'nodes', nodes)
    registry = tmp_path / 'control' / ('registry.' + backend)
    workflow.network_initialize(registry, backend)
    for name, parent in [('root', None), ('middle', 'root'), ('leaf', 'middle')]:
        workflow.enable(nodes / name, registry, backend); workflow.join(nodes / name, parent)
    # SQLite 首次读取可能创建 WAL/SHM；先完成数据库自身维护，再固定保护快照。
    if backend == 'sqlite':
        workflow.aggregate(nodes / 'root', nodes)
    return nodes, registry


def _phase3_report(entry, nodes, target=None):
    args = ['--project', str(nodes / 'root'), '--source-root', str(nodes)]
    if target is not None: args += ['--output', str(target)]
    if entry == 'light-report': return light_report.main(args)
    return light_cli.main(['report', *args, '--scope', entry, '--start', '2026-10-13', '--end', '2026-10-19'])


_PHASE3_PROTECTED = [('file', 'data'), ('file', '.lock'), ('log', 'snapshot.json'),
                    ('log', 'journal.log'), ('log', 'head.json'), ('log', 'lock'),
                    ('log', 'new/sub/report.md'), ('sqlite', 'data'),
                    ('sqlite', '-wal'), ('sqlite', '-shm'), ('sqlite', '-journal')]


@pytest.mark.parametrize('entry', ['light-report', 'self', 'subtree'])
@pytest.mark.parametrize('backend,part', _PHASE3_PROTECTED)
def test_phase3_cli_protects_registry_and_auxiliary_paths(tmp_path, entry, backend, part):
    nodes, registry = _phase3_network(tmp_path, backend)
    target = registry if part == 'data' else registry / part if backend == 'log' else Path(str(registry) + part)
    before = _hashes(tmp_path); directories = {str(p) for p in tmp_path.rglob('*') if p.is_dir()}
    assert _phase3_report(entry, nodes, target) == 2
    assert _hashes(tmp_path) == before
    assert {str(p) for p in tmp_path.rglob('*') if p.is_dir()} == directories


@pytest.mark.parametrize('backend', ['file', 'log', 'sqlite'])
@pytest.mark.parametrize('alias', ['symlink', 'hardlink', 'parent-alias'])
@pytest.mark.parametrize('entry', ['light-report', 'self', 'subtree'])
def test_phase3_cli_protects_registry_aliases(tmp_path, backend, alias, entry):
    nodes, registry = _phase3_network(tmp_path, backend)
    protected = registry / 'head.json' if backend == 'log' else registry
    target = tmp_path / 'alias'
    if alias == 'symlink': target.symlink_to(protected)
    elif alias == 'hardlink': os.link(str(protected), str(target))
    else:
        target.symlink_to(protected.parent, target_is_directory=True); target = target / protected.name
    before = _hashes(tmp_path)
    assert _phase3_report(entry, nodes, target) == 2
    assert _hashes(tmp_path) == before
    if alias == 'symlink': assert target.is_symlink()
    if alias == 'hardlink': assert target.samefile(protected)


@pytest.mark.parametrize('backend', ['file', 'log', 'sqlite'])
@pytest.mark.parametrize('entry', ['light-report', 'self', 'subtree'])
def test_phase3_normal_adjacent_reports_and_old_atomic_api(tmp_path, backend, entry):
    nodes, registry = _phase3_network(tmp_path, backend)
    before = _hashes(nodes)
    output = registry.parent / 'normal.md'; output.write_text('old report')
    alias = tmp_path / 'control-alias'; alias.symlink_to(registry.parent, target_is_directory=True)
    assert _phase3_report(entry, nodes, alias / output.name) == 0
    assert '# ' in output.read_text()
    assert _hashes(nodes) == before
    # 旧两个参数 API 仍为底层原子写文件调用，不承诺业务来源保护。
    assert light_report.write_report('new derived report', output) == output.resolve()
    assert output.read_text() == 'new derived report'


def test_phase3_legacy_missing_backend_protects_file_without_registry_read(tmp_path, monkeypatch):
    nodes, registry = _phase3_network(tmp_path, 'file')
    identity = nodes / 'root' / workflow.IDENTITY
    data = json.loads(identity.read_text()); data.pop('backend'); identity.write_text(json.dumps(data))
    def forbidden(*args, **kwargs): pytest.fail('self 保护不得连接关系库')
    monkeypatch.setattr(workflow, 'registry_factory', forbidden)
    before = _hashes(tmp_path)
    assert _phase3_report('self', nodes, registry) == 2
    assert _hashes(tmp_path) == before
    assert _phase3_report('self', nodes, tmp_path / 'normal.md') == 0


def test_phase3_source_file_hardlink_alias_is_protected_by_both_clis(tmp_path):
    nodes, _ = _phase3_network(tmp_path, 'file')
    source = nodes / 'root/.agent-workflow/30-records/work-items/W-20260911-workflow-optimization/.state.json'
    target = tmp_path / 'source-alias.md'; os.link(str(source), str(target))
    before = _hashes(tmp_path)
    for entry in ['light-report', 'self', 'subtree']:
        assert _phase3_report(entry, nodes, target) == 2
        assert target.samefile(source)
        assert _hashes(tmp_path) == before


def test_phase3_save_checks_registry_before_creating_temporary_directory(tmp_path, monkeypatch):
    nodes, registry = _phase3_network(tmp_path, 'log')
    monkeypatch.setattr(light_cli.tempfile, 'gettempdir', lambda: str(registry))
    before = _hashes(tmp_path); directories = {str(p) for p in tmp_path.rglob('*') if p.is_dir()}
    args = ['report', '--project', str(nodes / 'root'), '--source-root', str(nodes), '--scope', 'self', '--week', 'this', '--save']
    assert light_cli.main(args) == 2
    assert _hashes(tmp_path) == before
    assert {str(p) for p in tmp_path.rglob('*') if p.is_dir()} == directories


@pytest.mark.parametrize('backend,member', [
    ('file', '.lock'), ('log', 'snapshot.json'), ('log', 'journal.log'),
    ('log', 'head.json'), ('log', 'lock'), ('sqlite', '-wal'),
    ('sqlite', '-shm'), ('sqlite', '-journal')])
@pytest.mark.parametrize('alias', ['symlink', 'hardlink'])
def test_phase3_self_protects_actual_auxiliary_file_targets(tmp_path, monkeypatch, backend, member, alias):
    nodes, registry = _phase3_network(tmp_path, backend)
    protected = registry / member if backend == 'log' else Path(str(registry) + member)
    external = tmp_path / 'external'; external.write_bytes(b'auxiliary evidence')
    if protected.exists(): protected.unlink()
    if alias == 'symlink': protected.symlink_to(external)
    else: os.link(str(external), str(protected))
    def forbidden(*args, **kwargs): pytest.fail('self 不得连接关系库')
    monkeypatch.setattr(workflow, 'registry_factory', forbidden)
    before = _hashes(tmp_path)
    assert _phase3_report('self', nodes, external) == 2
    assert _hashes(tmp_path) == before


@pytest.mark.parametrize('entry', ['light-report', 'self', 'subtree'])
@pytest.mark.parametrize('change', ['output-link', 'parent-link', 'safe-link'])
def test_phase3_cli_rechecks_requested_path_before_replace(tmp_path, monkeypatch, entry, change):
    nodes, _ = _phase3_network(tmp_path, 'file')
    source = nodes / 'root/.agent-workflow/30-records/work-items/W-20260911-workflow-optimization/.state.json'
    derived = tmp_path / 'derived'; derived.mkdir()
    output = derived / source.name; output.write_bytes(b'old report')
    alias = tmp_path / 'alias'
    alias.symlink_to(derived if change == 'parent-link' else output,
                     target_is_directory=change == 'parent-link')
    requested = alias / source.name if change == 'parent-link' else alias
    other = tmp_path / 'other'; other.write_bytes(b'other report')
    before = _hashes(nodes)
    real_fsync = light_report.os.fsync
    def change_after_flush(descriptor):
        real_fsync(descriptor)
        alias.unlink()
        alias.symlink_to(source.parent if change == 'parent-link' else
                         (other if change == 'safe-link' else source),
                         target_is_directory=change == 'parent-link')
    monkeypatch.setattr(light_report.os, 'fsync', change_after_flush)
    assert _phase3_report(entry, nodes, requested) == 2
    assert output.read_bytes() == b'old report'
    assert other.read_bytes() == b'other report'
    assert _hashes(nodes) == before
    assert list(derived.iterdir()) == [output]  # 本次临时报告已清理。


def test_phase3_protected_writer_rechecks_registry_and_cleans_failed_replace(tmp_path, monkeypatch):
    root = tmp_path / 'nodes'; root.mkdir()
    output = tmp_path / 'report.md'; output.write_bytes(b'old report')
    registry = tmp_path / 'registry'; registry.write_bytes(b'original registry')
    locator = tmp_path / 'locator'; locator.symlink_to(registry)
    real_fsync = light_report.os.fsync
    def retarget(descriptor):
        real_fsync(descriptor); locator.unlink(); locator.symlink_to(output)
    monkeypatch.setattr(light_report.os, 'fsync', retarget)
    with pytest.raises(ValueError):
        light_report.write_report('new report', output, source_root=root,
                                  registry={'backend': 'file', 'locator': str(locator)})
    assert output.read_bytes() == b'old report'
    assert registry.read_bytes() == b'original registry'
    assert not list(tmp_path.glob('report.md.*'))
    monkeypatch.setattr(light_report.os, 'fsync', real_fsync)
    def fail_replace(*args): raise OSError('模拟替换失败')
    monkeypatch.setattr(light_report.os, 'replace', fail_replace)
    with pytest.raises(OSError, match='模拟替换失败'):
        light_report.write_report('new report', output, source_root=root)
    assert output.read_bytes() == b'old report'
    assert not list(tmp_path.glob('report.md.*'))


def test_phase3_protected_writer_requires_explicit_source_root(tmp_path):
    output = tmp_path / 'new' / 'report.md'
    with pytest.raises(ValueError, match='source_root'):
        light_report.write_report('report', output, sources=[{'path': str(tmp_path / 'source')}])
    assert not output.parent.exists()


@pytest.mark.parametrize('identity', ['absent', 'broken', 'postgresql', 'neo4j', 'offline-file'])
def test_phase3_self_output_survives_unknown_or_offline_registry(tmp_path, monkeypatch, identity):
    nodes = tmp_path / 'nodes'; shutil.copytree(FIXTURES / 'nodes', nodes)
    path = nodes / 'root' / workflow.IDENTITY
    if identity == 'absent': path.unlink()
    elif identity == 'broken': path.write_text('{broken')
    else:
        data = json.loads(path.read_text())
        data.update(backend='file' if identity == 'offline-file' else identity,
                    registry=str(tmp_path / 'offline') if identity == 'offline-file' else identity + '://logical-authority')
        path.write_text(json.dumps(data))
    def forbidden(*args, **kwargs): pytest.fail('self 不得连接或扫描关系库')
    monkeypatch.setattr(workflow, 'registry_factory', forbidden)
    before = _hashes(nodes)
    assert _phase3_report('self', nodes, tmp_path / 'report.md') == 0
    assert _hashes(nodes) == before


@pytest.mark.parametrize('entry', ['light-report', 'self', 'subtree'])
def test_phase3_stdout_and_relative_paths_keep_coverage(tmp_path, monkeypatch, capsys, entry):
    nodes, registry = _phase3_network(tmp_path, 'file')
    before = _hashes(tmp_path)
    assert _phase3_report(entry, nodes) == 0
    assert '[root]' in capsys.readouterr().out
    assert _hashes(tmp_path) == before
    monkeypatch.chdir(tmp_path)
    target = Path('control/../control') / registry.name
    assert _phase3_report(entry, nodes, target) == 2
    assert _hashes(tmp_path) == before
    assert _phase3_report(entry, nodes, Path('control/../control/normal.md')) == 0


@pytest.mark.parametrize('scope', ['self', 'subtree'])
def test_phase3_save_retains_normal_temporary_report(tmp_path, monkeypatch, scope):
    nodes, _ = _phase3_network(tmp_path, 'file')
    temporary = tmp_path / 'temporary'; temporary.mkdir()
    monkeypatch.setattr(light_cli.tempfile, 'gettempdir', lambda: str(temporary))
    before = _hashes(nodes)
    assert light_cli.main(['report', '--project', str(nodes / 'root'), '--source-root', str(nodes),
                           '--scope', scope, '--week', 'this', '--save']) == 0
    reports = list(temporary.glob('agent-workflow-report-*/report.md'))
    assert len(reports) == 1 and '# ' in reports[0].read_text()
    assert _hashes(nodes) == before


def test_phase3_symlink_then_parent_keeps_real_path_semantics(tmp_path):
    root = tmp_path / 'nodes'; (root / 'child').mkdir(parents=True)
    alias = tmp_path / 'alias'; alias.symlink_to(root / 'child', target_is_directory=True)
    with pytest.raises(ValueError):
        light_report._outside(alias / '..' / 'source.md', root)
    unrelated = tmp_path / 'unrelated'; unrelated.mkdir()
    actual = root / 'normal.md'
    assert light_report._outside(alias / '..' / 'normal.md', unrelated) == actual
    database = root / 'registry.sqlite'; database.write_bytes(b'database')
    with pytest.raises(ValueError):
        light_report._outside(database, unrelated,
                              {'backend': 'sqlite', 'locator': str(alias / '..' / database.name)})
