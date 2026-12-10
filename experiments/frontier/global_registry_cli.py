"""全局工作流登记簿 CLI；默认中文输出，``--json`` 输出稳定 envelope。"""

from __future__ import annotations

import argparse
import json
import sys
import sqlite3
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


def _command(args):
    suffix = getattr(args, "query_command", None) or getattr(args, "relation_command", None)
    return args.command + ("." + suffix if suffix else "")


def _dispatch(args):
    registry = GlobalRegistry(args.registry_home)
    command = _command(args)
    if args.command == "reconcile":
        items, gaps = [], []
        for project in args.project:
            try:
                items.append(registry.reconcile(project))
            except (OSError, ValueError, sqlite3.Error) as error:
                gaps.append({"code": "reconcile_failed", "path": str(project), "message": str(error)})
        result = dict(items[-1] if items else {}, items=items, gaps=gaps,
                      status="partial" if items and gaps else "error" if gaps else "ok")
    elif args.command == "init":
        result = registry.init()
    elif args.command == "register":
        result = registry.register(args.project, args.display_name)
    elif args.command == "scan":
        result = registry.scan(args.root, args.max_depth, args.max_nodes)
    elif args.command == "repair":
        result = registry.repair(args.project)
    elif args.command == "unregister":
        result = registry.unregister(args.workflow_id, args.reason)
    elif command == "relation.add":
        result = registry.add_relation(args.source, args.target, args.kind)
    elif command == "relation.remove":
        result = registry.remove_relation(args.source, args.target, args.kind)
    elif command == "relation.list":
        result = registry.relations(args.workflow_id)
    elif command == "query.list":
        result = registry.list_nodes(args.limit)
    elif command == "query.show":
        result = registry.show(args.workflow_id)
    elif command == "query.subtree":
        result = registry.subtree(args.workflow_id, args.max_depth, args.max_nodes)
    elif args.command == "doctor":
        result = registry.doctor()
    elif args.command == "backup":
        result = registry.backup(args.destination)
    elif args.command == "restore":
        result = registry.restore(args.source)
    elif args.command == "export":
        result = registry.export(args.destination)
    else:
        raise RegistryError("不支持的命令")
    status = "error" if result.get("status") == "error" else "partial" if (
        result.get("gaps") or result.get("warnings") or result.get("truncated") or result.get("status") == "partial") else "ok"
    return command, result_envelope(command, result, status=status, registry_id=result.get("registry_id"),
                                   revision=result.get("revision"), warnings=result.get("warnings"),
                                   truncated=result.get("truncated", False), gaps=result.get("gaps"))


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
    lines = ["{}（{}）".format(title if status != "error" else "操作未完成", {"ok": "成功", "partial": "部分完成", "error": "失败"}[status])]
    if command == "scan":
        lines.append("候选 {} 个，未启用 {} 个，待补账 {} 个，冲突 {} 个。".format(
            len(data.get("candidates", [])), len(data.get("unenabled", [])), len(data.get("missing", [])), len(data.get("conflicts", []))))
    elif command.startswith("query.") and "items" in data:
        lines.append("返回 {} 项{}。".format(len(data["items"]), "，结果已截断" if envelope.get("truncated") else ""))
    elif command in ("backup", "restore", "export"):
        lines.append("目标：{}".format(data.get("destination", data.get("source", ""))))
    for item in data.get("items", data.get("candidates", [])):
        lines.append("{}  {}  {}".format(item.get("workflow_id", "待建立身份"), item.get("display_name", ""), item.get("path", "")))
    if "item" in data:
        lines.append(json.dumps(data["item"], ensure_ascii=False, sort_keys=True))
    for edge in data.get("edges", []):
        lines.append("{} —{}→ {}".format(edge["source"], edge["kind"], edge["target"]))
    for gap in envelope.get("gaps", []):
        lines.append("缺口：{}".format(gap))
    for warning in envelope.get("warnings", []):
        lines.append("警告：{}".format(warning))
    return "\n".join(lines) + "\n"


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        command, envelope = _dispatch(args)
    except (OSError, ValueError, sqlite3.Error) as error:
        command = _command(args)
        envelope = result_envelope(command, status="error", gaps=[{"code": "operation_failed", "message": str(error)}])
        sys.stderr.write("操作失败：{}\n".format(error))
    if args.json:
        sys.stdout.write(json.dumps(envelope, ensure_ascii=False, sort_keys=True) + "\n")
    else:
        sys.stdout.write(_human(command, envelope))
    return {"ok": 0, "partial": 1, "error": 2}[envelope["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
