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


RETENTION_NOTICE = '请单独核对历史资料和留存授权，无需因警告重试迁移。'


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
    overview.add_argument('--offset', default=0, help='原样传入上页返回的 next_offset')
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
    locate = query_commands.add_parser('locate', help='按指定目录核对工作流身份，不扫描下级')
    locate.add_argument('project', type=Path)
    query_subtree = query_commands.add_parser("subtree")
    query_subtree.add_argument("workflow_id")
    query_subtree.add_argument("--max-depth", type=int, default=3)
    query_subtree.add_argument("--max-nodes", type=int, default=100)
    query_subtree.add_argument('--page-size', type=int, help='显式分页，每页最多 100 项，总范围由 --max-nodes 限定')
    for read in (overview, query_list, query_show, query_subtree):
        read.add_argument('--registry-only', action='store_true',
                          help='仅查中央登记信息，不打开项目身份文件。存在拒读节点时必须使用，续页时保留')
    query_subtree.add_argument('--cursor', help='按 next_cursor 续页，保留原范围和页大小。末页仍需核对截断和各页缺口')
    commands.add_parser("doctor", help="检查中央登记簿")
    policy_backup = commands.add_parser('backup-policy', help='本机登记簿自动备份与轮换')
    policy_backup.add_argument('action', choices=['show', 'on', 'off', 'cleanup-on', 'cleanup-off', 'retry', 'protect'],
                               help='查看、启停备份或清理、单独重试普通或保护备份')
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
    if command == 'backup-policy':
        points = registry.recovery_points
        if args.action in ('retry', 'protect'):
            result = points.create(protected=args.action == 'protect', explicit=True)
        else:
            result = dict(points.policy(args.action), directory=str(points.root), timezone='UTC')
    elif command == 'policy':
        result = registry.set_policy(args.action, args.project)
    elif command == 'auto-register':
        result = registry.automatic(args.project)
    elif command == 'migrate.plan':
        result = registry_migration.plan(registry, args.source, args.project)
    elif args.command == 'migrate':
        result = registry_migration.execute(registry, args.migration_command, source=getattr(args, 'source', None),
            projects=getattr(args, 'project', ()), fingerprint=getattr(args, 'plan_fingerprint', None),
            transaction=getattr(args, 'transaction', None), writers_stopped=getattr(args, 'writers_stopped', False))
        # 仅调整终态回执的资料建议，保留原事务日志和首次预检结果。
        if result.get('state') in ('completed', 'rolled_back') and result.get('warnings'):
            result = dict(result, warnings=[
                dict(w, recovery=RETENTION_NOTICE)
                if isinstance(w, dict) and w.get('code') == 'evidence_retention_expired' and 'recovery' in w else w
                for w in result['warnings']
            ])
    elif args.command in ('adopt', 'reconcile'):
        items, gaps = [], []
        with registry.recovery_points.batch():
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
        result = registry.overview(args.limit, args.offset, args.revision, registry_only=args.registry_only)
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
        result = registry.list_nodes(args.limit, registry_only=args.registry_only)
    elif command == "query.show":
        result = registry.show(args.workflow_id, registry_only=args.registry_only)
    elif command == 'query.locate':
        result = registry.locate(args.project)
    elif command == "query.subtree":
        result = registry.subtree(args.workflow_id, args.max_depth, args.max_nodes,
                                  page_size=args.page_size, cursor=args.cursor, registry_only=args.registry_only)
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
    if registry.recovery_points.last_result:
        result = dict(result, backup_result=registry.recovery_points.last_result)
    if registry.recovery_points.warnings:
        result = dict(result, warnings=result.get('warnings', []) + registry.recovery_points.warnings)
    blocking_warnings = [warning for warning in result.get("warnings", [])
                         if not isinstance(warning, dict) or warning.get("code") != "stale_backup"]
    status = "error" if result.get("status") == "error" else "partial" if (
        result.get("gaps") or blocking_warnings or result.get("truncated") or result.get("status") == "partial") else "ok"
    return command, result_envelope(command, result, status=status, registry_id=result.get("registry_id"),
                                   revision=result.get("revision"), warnings=result.get("warnings"),
                                   truncated=result.get("truncated", False), gaps=result.get("gaps"))


def _migration_summary(data, warnings):
    state = data['state']
    title = {'completed': '迁移已完成', 'rolled_back': '迁移已回退',
             'prepared': '迁移尚未完成', 'rolling_back': '迁移回退尚未完成'}[state]
    progress = '回退进度' if state in ('rolling_back', 'rolled_back') else '迁移进度'
    notice = '，另有 {} 条警告'.format(len(warnings)) if warnings else ''
    lines = ['{}，{} {}/{}{}。'.format(title, progress, data['processed'], data['total'], notice),
             '事务 {transaction}  {state}'.format(**data)]
    if state in ('prepared', 'rolling_back'):
        action = '选择续办或回退' if state == 'prepared' else '继续回退'
        lines.append('请保持停写，核对事务和授权后{}。进度计数仅供参考。'.format(action))
    elif warnings:
        lines.append(RETENTION_NOTICE)
    return lines


def _subtree_summary(data, truncated, gaps):
    count = len(data['items'])
    cursor = data['next_cursor']
    multiple_pages = count < data['selected_count']
    parts = ['本页返回 {} 项'.format(count)]
    if multiple_pages:
        parts.append('本次选中 {} 项'.format(data['selected_count']))
        parts.append('仍有下一页' if cursor else '已到末页')
    if truncated:
        parts.append('受节点数或深度限制，范围已截断（子树共 {} 项）'.format(data['total']))
    if any(gap['code'] != 'subtree_truncated' for gap in gaps):
        parts.append('本页有缺口')
    lines = ['，'.join(parts) + '。']
    if cursor:
        lines.append('保留原范围和页大小，继续查询下一页，请追加 --cursor ' + cursor)
    elif multiple_pages:
        lines.append('请合并各页结果，核对各页缺口后再判断覆盖范围。')
    return lines


