#!/usr/bin/env python3
"""统一检查和执行 agent-workflow 工具及项目升级。

本入口只编排已有的安装更新器和项目升级器，不替换旧命令，也不自动下载、
扫描或迁移未指定的项目。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import sys
from pathlib import Path
from typing import Any

import upgrade_workflow
import document_baseline
import project_upgrade_transaction
import scaffold_workflow


def _load_release_update():
    """加载完整发行包中的更新器，源码仓库中回退到 experiments/frontier。"""
    try:
        return importlib.import_module("release_update")
    except ImportError:
        frontier = Path(__file__).resolve().parents[2] / "experiments" / "frontier"
        if not frontier.is_dir():
            raise ValueError("当前运行包不包含技能安装更新器")
        sys.path.insert(0, str(frontier))
        return importlib.import_module("release_update")


def _canonical(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _not_checked(reason: str) -> dict[str, Any]:
    return {"status": "not_checked", "reason": reason}


def _tool_plan(package: Path | None, skills_root: Path | None) -> dict[str, Any]:
    if package is None and skills_root is None:
        return _not_checked("未指定候选包和 skills 根目录")
    if package is None or skills_root is None:
        return {"status": "blocked", "error": "工具升级必须同时指定 --package 和 --skills-root"}
    try:
        updater = _load_release_update()
        return updater.update_plan(package, skills_root)
    except (ImportError, OSError, ValueError, UnicodeError) as error:
        return {"status": "blocked", "error": str(error)}


def build_plan(project: Path | None = None, package: Path | None = None,
               skills_root: Path | None = None, *, scoped=False) -> dict[str, Any]:
    if project is None and package is None and skills_root is None:
        raise ValueError("至少指定 --project，或同时指定 --package 和 --skills-root")

    tool = _tool_plan(package, skills_root)
    project_result: dict[str, Any]
    if project is None:
        project_result = _not_checked("未指定项目")
    else:
        try:
            project_result = upgrade_workflow.build_upgrade_plan(project)
            project_result['template_snapshot'] = document_baseline.template_snapshot()
            document_result = document_baseline.build_plan(project, safe_actions=project_result['safe_actions'])
            project_result["documents"] = document_result
            transaction_result = project_upgrade_transaction.build_plan(project, project_result, document_result)
            project_result["transaction"] = transaction_result
            project_result["up_to_date"] = bool(project_result.get("up_to_date")) and bool(document_result.get("up_to_date")) and transaction_result["status"] != "blocked"
            # 单项和批量共用同一组升级输入。写集原值也已包含在 transaction 中。
            project_result['scope_snapshot'] = project_upgrade_transaction.scope_snapshot(project, project_result)
            project_result['project_fingerprint'] = _fingerprint(project_result['scope_snapshot'])
        except (OSError, ValueError, UnicodeError) as error:
            project_result = {"status": "blocked", "error": str(error), "project": str(project.resolve())}

    payload: dict[str, Any] = {"tool": tool, "project": project_result}
    payload["plan_fingerprint"] = _fingerprint(payload)
    return payload


def summarize(plan: dict[str, Any]) -> dict[str, Any]:
    pending: list[str] = []
    blockers: list[str] = []
    checked: list[str] = []

    tool = plan["tool"]
    if tool.get("status") == "not_checked":
        pass
    elif tool.get("status") == "blocked":
        blockers.append("工具升级：" + str(tool.get("error", "预检失败")))
        checked.append("tool")
    elif tool.get("status") == "planned":
        pending.append("工具更新")
        checked.append("tool")
    elif tool.get("status") == "unchanged":
        checked.append("tool")

    project = plan["project"]
    if project.get("status") == "not_checked":
        pass
    elif project.get("status") == "blocked":
        blockers.append("项目升级：" + str(project.get("error", "预检失败")))
        checked.append("project")
    else:
        checked.append("project")
        if project.get("conflicts"):
            blockers.extend("项目升级：" + str(item.get("finding", item)) for item in project["conflicts"])
        if project.get("documents", {}).get("conflicts"):
            blockers.extend("文档合并：" + str(item.get("finding", item)) for item in project["documents"]["conflicts"])
        if project.get("transaction", {}).get("status") == "blocked":
            blockers.append("项目升级：存在未完成事务，请先恢复")
        elif not project.get("up_to_date", False):
            pending.append("项目工作流升级或文档审阅")

    if blockers:
        status, exit_code = "blocked", 3
    elif pending:
        status, exit_code = "pending", 2
    elif checked:
        status, exit_code = "complete", 0
    else:
        status, exit_code = "not_checked", 3

    return {"status": status, "exit_code": exit_code, "checked": checked,
            "pending": pending, "blockers": blockers,
            "plan_fingerprint": plan["plan_fingerprint"]}


def apply_plan(plan: dict[str, Any], project: Path | None, package: Path | None,
               skills_root: Path | None, update_tool: bool, upgrade_project: bool,
               writers_stopped: bool) -> dict[str, Any]:
    current_plan = build_plan(project=project, package=package, skills_root=skills_root)
    if current_plan["plan_fingerprint"] != plan["plan_fingerprint"]:
        raise ValueError("当前内容已变化，旧计划指纹失效；请重新生成计划")
    summary = summarize(plan)
    if summary["blockers"]:
        return {"status": "blocked", "summary": summary, "results": {}}

    results: dict[str, Any] = {}
    try:
        if update_tool:
            if package is None or skills_root is None:
                raise ValueError("执行工具更新必须同时指定 --package 和 --skills-root")
            tool = plan["tool"]
            if tool.get("status") == "not_checked":
                raise ValueError("工具更新缺少有效计划")
            updater = _load_release_update()
            if tool.get("status") == "unchanged":
                results["tool"] = {"status": "unchanged", "path": tool.get("path"),
                                    "current": tool.get("current")}
            else:
                results["tool"] = updater.update(
                    package, skills_root, tool["expected_current"], tool["expected_source"], writers_stopped
                )

        if upgrade_project:
            if project is None:
                raise ValueError("执行项目升级必须指定 --project")
            project_plan = plan["project"]
            if project_upgrade_transaction.planned_files(project_plan['transaction']):
                results["project"] = project_upgrade_transaction.apply(
                    project, project_plan, project_plan['documents'], project_plan['plan_fingerprint'],
                )
            else:
                results['project'] = dict(project_plan, applied=False, transaction_status='unchanged',
                                          created_suggestions=[], migrated_states=[], document_written=[])
            manifest = scaffold_workflow.read_capability_manifest(project / ".agent-workflow" / ".capabilities.json")
            if (results['project']['transaction_status'] == 'committed' and manifest
                    and "global-registry" in manifest["enabled"]):
                registration_warnings = []
                scaffold_workflow.reconcile_global_registry(project, registration_warnings)
                if registration_warnings:
                    results["registration_warnings"] = registration_warnings
    except (ImportError, OSError, ValueError, UnicodeError) as error:
        results["error"] = str(error)
        return {"status": "failed", "summary": {**summary, "status": "failed", "exit_code": 4},
                "plan_fingerprint": plan["plan_fingerprint"], "results": results}

    after = build_plan(project=project, package=package, skills_root=skills_root)
    after_summary = summarize(after)
    return {"status": after_summary["status"], "summary": after_summary,
            "plan_fingerprint": plan["plan_fingerprint"], "results": results,
            "after": after}


def _format(plan: dict[str, Any], summary: dict[str, Any]) -> str:
    lines = ["统一升级检查：" + summary["status"],
             "计划指纹：" + summary["plan_fingerprint"]]
    for item in summary["pending"]:
        lines.append("- 待处理：" + item)
    for item in summary["blockers"]:
        lines.append("- 已阻断：" + item)
    if not summary["pending"] and not summary["blockers"]:
        lines.append("- 本次范围内无需更新。")
    return "\n".join(lines)


def _artifact_gaps(project, base):
    gaps = []
    for issue in base.get('artifact_issues', []):
        path = Path(issue['path']).relative_to(project)
        gap = dict(issue, path=path.as_posix(), recovery='核对资料和授权后重新预检')
        if 'work-items' in path.parts:
            index = path.parts.index('work-items') + 1
            if index < len(path.parts):
                gap['work_item_id'] = path.parts[index]
        gaps.append(gap)
    return gaps


def evidence_plan(projects):
    """只在明确指定的工作流中盘点历史原件，未核验授权或内容。"""
    items, gaps = [], []
    tasks = upgrade_workflow.task_context

    def unchecked(project, path, error):
        gaps.append(dict(code='evidence_unchecked', project=str(project), path=str(path.relative_to(project)),
                         message=str(error), recovery='核对目录和授权后重新盘点'))

    for project in sorted({Path(os.path.abspath(p)) for p in projects}):
        try:
            if project.is_symlink() or not project.is_dir():
                raise ValueError('盘点目录不可用或为链接')
            project = project.resolve()
            root = tasks.work_items_dir(project)
            upgrade_workflow.check_path(project, root, 'directory')
            tasks.require_local_directory(root.parent)
            tasks.require_local_directory(root)
            candidates = sorted(path for path in root.iterdir() if path.name.startswith('W-'))
        except (OSError, ValueError) as error:
            unchecked(project, project, error)
            continue
        for item in candidates:
            try:
                tasks.require_local_directory(item)
                folder = item / 'evidence'
                upgrade_workflow.check_path(project, folder, 'directory')
                if not folder.is_dir():
                    continue
                files, issues = upgrade_workflow.artifact_policy.evidence_inventory(folder)
            except (OSError, ValueError) as error:
                unchecked(project, item, error)
                continue
            items.append(dict(project=str(project), work_item_id=item.name, files=files, count=len(files)))
            gaps.extend(dict(issue, project=str(project)) for issue in _artifact_gaps(project, {'artifact_issues': issues}))
    return dict(items=items, gaps=gaps, count=sum(item['count'] for item in items), content_checked=False)


def batch_plan(projects, *, include_inputs=False):
    items, identities = [], {}
    roots = sorted({Path(os.path.abspath(path)) for path in projects})
    if not roots:
        raise ValueError('请指定需要预检的项目')
    for root in roots:
        item = dict(path=str(root), status='blocked', files=[], ready=False)
        items.append(item)
        try:
            if root.is_symlink() or not root.is_dir() or (root / '.frontier-backup.json').exists():
                raise ValueError('项目不可达、为链接或为备份')
            project = root.resolve()
            item['path'] = str(project)
            anchor = project / '.frontier-node.json'
            if anchor.is_symlink():
                raise ValueError('拒绝链接身份文件')
            if anchor.exists():
                identity = json.loads(anchor.read_text(encoding='utf-8'))
                if not isinstance(identity, dict) or identity.get('schema_version') != 1 or not isinstance(identity.get('node_id'), str) or not identity['node_id'].strip():
                    raise ValueError('项目身份无效')
                item['workflow_id'] = identity['node_id']
                identities.setdefault(identity['node_id'], []).append(item)
            plan = build_plan(project, scoped=True)
            base = plan['project']
            summary = summarize(plan)
            item.update(fingerprint=plan['plan_fingerprint'], current=base.get('current_version'),
                        target=base.get('latest_version'), pending=base.get('transaction', {}).get('pending', []))
            if include_inputs and 'scope_snapshot' in base:
                item['scope_snapshot'] = base['scope_snapshot']
            if base.get('artifact_issues'):
                item['gaps'] = _artifact_gaps(project, base)
            elif base.get('status') == 'blocked':
                # 版本或事务不可解析时仍可独立盘点清单，不能据此推断内容合规。
                item['gaps'] = evidence_plan([project])['gaps']
                item['content_checked'] = False
            if item['pending']:
                item['recovery'] = 'recover-project'
            if summary['blockers']:
                raise ValueError('、'.join(summary['blockers']))
            if base['version_source'] != 'file':
                raise ValueError('缺少版本标记，请先单独确认历史结构')
            writes = project_upgrade_transaction.planned_files(base['transaction'])
            item.update(files=writes, ready=base['runtime_ready'] and base['structure_up_to_date'],
                        review=base['review_pending'] or bool(base['documents'].get('review')),
                        status='planned' if writes else 'unchanged')
            if base['artifact_issues']:
                raise ValueError('存在需要人工核对的产物')
        except (OSError, ValueError, RuntimeError) as error:
            item.update(status='blocked', ready=False, reason=str(error))
    for duplicates in identities.values():
        if len(duplicates) > 1:
            for item in duplicates:
                item.update(status='blocked', ready=False, reason='所选项目存在重复身份')
    return {'items': items, 'plan_fingerprint': _fingerprint(items), 'status': _batch_status(items)}


def _batch_status(items):
    states = {item['status'] for item in items}
    if 'failed' in states:
        return 'failed'
    if 'blocked' in states:
        return 'blocked'
    return 'pending' if 'planned' in states or any(item.get('review') for item in items) else 'complete'


def batch_apply(projects, fingerprint):
    batch = batch_plan(projects)
    if batch['plan_fingerprint'] != fingerprint:
        raise ValueError('确认范围或内容发生变化，请重新生成批量计划')
    for item in batch['items']:
        if item['status'] != 'planned':
            continue
        project = Path(item['path'])
        try:
            current = build_plan(project, scoped=True)
            if current['plan_fingerprint'] != item['fingerprint']:
                raise ValueError('计划失效，请重新预检')
            base = current['project']
            result = project_upgrade_transaction.apply(project, base, base['documents'], base['plan_fingerprint'])
            after = batch_plan([project])['items'][0]
            item.update(status='upgraded' if after['ready'] else 'failed', ready=after['ready'],
                        after=after.get('current'), transaction=result['transaction'], review=after.get('review', False))
            if not item['ready']:
                item['reason'] = after.get('reason', '升级后未就绪，请重新预检')
        except (OSError, ValueError, RuntimeError) as error:
            item.update(status='failed', ready=False, reason=str(error))
            try:
                item['pending'] = project_upgrade_transaction.pending(project)
                if item['pending']:
                    item['recovery'] = 'recover-project'
            except (ValueError, OSError):
                item['recovery'] = '事务记录异常，请人工核对'
    batch['status'] = _batch_status(batch['items'])
    return batch


def review_plan(project, adopt=None):
    project = project.resolve()
    base = upgrade_workflow.build_upgrade_plan(project)
    base['template_snapshot'] = document_baseline.template_snapshot()
    documents = document_baseline.review_documents(project, adopt)
    base['scope_snapshot'] = project_upgrade_transaction.scope_snapshot(project, base)
    base['transaction'] = project_upgrade_transaction.build_plan(project, base, documents)
    result = dict(base=base, documents=documents)
    result['fingerprint'] = _fingerprint(result)
    return result


def apply_review(project, fingerprint, adopt=None):
    plan = review_plan(project, adopt)
    if plan['documents']['conflicts']:
        raise ValueError(plan['documents']['conflicts'][0]['finding'])
    if plan['fingerprint'] != fingerprint or not plan['documents']['actions']:
        raise ValueError('无可执行的审阅动作或指纹已失效，请重新预览')
    base = plan['base']
    return project_upgrade_transaction.apply(project, base, plan['documents'], base['plan_fingerprint'])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (
        ("status", "只读查看指定工具和项目的当前状态。"),
        ("plan", "只读生成绑定当前内容的统一升级计划。"),
        ("apply", "按明确指定的范围执行工具更新和/或项目升级。"),
    ):
        command_parser = sub.add_parser(command, help=help_text)
        command_parser.add_argument("--project", type=Path, help="明确指定的项目目录。")
        command_parser.add_argument("--package", type=Path, help="已解压并可校验的候选包目录。")
        command_parser.add_argument("--skills-root", type=Path, help="明确指定的 skills 根目录。")
        command_parser.add_argument("--json", action="store_true", help="输出机器可读 JSON。")
        if command == "apply":
            command_parser.add_argument("--update-tool", action="store_true", help="执行本机技能包更新。")
            command_parser.add_argument("--upgrade-project", action="store_true", help="执行指定项目的安全升级。")
            command_parser.add_argument("--writers-stopped", action="store_true", help="确认旧/新技能写入项目的 Agent 均已停止。")
            command_parser.add_argument("--plan-fingerprint", help="只执行与已审阅计划一致的内容。")

    evidence = sub.add_parser('evidence-plan', help='只读列出原件路径和清单缺口，不读原件内容')
    evidence.add_argument('--project', type=Path, action='append', required=True, help='授权目录，可重复')
    evidence.add_argument('--json', action='store_true', help='包含逐文件相对路径')
    recover_parser = sub.add_parser("recover-project", help="恢复指定项目未完成的升级事务。")
    recover_parser.add_argument("--project", type=Path, required=True, help="明确指定的项目目录。")
    recover_parser.add_argument("--json", action="store_true", help="输出机器可读 JSON。")
    for name, help_text in [('batch-plan', '只读预检明确列出的项目'), ('batch-apply', '执行已确认的项目升级清单')]:
        batch = sub.add_parser(name, help=help_text)
        batch.add_argument('--project', type=Path, action='append', required=True, help='项目目录，可重复')
        batch.add_argument('--json', action='store_true', help='输出机器可读 JSON')
        if name == 'batch-apply':
            batch.add_argument('--plan-fingerprint', required=True, help='确认所选清单的计划指纹')

    review = sub.add_parser('review-documents', help='只读预览冲突或待采纳段，提供预览指纹才执行')
    review.add_argument('--project', required=True, type=Path, help='项目目录')
    review.add_argument('--adopt', choices=['workflow-upgrade'], help='核对并采纳已对齐的受管段')
    review.add_argument('--apply-fingerprint', help='明确授权导出冲突文件或采纳指定段的预览指纹')
    args = parser.parse_args(argv)
    try:
        if args.command == 'review-documents':
            if args.apply_fingerprint:
                result = apply_review(args.project, args.apply_fingerprint, args.adopt)
            else:
                plan = review_plan(args.project, args.adopt)
                result = dict(plan['documents'], fingerprint=plan['fingerprint'])
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'evidence-plan':
            result = evidence_plan(args.project)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print('共', result['count'], '份原件，仅盘点清单，不核验原件内容或用户授权。')
                for item in result['items']:
                    print(item['project'], item['work_item_id'], item['count'], '份')
                for gap in result['gaps']:
                    print(gap['project'], gap['path'], gap['code'], gap['message'])
            return 2 if result['gaps'] else 0
        if args.command in ('batch-plan', 'batch-apply'):
            result = batch_plan(args.project) if args.command == 'batch-plan' else batch_apply(args.project, args.plan_fingerprint)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print('清单指纹', result['plan_fingerprint'])
                for item in result['items']:
                    print(item['path'], item['status'], item.get('current'), '→', item.get('target'),
                          item.get('reason', ''), '待审阅' if item.get('review') else '', '、'.join(item['files']))
                    for gap in item.get('gaps', []):
                        print('  ', gap['code'], gap['path'], gap['message'], gap['recovery'])
            return {'complete': 0, 'pending': 2, 'blocked': 3, 'failed': 4}[result['status']]
        project = args.project.resolve() if args.project else None
        if args.command == "recover-project":
            result = project_upgrade_transaction.recover(args.project.resolve())
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print("项目升级事务恢复：" + result["status"])
            return 0 if result["status"] in ("recovered", "unchanged") else 4

        package = args.package.resolve() if args.package else None
        skills_root = args.skills_root.resolve() if args.skills_root else None
        plan = build_plan(project, package, skills_root)
        summary = summarize(plan)
        if args.command == "apply":
            if not args.update_tool and not args.upgrade_project:
                raise ValueError("apply 必须明确指定 --update-tool 或 --upgrade-project")
            if args.plan_fingerprint and args.plan_fingerprint != plan["plan_fingerprint"]:
                raise ValueError("当前内容已变化，旧计划指纹失效；请重新生成计划")
            result = apply_plan(plan, project, package, skills_root,
                                args.update_tool, args.upgrade_project, args.writers_stopped)
            exit_code = (0 if result["status"] == "complete" else
                         2 if result["status"] == "pending" else
                         3 if result["status"] == "blocked" else 4)
            output = result
        else:
            exit_code = summary["exit_code"]
            output = {"summary": summary, **plan}
        if args.json:
            print(json.dumps(output, ensure_ascii=False, indent=2))
        else:
            print(_format(output.get("after", output), output.get("summary", summary)))
            for warning in output.get("results", {}).get("registration_warnings", []):
                print("警告：" + warning, file=sys.stderr)
        return exit_code
    except (ImportError, OSError, ValueError, UnicodeError) as error:
        print("统一升级失败：{}".format(error), file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
