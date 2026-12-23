"""同包联合验收。最小目录、交接规则和迁移预览均在临时目录验证。"""
from pathlib import Path
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import scaffold_workflow
import workspace_restore


def test_minimum_entry_only_links_available_rules(tmp_path):
    root = tmp_path / '新目录'
    scaffold_workflow.scaffold_project(root)
    for entry in [root / 'AGENTS.md', root / '.agent-workflow/README.md']:
        text = entry.read_text()
        for missing in ('10-project/', '15-modules/', '20-gates/', '30-records/delivery/'):
            assert missing not in text
        assert '独立目标' in text and '唯一执行子项' in text


def _catalog(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(tmp_path))
    conn = sqlite3.connect(str(tmp_path / 'registry.sqlite3'))
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('CREATE TABLE nodes (id TEXT, locator TEXT, lifecycle TEXT)')
    conn.execute("INSERT INTO nodes VALUES ('other','/old','active')")
    conn.commit()
    return conn


def test_restore_preview_leaves_no_sqlite_sidecars(tmp_path, monkeypatch):
    _catalog(tmp_path, monkeypatch).close()
    before = {p.name: p.stat().st_mtime_ns for p in tmp_path.iterdir()}
    assert not workspace_restore._catalog_conflict(tmp_path / '新路径', 'new')
    assert workspace_restore._catalog_conflict(tmp_path / '新路径', 'other')
    assert before == {p.name: p.stat().st_mtime_ns for p in tmp_path.iterdir()}


def test_restore_preview_never_ignores_uncheckpointed_identity(tmp_path, monkeypatch):
    conn = _catalog(tmp_path, monkeypatch)
    try:
        conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        conn.execute("INSERT INTO nodes VALUES ('new','/live','active')")
        conn.commit()
        with pytest.raises(ValueError, match='登记簿'):
            workspace_restore._catalog_conflict(tmp_path / '新路径', 'new')
    finally:
        conn.close()
    assert workspace_restore._catalog_conflict(tmp_path / '新路径', 'new')


def test_preview_baseline_is_bound_to_distributed_navigation():
    import document_baseline
    assert document_baseline.template_snapshot() == document_baseline.PREVIEW_200
    for name, digest in document_baseline.RELEASE_140.items():
        assert document_baseline._trusted({'sha256': digest}, name)
        assert not document_baseline._trusted({'sha256': '0' * 64}, name)
