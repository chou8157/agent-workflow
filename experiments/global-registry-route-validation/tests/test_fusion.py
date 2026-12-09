"""组合路线实测：扫描只发现，SQLite 唯一登记；JSON 只作停写迁移来源。"""

import importlib.util
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location("fusion_" + name, ROOT / name / "route.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.Route


def test_scan_discovery_plus_sqlite_authority_without_dual_write(tmp_path):
    root = tmp_path / "projects"
    for name in ("legacy-a", "legacy-b"):
        (root / name / ".agent-workflow").mkdir(parents=True)
    scanner = load("scan_route")(tmp_path / "scan-control")
    sqlite = load("sqlite_route")(tmp_path / "sqlite-control")
    found = scanner.discover([root])
    assert len(found["items"]) == 2
    assert sqlite.list([root])["items"] == []
    for item in found["items"]:
        sqlite.register(Path(item["path"]))
    scan_ids = {item["workflow_id"] for item in scanner.list([root])["items"]}
    registered = sqlite.list([root])
    assert {item["workflow_id"] for item in registered["items"]} == scan_ids
    ids = sorted(scan_ids)
    sqlite.add_edge(ids[0], ids[1], "contains", [root])
    assert len(sqlite.subtree(ids[0], [root])["items"]) == 2
    assert not list((tmp_path / "scan-control").rglob("registry.sqlite"))
    assert not list((tmp_path / "scan-control").rglob("registry.json"))
    sqlite_path = tmp_path / "sqlite-control" / "registry.sqlite"
    before = sqlite_path.read_bytes()
    scanner.discover([root])
    assert sqlite_path.read_bytes() == before


def test_json_to_sqlite_stopped_source_migration_preserves_identity_and_edges(tmp_path):
    root = tmp_path / "projects"
    json_route = load("json_route")(tmp_path / "json-control")
    first = json_route.create_project(root / "a")["workflow_id"]
    second = json_route.create_project(root / "b")["workflow_id"]
    json_route.add_edge(first, second, "contains", [root])
    json_route.add_edge(second, first, "related", [root])
    source_path = tmp_path / "json-control" / "registry.json"
    backup_path = tmp_path / "json-backup.json"
    json_route.backup(backup_path, [root])
    exported = json.loads(backup_path.read_text())["registry"]
    source_before_migration = source_path.read_bytes()

    # 真正消费 JSON 备份中的项目与边，不靠测试手工重建相同数据。
    sqlite = load("sqlite_route")(tmp_path / "sqlite-control")
    for project in exported["projects"]:
        sqlite.create_project(Path(project["path"]), workflow_id=project["workflow_id"])
    for edge in exported["edges"]:
        sqlite.add_edge(edge["source"], edge["target"], edge["kind"], [root])

    assert source_path.read_bytes() == source_before_migration
    migrated = sqlite.list([root])["items"]
    assert {item["workflow_id"] for item in migrated} == {
        project["workflow_id"] for project in exported["projects"]
    }
    assert len(sqlite.subtree(first, [root])["items"]) == 2
    sqlite_backup = tmp_path / "sqlite-backup.sqlite"
    sqlite.backup(sqlite_backup, [root])
    import sqlite3
    connection = sqlite3.connect(str(sqlite_backup))
    try:
        migrated_edges = connection.execute(
            "SELECT source,target,kind FROM edges ORDER BY source,target,kind"
        ).fetchall()
    finally:
        connection.close()
    expected_edges = sorted(
        (edge["source"], edge["target"], edge["kind"]) for edge in exported["edges"]
    )
    assert migrated_edges == expected_edges

    # 切换后旧 JSON 的后续写入不得传播到 SQLite；两者不是在线双写。
    sqlite_revision = sqlite.list([root])["registry_revision"]
    json_route.archive(first, [root])
    assert sqlite.list([root])["registry_revision"] == sqlite_revision
    assert len(sqlite.subtree(first, [root])["items"]) == 2
