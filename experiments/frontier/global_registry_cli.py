"""全局工作流登记簿 CLI；默认中文输出，``--json`` 输出稳定 envelope。"""

from __future__ import annotations

import argparse
import json
import sys
import sqlite3
from pathlib import Path

try:
    from . import registry_migration
    from .global_registry import GlobalRegistry, RegistryError, result_envelope
except ImportError:
    import registry_migration
    from global_registry import GlobalRegistry, RegistryError, result_envelope


class RegistryParser(argparse.ArgumentParser):
    def error(self, message):
        if '--json' in message or '--registry-home' in message:
            message = '全局选项 --json 和 --registry-home 请放在子命令前'
        elif 'invalid int value' in message:
            message = message.split(':')[0] + ' 需要整数'
        self.print_usage(sys.stderr)
        self.exit(2, '参数错误：{}\n'.format(message))


def _parser():
    parser = RegistryParser(description=__doc__, epilog='示例：python3 global_registry_cli.py --json query list')
    parser.add_argument("--registry-home", type=Path, help="用户级中央登记簿目录")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="显式初始化中央登记簿")
    policy = commands.add_parser('policy', help='查看或修改本机自动登记策略')
    policy.add_argument('action', choices=['show', 'on', 'off', 'exclude', 'include'])
    policy.add_argument('project', type=Path, nargs='?', help='需要排除或恢复登记的项目')
    automatic = commands.add_parser('auto-register', help='按本机策略登记本次写入的项目')
    automatic.add_argument('project', type=Path)
    adopt = commands.add_parser('adopt', help='登记明确选定的项目，拒绝库切换和复活')
    adopt.add_argument('project', nargs='+', type=Path)
    migration = commands.add_parser('migrate', help='预览和切换完整独立 SQLite 库')
    operations = migration.add_subparsers(dest='migration_command', required=True)
    for action in ('plan', 'apply', 'status', 'resume', 'rollback'):
        operation = operations.add_parser(action)
        if action in ('plan', 'apply'):
            operation.add_argument('--source', type=Path, required=True, help='授权读取的旧 SQLite 文件')
            operation.add_argument('--project', action='append', default=[], type=Path, help='逐项指定获准核对的项目目录')
        else:
            operation.add_argument('--transaction', help='事务号，默认当前未完成事务')
        if action == 'apply':
            operation.add_argument('--plan-fingerprint', required=True, help='确认已核对的整库计划')
        if action not in ('plan', 'status'):
            operation.add_argument('--writers-stopped', action='store_true', required=True, help='确认旧程序及其他写入器已经停写')
    overview = commands.add_parser('overview', help='查看登记项目和显式关系')
    overview.add_argument('--limit', type=int, default=100, help='每页项目数，最多 100')
    overview.add_argument('--offset', type=int, default=0, help='下一页起点')
    overview.add_argument('--revision', type=int, help='续查时传入首次查询版本')
    rename = commands.add_parser('rename', help='修改中央展示名')
    rename.add_argument('workflow_id', help='项目身份')
    rename.add_argument('name', help='新展示名')
    register = commands.add_parser("register", help="登记一个项目")
    register.add_argument("project", type=Path, help='已存在工作流的项目目录')
    register.add_argument("--name", dest="display_name", help='中央展示名，保留项目身份')
    register.add_argument('--confirm-revive', type=int, help='确认恢复保留关系，传入预览的中央版本')
    scan = commands.add_parser("scan", help="只读扫描显式根目录")
    scan.add_argument("root", type=Path, nargs="+", help='明确授权的扫描根目录')
    scan.add_argument("--max-depth", type=int, default=5, help='最大扫描深度，默认 5')
    scan.add_argument("--max-nodes", type=int, default=1000, help='最多访问目录数，默认 1000')
    reconcile = commands.add_parser("reconcile", help="显式补账项目")
    reconcile.add_argument("project", type=Path, nargs="+")
    repair = commands.add_parser("repair", help="修复已移动项目的当前位置")
    repair.add_argument("project", type=Path)
    unregister = commands.add_parser("unregister", help="写入项目墓碑")
    unregister.add_argument("workflow_id")
    unregister.add_argument("--reason", default="")
    relation = commands.add_parser("relation", help="管理显式关系")
    relation_commands = relation.add_subparsers(dest="relation_command", required=True)
    reparent = relation_commands.add_parser('reparent', help='核对原父节点并原子换父')
    reparent.add_argument('target', help='子项目身份')
    reparent.add_argument('expected', help='原父项目身份')
    reparent.add_argument('replacement', help='新父项目身份')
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
    suffix = getattr(args, 'migration_command', None) or getattr(args, "query_command", None) or getattr(args, "relation_command", None)
    return args.command + ("." + suffix if suffix else "")


