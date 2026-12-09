"""三条路线统一微基准；结果只代表当前本机临时目录实验。"""

import argparse
import hashlib
import importlib.util
import json
import statistics
import sqlite3
import sys
import tempfile
import time
import platform
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def load_route(name):
    path = ROOT / name / "route.py"
    spec = importlib.util.spec_from_file_location("benchmark_" + name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.Route


def timed(function, repeat=1):
    values = []
    result = None
    for _ in range(repeat):
        started = time.perf_counter()
        result = function()
        values.append(time.perf_counter() - started)
    return result, values


def main():
    parser = argparse.ArgumentParser(description="运行全局登记路线统一微基准")
    parser.add_argument("route", choices=("scan_route", "json_route", "sqlite_route"))
    parser.add_argument("--projects", type=int, default=100)
    parser.add_argument("--repeat", type=int, default=20)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.projects < 1 or args.repeat < 1:
        parser.error("projects 和 repeat 必须大于等于 1")
    with tempfile.TemporaryDirectory(prefix="registry-route-benchmark-") as directory:
        base = Path(directory)
        route = load_route(args.route)(base / "control")
        projects = base / "projects"
        def build():
            ids = []
            for index in range(args.projects):
                ids.append(route.create_project(projects / "p{:04d}".format(index))["workflow_id"])
            for index in range(args.projects - 1):
                route.add_edge(ids[0], ids[index + 1], "contains", [projects])
            return ids
        ids, create_values = timed(build)
        listed, list_values = timed(lambda: route.list([projects], limit=args.projects), args.repeat)
        tree, subtree_values = timed(lambda: route.subtree(ids[0], [projects], max_depth=1, max_nodes=args.projects), args.repeat)
        if len(listed["items"]) != args.projects or len(tree["items"]) != args.projects:
            raise AssertionError("基准查询未返回全部项目，拒绝记录为有效结果")
        backup = base / "backup" / "registry.backup"
        backup_result, backup_values = timed(lambda: route.backup(backup, [projects]))
        files = [path for path in base.rglob("*") if path.is_file()]
        implementation_files = sorted(path for path in (ROOT / args.route).glob("*.py") if not path.name.startswith("test"))
        result = {
            "route": args.route,
            "projects": args.projects,
            "edges": args.projects - 1,
            "repeat": args.repeat,
            "create_total_seconds": create_values[0],
            "list_mean_seconds": statistics.mean(list_values),
            "list_min_seconds": min(list_values),
            "list_max_seconds": max(list_values),
            "subtree_mean_seconds": statistics.mean(subtree_values),
            "subtree_min_seconds": min(subtree_values),
            "subtree_max_seconds": max(subtree_values),
            "backup_seconds": backup_values[0],
            "list_items_verified": len(listed["items"]),
            "subtree_items_verified": len(tree["items"]),
            "subtree_edges_verified": len(tree["edges"]),
            "backup_result": backup_result,
            "artifact_bytes_including_projects_and_backup": sum(path.stat().st_size for path in files),
            "implementation_python_lines": sum(len(path.read_text().splitlines()) for path in implementation_files),
            "implementation_files": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in implementation_files},
            "control_bytes_excluding_backup": sum(path.stat().st_size for path in (base / "control").rglob("*") if path.is_file()),
            "identity_bytes": sum(path.stat().st_size for path in projects.rglob("registry-identity.json")),
            "backup_bytes": backup.stat().st_size,
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_arch": platform.machine(),
            "sqlite": sqlite3.sqlite_version,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "boundary": "本机临时目录微基准，不代表生产性能、真实断电或跨设备能力",
        }
        text = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text)
        print(text, end="")


if __name__ == "__main__":
    main()
