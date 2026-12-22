"""轻量实验入口：接入项目、本地记录、按日期汇总、退出关联。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import date, timedelta
from pathlib import Path
import sys
import tempfile

if __package__:
    from . import activity_closeout, light_report, node_workflow
    from .storage_common import RevisionConflict, mutated
else:
    import activity_closeout
    import light_report
    import node_workflow
    from storage_common import RevisionConflict, mutated


@node_workflow._idle_binding_write
def connect(project, registry=None, parent=None, node_id=None):
    """显式接入 SQLite 关系；重复调用不清空数据库，不改变已有身份。"""
    if parent is not None:
        with node_workflow.idle_project(Path(parent).resolve()):
            return _connect(project, registry, parent, node_id)
    return _connect(project, registry, parent, node_id)


def _connect(project, registry, parent, node_id):
    project = Path(project).resolve()
    if not (project / ".agent-workflow").is_dir():
        raise ValueError("请先为项目准备原有 .agent-workflow 工作流")
    config_path = project / node_workflow.IDENTITY
    if config_path.is_symlink():
        raise ValueError("节点身份文件不能是符号链接")
    existing = node_workflow.binding(project) if config_path.exists() else None
    if (project / node_workflow.NODE_BACKUP).exists():
        raise ValueError("备份不能接入为活动节点")
    identifier = node_id.strip() if node_id is not None else (existing or {}).get("node_id", project.name)
    if not identifier:
        raise ValueError("节点身份不能为空")
    if existing and existing["node_id"] != identifier:
        raise ValueError("拒绝覆盖已有节点身份")
    if existing and existing.get("registry") and existing.get("backend", "file") != "sqlite":
        raise ValueError("已有节点使用非 SQLite 关系库，请先单独处理迁移；不会覆盖配置")
    parent_config = None
    if parent is not None:
        parent = Path(parent).resolve()
        parent_config = node_workflow.binding(parent)
        if (not parent_config.get("network_enabled") or not parent_config.get("registry") or
                parent_config.get("backend", "file") != "sqlite"):
            raise ValueError("上级节点尚未接入 SQLite 关系库")
    selected = registry or (parent_config or {}).get("registry") or (existing or {}).get("registry")
    if selected is None:
        raise ValueError("首次接入根节点需要 --registry；子节点可使用 --parent 继承关系库")
    if Path(selected).is_symlink():
        raise ValueError("关系库不能是符号链接")
    registry = Path(selected).resolve()
    for config in (existing, parent_config):
        if config and config.get("registry") and Path(config["registry"]).resolve() != registry:
            raise ValueError("现有节点或上级使用不同关系库，拒绝覆盖")
    if not registry.exists():
        if (existing and existing.get("registry")) or parent_config:
            raise ValueError("已配置的关系库不存在，拒绝创建空库替代")
        node_workflow.network_initialize(registry, "sqlite")
    parent_id = parent_config["node_id"] if parent_config else None
    store = node_workflow.registry_factory(registry, "sqlite")
    try:
        current = store.snapshot()
        node = {"id": identifier, "locator": str(project)}
        registered = next((value for value in current["nodes"] if value["id"] == identifier), None)
        if registered is not None and registered != node:
            raise ValueError("节点身份已在其他路径登记，请显式指定另一 --node-id")
        if any(value["locator"] == str(project) and value["id"] != identifier for value in current["nodes"]):
            raise ValueError("当前路径已使用另一节点身份登记")
        if parent_config and {"id": parent_id, "locator": str(parent)} not in current["nodes"]:
            raise ValueError("上级节点在关系库中尚未正确登记")
        edge = {"source": parent_id, "target": identifier, "kind": "contains"}
        additions = [edge] if parent_id and edge not in current["edges"] else []
        mutated(current, current["revision"], upsert_nodes=[node], add_edges=additions)
        if registered == node and not additions and existing and existing.get("network_enabled"):
            return {"status": "unchanged", "node_id": identifier, "registry_revision": current["revision"]}
        if registry.name == 'registry.sqlite3' and (registry.parent / 'config.json').exists():
            if registered != node or not existing or not existing.get('network_enabled'):
                raise ValueError('请先显式登记项目，再建立中央关系')
            revision = store.apply(current['revision'], add_edges=additions)
            return {'status': 'joined', 'node_id': identifier, 'registry_revision': revision}
    finally:
        store.close()
    node_workflow.initialize_node(project, identifier)
    node_workflow.enable(project, registry, "sqlite")
    for attempt in range(3):
        try:
            return node_workflow.join(project, parent_id)
        except RevisionConflict:
            if attempt == 2:
                raise ValueError("关系库正在被其他操作更新，请重试相同接入命令")


def record(project, item_id, activity_date, summary, status, evidence,
           line_start, line_end, activity_id=None):
    """仅写当前工作项；从参数创建活动和证据，不依赖节点关系。"""
    project = Path(project).resolve()
    try:
        normalized_date = date.fromisoformat(activity_date).isoformat()
    except (ValueError, TypeError) as error:
        raise ValueError("活动日期必须使用 YYYY-MM-DD 格式") from error
    if normalized_date != activity_date:
        raise ValueError("活动日期必须使用 YYYY-MM-DD 格式")
    relative = Path(evidence)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("证据必须是项目内相对路径，且不能包含 ..")
    if relative.name == ".state.json":
        raise ValueError("请引用独立的进展或验证证据，不能把活动状态文件作为自身证据")
    if (not relative.parts or relative.parts[0] != ".agent-workflow" or
            relative.suffix != ".md"):
        raise ValueError("活动证据必须是 .agent-workflow 内的 Markdown 结论；原始文件按 evidence/ 授权规则保留")
    ref = activity_closeout.evidence_ref(project, relative.as_posix(),
                                        line_start=line_start, line_end=line_end, hash_scope="lines")
    payload = {"date": normalized_date, "summary": summary.strip(), "status": status, "evidence_refs": [ref]}
    if activity_id is None:
        # ID 不随证据正文变化，重试时证据变更会被判为冲突，避免静默重复记账。
        identity = dict(payload, evidence_refs=[{key: value for key, value in ref.items() if key != "sha256"}])
        serialized = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        activity_id = "activity-" + hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:24]
    payload["id"] = activity_id
    return activity_closeout.append_activity(project, item_id, payload)


def week_range(week, today=None):
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    if week == "last":
        monday -= timedelta(days=7)
    elif week != "this":
        raise ValueError("周范围必须是 this 或 last")
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


class _Once(argparse.Action):
    """拒绝拼接命令时用后一个目标或生命周期静默覆盖前一个。"""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f'{option_string} 参数重复，请只指定一次')
        if self.dest == 'project' and not values.strip():
            parser.error('项目目录不能为空，请明确指定工作空间根目录')
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    attach = commands.add_parser("connect", help="把当前项目接入 SQLite 节点关系")
    attach.add_argument("--project", type=Path, default=Path.cwd(), help="项目目录，默认当前目录")
    attach.add_argument("--registry", type=Path, help="SQLite 关系库；根节点首次接入必须指定")
    attach.add_argument("--parent", type=Path, help="已接入的上级项目目录，自动继承其关系库")
    attach.add_argument("--node-id", help="首次登记的节点身份，默认目录名；已有身份不可覆盖")
    local = commands.add_parser("record", help="只向当前工作项追加活动，无需接入网络")
    local.add_argument("--project", type=Path, default=Path.cwd(), help="项目目录，默认当前目录")
    local.add_argument("--item", required=True, help="已有工作项 ID")
    local.add_argument("--id", help="活动唯一 ID；省略时根据规范化内容生成，重试不重复")
    local.add_argument("--date", required=True, help="实际活动日期 YYYY-MM-DD，不从日志推断")
    local.add_argument("--summary", required=True, help="本次活动的事实摘要")
    local.add_argument("--status", required=True, choices=sorted(activity_closeout.ACTIVITY_STATUSES), help="本次活动状态，不更改工作项生命周期")
    local.add_argument("--evidence", required=True, help=".agent-workflow 内 Markdown 结论的项目相对路径")
    local.add_argument("--line-start", required=True, type=int, help="证据起始行，包含该行")
    local.add_argument("--line-end", required=True, type=int, help="证据结束行，包含该行")
    review = commands.add_parser('handoff', help='只读核对组合包、工作项、父链及近期依据')
    review.add_argument('--project', action=_Once, required=True, help='已授权工作空间根目录')
    review.add_argument('--item', action=_Once, required=True, help='指定工作项 ID')
    finish = commands.add_parser('closeout', help='一次保存进展、验证与活动，按同一操作标识续办')
    finish.add_argument('--expect-handoff', action=_Once, help='跨端保存前比对 handoff 返回的快照')
    finish.add_argument('--access', action=_Once, choices=('read-only', 'write'), help='本次已核实的权限，跨端保存须明确为 write')
    finish.add_argument('--source-package', action=_Once, help='交出方已核实的完整包内容摘要')
    finish.add_argument('--writers-stopped', action='count', help='已确认原端停写，程序无法探测其他客户端')
    finish.add_argument('--project', action=_Once, help='项目目录，跨端须明确指定，单端默认当前目录')
    finish.add_argument('--item', action=_Once, required=True, help='已有工作项 ID')
    finish.add_argument('--operation-id', action=_Once, required=True, help='同一次工作重用，独立复做换用新标识')
    finish.add_argument('--date', action=_Once, required=True, help='实际活动日期 YYYY-MM-DD')
    finish.add_argument('--summary', action=_Once, required=True, help='本次工作事实与依据')
    finish.add_argument('--status', action=_Once, required=True, choices=sorted(activity_closeout.ACTIVITY_STATUSES), help='活动状态')
    finish.add_argument('--test', action='append', default=[], help='实际验证与限制，可重复')
    finish.add_argument('--set-status', action=_Once, choices=sorted(activity_closeout.ACTIVITY_STATUSES), help='明确调整工作项生命周期')
    finish.add_argument('--reason', action=_Once, help='重开或阻塞原因')
    report = commands.add_parser("report", help="按起止日期只读汇总当前节点及下级活动")
    report.add_argument("--project", type=Path, default=Path.cwd(), help="发起汇总的节点目录")
    report.add_argument("--source-root", required=True, type=Path, help="本次授权读取的项目共同根目录")
    report.add_argument("--start", help="开始日期 YYYY-MM-DD，包含当天；与 --end 同用")
    report.add_argument("--end", help="结束日期 YYYY-MM-DD，包含当天")
    report.add_argument("--week", choices=("this", "last"), help="本周/上周，按本机日期计算周一至周日；不与起止日期混用")
    report.add_argument("--scope", choices=("self", "subtree"), default="subtree", help="self 仅当前项目且无需接入关系库；默认 subtree 包含下级")
    report.add_argument("--deny", action="append", default=[], help="拒绝读取的节点身份，可重复")
    report.add_argument("--max-nodes", type=int, default=100, help="最多读取的节点数，默认 100，其他节点显示为缺口")
    report.add_argument("--max-depth", type=int, default=10, help="最多读取的层数，默认 10，当前节点为第 0 层")
    destination = report.add_mutually_exclusive_group()
    destination.add_argument("--output", type=Path, help="报告文件，须在来源根外且不覆盖已知来源或关系资料；默认输出到终端")
    destination.add_argument("--save", action="store_true", help="自动保存到独立临时报告目录，仅输出路径和覆盖统计，避免加载全文")
    detach = commands.add_parser("leave", help="退出关联，保留单节点工作流和活动")
    detach.add_argument("--project", type=Path, default=Path.cwd(), help="项目目录，默认当前目录")
    args = parser.parse_args(argv)
    try:
        if args.command == "connect":
            result = connect(args.project, args.registry, args.parent, args.node_id)
            sys.stdout.write("项目已接入：{}（{}）\n".format(result["node_id"], result["status"]))
        elif args.command == 'handoff':
            if __package__:
                from . import handoff
            else:
                import handoff
            print(json.dumps(handoff.inspect(args.project, args.item), ensure_ascii=False, indent=2))
        elif args.command == 'closeout':
            if (args.writers_stopped or 0) > 1:
                raise ValueError('交接参数重复，请核对本次唯一的授权范围、来源和快照')
            if args.project is None and (args.access is not None or args.expect_handoff is not None or
                                         args.source_package is not None or args.writers_stopped):
                raise ValueError('跨端收口须用 --project 明确指定工作空间根目录')
            result = activity_closeout.closeout(args.project or Path.cwd(), args.item, args.operation_id, args.date,
                                                args.summary, args.status, args.test, args.set_status, args.reason,
                                                expected_handoff=args.expect_handoff,
                                                access=args.access,
                                                source_package=args.source_package,
                                                writers_stopped=bool(args.writers_stopped))
            try:
                print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
            except BrokenPipeError:
                # 阻止解释器退出时再次刷新断开的管道，调用方可按原操作核对。
                with open(os.devnull, 'w') as sink:
                    os.dup2(sink.fileno(), sys.stdout.fileno())
                print('本地收口已保存，输出管道中断，请用相同操作标识核对结果', file=sys.stderr)
                return 2
        elif args.command == "record":
            result = record(args.project, args.item, args.date, args.summary, args.status,
                            args.evidence, args.line_start, args.line_end, args.id)
            sys.stdout.write("本地活动已记录：{}（{}）\n".format(result["record"]["id"], result["status"]))
        elif args.command == "leave":
            result = node_workflow.leave(args.project)
            if result["status"] == "partial":
                sys.stdout.write("退出关联未完成，本地工作流保留：{}（partial）\n".format(result["node_id"]))
                sys.stderr.write("关系清理尚未完成：{}\n".format(result.get("error", "未知原因")))
                return 2
            sys.stdout.write("项目已退出关联，本地工作流保留：{}（{}）\n".format(result["node_id"], result["status"]))
        else:
            if args.week:
                if args.start or args.end:
                    raise ValueError("--week 不能与 --start/--end 同用")
                args.start, args.end = week_range(args.week)
            if not args.start or not args.end:
                raise ValueError("请提供 --week 或完整的 --start/--end")
            if args.save:
                light_report._outside(Path(tempfile.gettempdir()) / "frontier-report", args.source_root)
            if args.output is not None:
                light_report._outside(args.output, args.source_root)
            result, report = light_report.generate(args.project, args.source_root, args.deny,
                                                  args.start, args.end, args.max_nodes, args.max_depth, args.scope)
            if args.save:
                light_report._outside(Path(tempfile.gettempdir()) / "frontier-report", args.source_root,
                                      result.get("_registry"), result.get("_sources", ()))
                args.output = Path(tempfile.mkdtemp(prefix="agent-workflow-report-")) / "report.md"
            if args.output is None:
                sys.stdout.write(report)
            else:
                light_report.write_report(report, args.output, source_root=args.source_root,
                                          registry=result.get("_registry"), sources=result.get("_sources", ()), result=result)
                sys.stdout.write("报告已写入：{}\n".format(args.output.resolve()))
                coverage = result["coverage"]
                sys.stdout.write("范围：{} 至 {}；节点读取：{}；成功 {}，失败 {}，跳过 {}。日期缺口请查看报告。\n".format(
                    args.start, args.end, result["status"], len(coverage["succeeded"]),
                    len(coverage["failed"]), len(coverage["skipped"])))
                layers = result['layer_status']
                sys.stdout.write('关系检查 {}，日期窗口 {}，历史证据正文未检查，整体 {}。\n'.format(
                    layers['relation_status'], layers['time_window_status'], layers['overall_status']))
            return 0 if result["status"] == "full" else 2
        return 0
    except Exception as error:
        sys.stderr.write("操作失败：{}\n".format(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
