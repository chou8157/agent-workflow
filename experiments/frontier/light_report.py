"""轻量多节点只读报告入口。

该入口只读取节点工作流并生成派生 Markdown，不向任何节点写回内容。
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import stat
import sys
import tempfile

if __package__:
    from . import mvp_light, node_workflow
else:
    import mvp_light
    import node_workflow


def _outside(path, source_root, registry=None, sources=()):
    path = Path(path)
    try:
        info = path.lstat()
    except FileNotFoundError:
        pass  # 允许新建外部报告。
    else:
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('报告输出目标须为普通文件，不能是符号链接或多重硬链接')
    requested = Path(os.path.abspath(path))
    path = path.resolve()
    # 其他项目不在已读来源中。核对请求路径和父目录别名的真实落点，无需打开其他项目。
    node_files = {node_workflow.IDENTITY, node_workflow.NODE_BACKUP, node_workflow.EXIT_BACKUP}
    for target in (requested, path):
        if (target.name.casefold() in node_files or
                any(part.casefold() in {'.agent-workflow', '.agent-workflow-shared'} for part in target.parts)):
            raise ValueError('派生报告不能覆盖工作流目录、节点身份或备份')
    home = node_workflow.GlobalRegistry().home
    if path == home or home in path.parents:
        raise ValueError('派生报告不能覆盖中央登记簿或维护资料')
    if source_root is not None:
        source_root = Path(source_root).resolve()
        if path == source_root or source_root in path.parents:
            raise ValueError("派生报告必须写在授权来源目录之外")
    protected = [Path(source["path"]) for source in sources]
    # 只使用已读上下文及后端路径约定；不连接关系库，也不扫描额外目录。
    if registry:
        backend = registry.get("backend", "file")
        if backend in {"file", "log", "sqlite"}:
            locator = Path(os.path.abspath(os.fspath(registry["locator"])))
            if backend == "log":
                directory = locator.resolve()
                if (requested == locator or locator in requested.parents or
                        path == directory or directory in path.parents):
                    raise ValueError("派生报告不能写入 log 关系资料目录")
                protected.extend(locator / name for name in ("snapshot.json", "journal.log", "head.json", "lock"))
            elif backend == "file":
                protected.extend((locator, Path(str(locator) + ".lock")))
            else:
                database = Path(registry["locator"]).resolve()
                protected.extend([database] + [Path(str(database) + suffix)
                                               for suffix in ("-wal", "-shm", "-journal", ".aw-migration")])
    for source in protected:
        source = source.resolve()
        if path == source or (path.exists() and source.exists() and path.samefile(source)):
            raise ValueError("派生报告不能覆盖关系库、持久化辅助文件或已读来源")
    return path


def _verify_result(result, source_root):
    registry = result.get('_registry')
    # self 只携带输出保护所需的路径，不打开关系库。
    node_workflow.verify_run(dict(source_root=str(Path(source_root).resolve()), guards=result['_guards'],
                                  sources=result['_sources'], registry=registry if registry and 'revision' in registry else None),
                             source_root)


def write_report(report, destination, *, source_root=None, registry=None, sources=(), result=None):
    """只原子写入独立报告文件。提供 source_root 时额外保护已知来源与关系资料。"""
    if source_root is None and (registry is not None or sources):
        raise ValueError("受保护的报告保存必须明确提供 source_root")
    requested = Path(destination)
    sources = tuple(sources)
    destination = _outside(requested, source_root, registry, sources)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=destination.name + ".", dir=str(destination.parent))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(report)
            stream.flush()
            os.fsync(stream.fileno())
        checked = _outside(requested, source_root, registry, sources)
        if checked != destination:
            raise ValueError("报告输出路径在保存期间发生变化，请核对后重试")
        if result is not None:
            _verify_result(result, source_root)
        os.replace(temporary, str(destination))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination


def generate(project, source_root, denied=(), start_date=None, end_date=None,
             max_nodes=None, max_depth=None, scope="subtree"):
    """读取固定范围并渲染报告；事实读取和缺口判断由确定性适配器负责。"""
    if (start_date is None) != (end_date is None):
        raise ValueError("必须同时提供开始日期和结束日期")
    if start_date is not None:
        mvp_light.activity_window({"facts": []}, start_date, end_date)
    if scope == "self":
        project = node_workflow.within(project, source_root)
        if project.name in denied:
            raise ValueError('本次请求明确拒绝读取当前项目')
        config = None
        try:
            if (project / node_workflow.IDENTITY).exists():
                config = node_workflow.identity(project)
        except (OSError, ValueError) as error:
            if denied:
                raise ValueError("节点身份无法读取，不能可靠核对本次拒绝列表") from error
        local_id = config["node_id"] if config else project.name
        if local_id in denied:
            raise ValueError("本次请求明确拒绝读取当前项目")
        result = node_workflow.read_node(project, expected_node_id=local_id, standalone=True,
                                         display_name=(config or {}).get('display_name'),
                                         aliases=(config or {}).get('aliases'))
        result['layer_status'] = dict(node_status=result['status'], relation_status='not_checked',
                                      time_window_status='not_checked', evidence_status='not_checked',
                                      overall_status='scoped_complete' if result['status'] == 'full' else 'partial')
        result['checked_layers'] = ['node_workflow_state']
        result['omitted_layers'] = ['relation_snapshot', 'report_date_window', 'historical_evidence_content']
        result['coverage_domain'] = '仅当前项目的工作项状态，未检查关系、日期窗口和历史证据正文'
        node_id = result["origin_node_id"]
        result["presentations"] = {node_id: result["presentation"]}
        failed = {}
        if result["status"] != "full":
            failed[node_id] = node_workflow.gap_reason(result["gaps"], "原始工作项文档缺失或损坏")
        result["coverage"] = {"expected": [node_id], "visited": [node_id],
                              "succeeded": [node_id] if result["status"] == "full" else [],
                              "failed": failed,
                              "skipped": {}}
        result["gaps"] = {node_id: result["gaps"]} if result["gaps"] else {}
        # 本地报告不连接关系库；仅保留已知库路径以防输出文件覆盖它。
        if config and config.get("registry"):
            result["_registry"] = {"backend": config.get("backend", "file"), "locator": config["registry"]}
        elif config and 'registry' not in config:
            result['_registry'] = {'backend': 'sqlite', 'locator': str(node_workflow.GlobalRegistry().database_path)}
    elif scope == "subtree":
        result = node_workflow.aggregate(project, source_root, denied=denied,
                                         max_nodes=max_nodes, max_depth=max_depth)
    else:
        raise ValueError("报告范围必须是 self 或 subtree")
    if start_date is None:
        report = mvp_light.render_markdown(result, scope=scope)
    else:
        window = mvp_light.activity_window(result, start_date, end_date)
        result.update(mvp_light.window_scope(result, window))
        report = mvp_light.render_activity_window(result, start_date, end_date, scope=scope, window=window)
    _verify_result(result, source_root)
    return result, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path, help="发起汇总的节点目录")
    parser.add_argument("--source-root", required=True, type=Path, help="本次允许读取的来源根目录")
    parser.add_argument("--deny", action="append", default=[], help="明确拒绝读取的节点，可重复")
    parser.add_argument("--output", type=Path, help="派生 Markdown 输出路径，须在来源根外且不覆盖已知来源或关系资料")
    parser.add_argument("--start", help="活动开始日期，YYYY-MM-DD，包含当天；与 --end 同用")
    parser.add_argument("--end", help="活动结束日期，YYYY-MM-DD，包含当天")
    parser.add_argument("--max-nodes", type=int, help="本次最多读取的节点数，超出部分显示为缺口")
    parser.add_argument("--max-depth", type=int, help="本次最多读取的层数，当前节点为第 0 层")
    args = parser.parse_args(argv)
    try:
        if args.output is not None:
            _outside(args.output, args.source_root)
        result, report = generate(args.project, args.source_root, args.deny,
                                  args.start, args.end, args.max_nodes, args.max_depth)
        if args.output is None:
            sys.stdout.write(report)
        else:
            destination = write_report(report, args.output, source_root=args.source_root,
                                       registry=result.get("_registry"), sources=result.get("_sources", ()), result=result)
            sys.stdout.write("报告已写入：{}\n".format(destination))
        return 0 if result["status"] == "full" else 2
    except Exception as error:
        sys.stderr.write("报告生成失败：{}\n".format(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