def _summary(command, envelope):
    data = envelope.get("data", {})
    status = envelope.get("status")
    if status == 'error' and (command != 'doctor' or 'checked_layers' not in data):
        return ['操作未完成（失败）']
    if command.startswith('migrate.') and 'transaction' in data:
        return _migration_summary(data, envelope['warnings'])
    if command == 'query.subtree':
        return _subtree_summary(data, envelope['truncated'], envelope['gaps'])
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
    lines = []
    if command == 'register':
        title = {'registered': '新增登记', 're-registered': '重新登记', 'updated': '登记已更新',
                 'unchanged': '登记无变化'}.get(data.get('status'), '项目登记')
    elif command == 'doctor':
        labels = dict(central_registry='中央登记簿', relations='登记关系', permissions='权限', backups='备份',
                      project_workflow_records='项目本地记录', work_items='工作项',
                      historical_evidence_content='历史证据正文', report_date_window='报告日期窗口')
        for title, key in [('本次检查范围', 'checked_layers'), ('未检查范围', 'omitted_layers')]:
            layers = '、'.join(labels.get(layer, layer) for layer in data.get(key, []))
            lines.append(title + '：' + (layers or '无'))
        if status == 'error':
            return ['操作未完成（失败）'] + lines
        lines.append('结论仅适用于：中央登记簿层')
        if data.get('recovery'):
            lines.append(data['recovery'])
        title = '中央登记簿检查完成'
    elif command.startswith("relation."):
        title = "关系操作完成"
    elif command.startswith("query."):
        title = "查询完成"
    else:
        title = messages.get(command, "操作完成")
    return ["{}（{}）".format(title, {"ok": "成功", "partial": "部分完成"}[status])] + lines


def _human(command, envelope):
    data = envelope.get('data', {})
    lines = _summary(command, envelope)
    if data.get('backup_result', {}).get('notice'):
        lines.append(data['backup_result']['notice'])
    if data.get('project_reachability') == 'not_checked':
        lines.append('仅查询中央登记信息，未核对项目身份和可达性。续页请保留 --registry-only。')
    if command == 'migrate.plan' and 'plan_fingerprint' in data:
        lines.append('整库计划 {}，{}'.format(data['plan_fingerprint'], '可执行' if data['can_apply'] else '不可执行'))
        lines.append('预计合并后登记 {projected_projects} 项，保留关系 {projected_edges} 条'.format(**data))
    elif command == 'migrate.status' and data.get('state') == 'idle':
        lines.append('当前没有待处理的迁移。查询历史结果请指定 --transaction 事务号。')
    if command == 'backup-policy' and 'enabled' in data:
        lines.append('自动备份{}，自动清理{}，按 UTC 保留。仅备份登记簿。目录 {}'.format(
            '开启' if data['enabled'] else '关闭', '开启' if data['cleanup'] else '关闭', data['directory']))
    if command == 'backup-policy' and 'destination' in data:
        lines.append('已核验恢复点 ' + data['destination'])
    if command in ('init', 'doctor') and data.get('automatic'):
        info = data['automatic']
        lines.append('登记簿自动备份 {}，占用 {} 字节，当前修订{}。仅备份登记簿，关闭用 backup-policy off。'.format(
            info['directory'], info['bytes'], '已覆盖' if info['covered'] else '未覆盖，可单独执行 backup-policy retry'))
    if command == 'policy' and data:
        lines.append('自动登记' + ('已开启' if data['enabled'] else '已关闭'))
        lines.extend('排除 ' + entry for entry in data['excluded'])
    if data.get('status') == 'skipped':
        lines.append('已跳过登记，' + data['reason'])
    if command == 'overview' and data:
        lines.append('共 {} 项，本页 {} 项，独立项目 {} 项，版本 {}'.format(data['total'], data['listed'], data['independent_count'], data['revision']))
        if data['truncated']:
            suffix = ' --registry-only' if data.get('project_reachability') == 'not_checked' else ''
            lines.append('续查 --offset {} --revision {}{}'.format(data['next_offset'], data['revision'], suffix))
    if command == "scan":
        lines.append("候选 {} 个，未启用 {} 个，待补账 {} 个，冲突 {} 个。".format(
            len(data.get("candidates", [])), len(data.get("unenabled", [])), len(data.get("missing", [])), len(data.get("conflicts", []))))
    elif command == 'query.list' and 'items' in data:
        lines.append("返回 {} 项{}。".format(len(data["items"]), "，结果已截断" if envelope.get("truncated") else ""))
    elif command in ("backup", "restore", "export"):
        lines.append("目标：{}".format(data.get("destination", data.get("source", ""))))
    gaps = ['缺口：' + _detail(gap) for gap in envelope.get('gaps', [])]
    if command == 'query.subtree':
        lines.extend(gaps)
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
    if command != 'query.subtree':
        lines.extend(gaps)
    for warning in envelope.get("warnings", []):
        # 同一建议在迁移摘要中只展示一次。
        if command.startswith('migrate.') and isinstance(warning, dict) and warning.get('recovery') == RETENTION_NOTICE:
            warning = dict(warning, recovery=None)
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
