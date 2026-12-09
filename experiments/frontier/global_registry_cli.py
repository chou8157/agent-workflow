"""全局工作流登记簿 CLI；默认中文输出，``--json`` 输出稳定 envelope。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from .global_registry import GlobalRegistry, RegistryError, result_envelope
except ImportError:
    from global_registry import GlobalRegistry, RegistryError, result_envelope


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-home", type=Path, help="用户级中央登记簿目录")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="显式初始化中央登记簿")
    register = commands.add_parser("register", help="登记一个项目")
    register.add_argument("project", type=Path)
    register.add_argument("--name", dest="display_name")
    scan = commands.add_parser("scan", help="只读扫描显式根目录")
    scan.add_argument("root", type=Path, nargs="+")
    scan.add_argument("--max-depth", type=int, default=5)
    scan.add_argument("--max-nodes", type=int, default=1000)
    reconcile = commands.add_parser("reconcile", help="显式补账项目")
    reconcile.add_argument("project", type=Path, nargs="+")
    repair = commands.add_parser("repair", help="修复已移动项目的当前位置")
    repair.add_argument("project", type=Path)
    unregister = commands.add_parser("unregister", help="写入项目墓碑")
    unregister.add_argument("workflow_id")
    unregister.add_argument("--reason", default="")
    relation = commands.add_parser("relation", help="管理显式关系")
    relation_commands = relation.add_subparsers(dest="relation_command", required=True)
    relation_add = relation_commands.add_parser("add")
    relation_add.add_argument("kind", choices=("contains", "related"))
    relation_add.add_argument("source")
    relation_add.add_argument("target")
    relation_remove = relation_commands.add_parser("remove")
    relation_remove.add_argument("kind", choices=("contains", "related"))
    relation_remove.add_argument("source")
    relation_remove.add_argument("target")
    relation_list = relation_commands.add_parser("list")
    relation_list.add_argument("workflow_id", nargs="?")
    query = commands.add_parser("query", help="只读查询")
    query_commands = query.add_subparsers(dest="query_command", required=True)
    query_list = query_commands.add_parser("list")
    query_list.add_argument("--limit", type=int, default=100)
    query_show = query_commands.add_parser("show")
    query_show.add_argument("workflow_id")
    query_subtree = query_commands.add_parser("subtree")
    query_subtree.add_argument("workflow_id")
    query_subtree.add_argument("--max-depth", type=int, default=3)
    query_subtree.add_argument("--max-nodes", type=int, default=100)
    commands.add_parser("doctor", help="检查中央登记簿")
    backup = commands.add_parser("backup", help="创建 SQLite 一致性备份")
    backup.add_argument("destination", type=Path, nargs="?")
    restore = commands.add_parser("restore", help="校验并恢复 SQLite 备份")
    restore.add_argument("source", type=Path)
    export = commands.add_parser("export", help="导出 JSON 快照")
    export.add_argument("destination", type=Path, nargs="?")
    return parser


def _metadata(result):
    return result.get("registry_id"), result.get("revision")


def _dispatch(args):
    registry = GlobalRegistry(args.registry_home)
    command = args.command
    if command == "init":
        result = registry.init()
        return "init", result_envelope("init", result, registry_id=result.get("registry_id"), revision=result.get("revision"), warnings=result.get("warnings"), gaps=result.get("gaps"))
    if command == "register":
        result = registry.register(args.project, args.display_name)
        rid, rev = _metadata(result)
        return "register", result_envelope("register", result, registry_id=rid, revision=rev)
    if command == "scan":
        result = registry.scan(args.root, args.max_depth, args.max_nodes)
        status = "partial" if result.get("gaps") or result.get("conflicts") else "ok"
        rid, rev = _metadata(result)
        return "scan", result_envelope("scan", result, status=status, registry_id=rid, revision=rev, truncated=result.get("truncated"), gaps=result.get("gaps"))
    if command == "reconcile":
        results = [registry.reconcile(project) for project in args.project]
        rid, rev = _metadata(results[-1])
        return "reconcile", result_envelope("reconcile", {"items": results}, registry_id=rid, revision=rev)
    if command == "repair":
        result = registry.repair(args.project)
        rid, rev = _metadata(result)
        return "repair", result_envelope("repair", result, registry_id=rid, revision=rev)
    if command == "unregister":
        result = registry.unregister(args.workflow_id, args.reason)
        rid, rev = _metadata(result)
        return "unregister", result_envelope("unregister", result, registry_id=rid, revision=rev)
    if command == "relation":
        if args.relation_command == "add":
            result = registry.add_relation(args.source, args.target, args.kind)
        elif args.relation_command == "remove":
            result = registry.remove_relation(args.source, args.target, args.kind)
        else:
            result = registry.relations(args.workflow_id)
        rid, rev = _metadata(result)
        return "relation.{}".format(args.relation_command), result_envelope("relation.{}".format(args.relation_command), result, registry_id=rid, revision=rev)
    if command == "query":
        if args.query_command == "list":
            result = registry.list_nodes(args.limit)
        elif args.query_command == "show":
            result = registry.show(args.workflow_id)
        else:
            result = registry.subtree(args.workflow_id, args.max_depth, args.max_nodes)
        rid, rev = _metadata(result)
        return "query.{}".format(args.query_command), result_envelope("query.{}".format(args.query_command), result, registry_id=rid, revision=rev, truncated=result.get("truncated"), gaps=result.get("gaps"))
    if command == "doctor":
        result = registry.doctor()
        status = result.get("status", "error")
        return "doctor", result_envelope("doctor", result, status=status, registry_id=result.get("registry_id"), revision=result.get("revision"), warnings=result.get("warnings"), gaps=result.get("gaps"))
    if command == "backup":
        result = registry.backup(args.destination)
        return "backup", result_envelope("backup", result, registry_id=registry._config()["registry_id"], revision=result.get("revision"))
    if command == "restore":
        result = registry.restore(args.source)
        return "restore", result_envelope("restore", result, registry_id=registry._config()["registry_id"], revision=result.get("revision"))
    if command == "export":
        result = registry.export(args.destination)
        return "export", result_envelope("export", result, registry_id=registry._config()["registry_id"], revision=result.get("revision"))
    raise RegistryError("不支持的命令")


def _human(command, envelope):
    data = envelope.get("data", {})
    status = envelope.get("status")
    messages = {
        "init": "中央登记簿已初始化",
        "register": "项目登记完成",
        "scan": "扫描完成",
        "reconcile": "补账完成",
        "repair": "项目位置修复完成",
        "unregister": "项目注销完成",
        "doctor": "中央登记簿检查完成",
        "backup": "中央登记簿备份完成",
        "restore": "中央登记簿恢复完成",
        "export": "中央登记簿导出完成",
    }
    if command.startswith("relation."):
        title = "关系操作完成"
    elif command.startswith("query."):
        title = "查询完成"
    else:
        title = messages.get(command, "操作完成")
    lines = ["{}（{}）".format(title, status)]
    if command == "scan":
        lines.append("候选 {} 个，未启用 {} 个，待补账 {} 个，冲突 {} 个。".format(
            len(data.get("candidates", [])), len(data.get("unenabled", [])), len(data.get("missing", [])), len(data.get("conflicts", []))))
    elif command.startswith("query.") and "items" in data:
        lines.append("返回 {} 项{}。".format(len(data["items"]), "，结果已截断" if envelope.get("truncated") else ""))
    elif command in ("backup", "restore", "export"):
        lines.append("目标：{}".format(data.get("destination", data.get("source", ""))))
    for gap in envelope.get("gaps", []):
        lines.append("缺口：{}".format(gap))
    for warning in envelope.get("warnings", []):
        lines.append("警告：{}".format(warning))
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
        command, envelope = _dispatch(args)
        if args.json:
            sys.stdout.write(json.dumps(envelope, ensure_ascii=False, sort_keys=True) + "\n")
        else:
            sys.stdout.write(_human(command, envelope))
        return 1 if envelope.get("status") == "partial" else 0
    except SystemExit:
        raise
    except (OSError, RegistryError, ValueError) as error:
        sys.stderr.write("操作失败：{}\n".format(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