def _dispatch(args):
    registry = GlobalRegistry(args.registry_home)
    command = _command(args)
    if command == 'policy':
        result = registry.set_policy(args.action, args.project)
    elif command == 'auto-register':
        result = registry.automatic(args.project)
    elif command == 'migrate.plan':
        result = registry_migration.plan(registry, args.source, args.project)
    elif args.command == 'migrate':
        result = registry_migration.execute(registry, args.migration_command, source=getattr(args, 'source', None),
            projects=getattr(args, 'project', ()), fingerprint=getattr(args, 'plan_fingerprint', None),
            transaction=getattr(args, 'transaction', None), writers_stopped=getattr(args, 'writers_stopped', False))
    elif args.command in ('adopt', 'reconcile'):
        items, gaps = [], []
        for project in dict.fromkeys(args.project):
            try:
                if args.command == 'adopt':
                    result = registry.automatic(project)
                    if result['status'] == 'skipped':
                        raise RegistryError(result['reason'])
                    items.append(result)
                else:
                    items.append(registry.reconcile(project))
            except (OSError, ValueError, sqlite3.Error) as error:
                gaps.append({"code": "reconcile_failed", "path": str(project), "message": str(error)})
        result = dict(items[-1] if items else {}, items=items, gaps=gaps,
                      status="partial" if items and gaps else "error" if gaps else "ok")
    elif args.command == "init":
        result = registry.init()
    elif args.command == "register":
        result = registry.register_checked(args.project, args.display_name, args.confirm_revive)
    elif command == 'overview':
        result = registry.overview(args.limit, args.offset, args.revision)
    elif command == 'rename':
        result = registry.rename(args.workflow_id, args.name)
    elif command == 'relation.reparent':
        result = registry.reparent(args.target, args.expected, args.replacement)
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
    if command == 'register':
        title = {'registered': '新增登记', 're-registered': '重新登记', 'updated': '登记已更新',
                 'unchanged': '登记无变化'}.get(data.get('status'), '项目登记')
    elif command.startswith("relation."):
        title = "关系操作完成"
    elif command.startswith("query."):
        title = "查询完成"
    else:
        title = messages.get(command, "操作完成")
    lines = ["{}（{}）".format(title if status != "error" else "操作未完成", {"ok": "成功", "partial": "部分完成", "error": "失败"}[status])]
    if command == 'migrate.plan' and 'plan_fingerprint' in data:
        lines.append('整库计划 {}，{}'.format(data['plan_fingerprint'], '可执行' if data['can_apply'] else '不可执行'))
        lines.append('预计合并后登记 {projected_projects} 项，保留关系 {projected_edges} 条'.format(**data))
    elif command == 'migrate.status' and data.get('state') == 'idle':
        lines.append('当前没有待处理的迁移。查询历史结果请指定 --transaction 事务号。')
    elif command.startswith('migrate.') and 'transaction' in data:
        lines.append('事务 {transaction}  {state}  {processed}/{total}'.format(**data))
    if command == 'policy' and data:
        lines.append('自动登记' + ('已开启' if data['enabled'] else '已关闭'))
        lines.extend('排除 ' + entry for entry in data['excluded'])
    if data.get('status') == 'skipped':
        lines.append('已跳过登记，' + data['reason'])
    if command == 'overview' and data:
        lines.append('共 {} 项，本页 {} 项，独立项目 {} 项，版本 {}'.format(data['total'], data['listed'], data['independent_count'], data['revision']))
        if data['truncated']:
            lines.append('续查 --offset {} --revision {}'.format(data['next_offset'], data['revision']))
    if command == "scan":
        lines.append("候选 {} 个，未启用 {} 个，待补账 {} 个，冲突 {} 个。".format(
            len(data.get("candidates", [])), len(data.get("unenabled", [])), len(data.get("missing", [])), len(data.get("conflicts", []))))
    elif command.startswith("query.") and "items" in data:
        lines.append("返回 {} 项{}。".format(len(data["items"]), "，结果已截断" if envelope.get("truncated") else ""))
    elif command in ("backup", "restore", "export"):
        lines.append("目标：{}".format(data.get("destination", data.get("source", ""))))
    for item in data.get("items", data.get("candidates", [])):
        detail = item.get('item', item)
        label = {'blocked': '阻断', 'reuse': '复用', 'add': '新增', 'unenabled': '未显式启用',
                 'registered': '已登记', 'unregistered': '待登记', 'independent_network': '独立网络',
                 'detached': '已退出', 'updated': '更新', 'unchanged': '无变化'}.get(item.get('status'), item.get('status', ''))
        lines.append('{}  {}  {}  {}  {}'.format(detail.get('workflow_id') or '待建立身份', detail.get('display_name', ''),
                     detail.get('path', ''), detail.get('workflow_version') or '版本未知',
                     '独立项目' if detail.get('independent') else label))
    if "item" in data:
        item = data['item']
        lines.append('{display_name}  {workflow_id}  {path}'.format(**item))
    for edge in data.get("edges", []):
        lines.append("{} —{}→ {}".format(edge["source"], edge["kind"], edge["target"]))
    for gap in envelope.get("gaps", []):
        lines.append('缺口：' + _detail(gap))
    for warning in envelope.get("warnings", []):
        lines.append('警告：' + _detail(warning))
    return "\n".join(lines) + "\n"


def _detail(value):
    if not isinstance(value, dict):
        return str(value)
    return ' '.join(str(value[key]) for key in ('path', 'workflow_id', 'message', 'code', 'recovery') if value.get(key))


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        command, envelope = _dispatch(args)
    except (OSError, ValueError, sqlite3.Error) as error:
        command = _command(args)
        data = {'can_apply': False} if command == 'migrate.plan' else {}
        envelope = result_envelope(command, data, status="error", gaps=[{"code": "operation_failed", "message": str(error)}])
        sys.stderr.write("操作失败：{}\n".format(error))
    if args.json:
        sys.stdout.write(json.dumps(envelope, ensure_ascii=False, sort_keys=True) + "\n")
    else:
        sys.stdout.write(_human(command, envelope))
    return {"ok": 0, "partial": 1, "error": 2}[envelope["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
