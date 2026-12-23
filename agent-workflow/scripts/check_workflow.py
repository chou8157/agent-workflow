#!/usr/bin/env python3
"""检查 智能体工作流目录结构是否完整。"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import scaffold_workflow
import task_context
import delivery_context
import artifact_policy
from scaffold_workflow import read_capability_manifest

WORKFLOW_DIR = ".agent-workflow"
REQUIRED_DIRS = [
    "00-core",
    "10-project",
    "15-modules",
    "20-gates",
    "30-records",
]
REQUIRED_FILES = [
    "README.md",
    "00-core/workflow.md",
    "00-core/principles.md",
    "00-core/disclosure.md",
    "00-core/preferences.md",
    "10-project/overview.md",
    "10-project/architecture.md",
    "10-project/conventions.md",
    "10-project/dependencies.md",
    "10-project/unknowns.md",
    "15-modules/README.md",
    "20-gates/quality-gates.md",
    "20-gates/task-gates.md",
    "20-gates/safety-gates.md",
    "30-records/current-status.md",
    "30-records/progress-log.md",
    "30-records/validation-log.md",
    "30-records/decision-log.md",
    "30-records/risk-log.md",
    "30-records/pending-fixes.md",
]
CAPABILITIES_FILE = ".capabilities.json"
CAPABILITY_REQUIRED = {
    "core": ["README.md", "WORKFLOW_VERSION", "00-core/workflow.md", "00-core/principles.md", "00-core/disclosure.md", "00-core/preferences.md", "30-records/current-status.md"],
    "work-items": ["30-records/work-items/README.md"],
    "decisions": ["30-records/decision-log.md"],
    "knowledge": ["10-project/overview.md", "10-project/unknowns.md"],
    "contracts": ["10-project/architecture.md", "10-project/dependencies.md"],
    "evidence": ["30-records/validation-log.md", "30-records/risk-log.md"],
    "delivery": ["30-records/delivery"],
    "audit": ["20-gates"],
    "shared-workflow": [],
    "global-registry": [],
}
WORK_ITEMS_README = "30-records/work-items/README.md"
STATE_FILENAME = ".state.json"
DELIVERY_DIR = "30-records/delivery"
PROJECT_STATE_FIELDS = ("project_status", "current_phase", "primary_work_item", "updated_at")


@dataclass
class Issue:
    code: str
    path: str
    severity: str
    message: str
    auto_fixable: bool = False


@dataclass(frozen=True)
class Requirement:
    relative: str
    kind: str
    repair: str
    code: str


def requirements(enabled, require_work_items):
    """检查与补缺唯一的路径契约；目录类型不依赖现场是否存在。"""
    rows = []
    directories = REQUIRED_DIRS if enabled is None else (
        (["00-core", "30-records"] if "core" in enabled else []) +
        (["20-gates"] if "audit" in enabled else []))
    for rel in directories:
        repair = "mkdir" if rel == "30-records" else "template"
        rows.append(Requirement(rel, "directory", repair, "missing_required_dir"))
    files = REQUIRED_FILES if enabled is None else [rel for cap in enabled for rel in CAPABILITY_REQUIRED[cap]]
    for rel in dict.fromkeys(files):
        if rel in directories:
            continue
        kind = "directory" if rel in (DELIVERY_DIR, "20-gates") else "file"
        repair = "status" if rel == "30-records/current-status.md" else "template"
        if rel == "WORKFLOW_VERSION":
            repair = "diagnose"
        rows.append(Requirement(rel, kind, repair, "missing_core_file"))
    if require_work_items:
        repair = "template" if enabled is not None and "work-items" in enabled else "diagnose"
        rows.append(Requirement(WORK_ITEMS_README, "file", repair, "missing_work_items"))
    return rows


def path_problem(project, path, kind):
    """只读核对目标和项目内祖先，返回具体冲突；不沿链接落盘。"""
    cursor = project
    parts = path.relative_to(project).parts
    for index, part in enumerate((None,) + parts):
        if part is not None:
            cursor = cursor / part
        expected = kind if index == len(parts) else "directory"
        if cursor.is_symlink():
            return Issue("unsafe_workflow_path", str(cursor.relative_to(project)), "error",
                         "工作流路径不能包含符号链接。")
        if cursor.exists() and not (cursor.is_dir() if expected == "directory" else cursor.is_file()):
            return Issue("workflow_path_conflict", str(cursor.relative_to(project)), "error",
                         "工作流路径类型冲突，预期为{}。".format("目录" if expected == "directory" else "文件"))
    return None


def neutral_status():
    return ("# 当前状态\n\n> 仅恢复结构，事实待核对；这不表示已找回丢失的进展。\n\n"
            "```yaml\n" + "".join(field + ": 待补充\n" for field in PROJECT_STATE_FIELDS) + "```\n")


def repair_actions(workflow, requirement):
    """仅展开缺失的契约路径；已有模块不借此扩大为内部文件审计。"""
    rel = requirement.relative
    template = scaffold_workflow.TEMPLATE_ROOT / WORKFLOW_DIR / rel
    if requirement.repair == "mkdir":
        return [(workflow / rel, "directory", None)]
    if requirement.repair == "status":
        return [(workflow / rel, "file", neutral_status().encode("utf-8"))]
    if requirement.kind == "directory":
        if not template.is_dir():
            raise ValueError("缺少内置目录模板：" + rel)
        selected = [template] + sorted(template.rglob("*"))
    else:
        if not template.is_file():
            raise ValueError("缺少或类型错误的内置文件模板：" + rel)
        selected = [template]
    actions = []
    for source in selected:
        if source.is_symlink() or not (source.is_dir() or source.is_file()):
            raise ValueError("缺少或不支持的内置模板：" + str(source))
        target = workflow / rel / source.relative_to(template) if requirement.kind == "directory" else workflow / rel
        kind = "directory" if source.is_dir() else "file"
        content = None if kind == "directory" else source.read_bytes()
        actions.append((target, kind, content))
    return actions


def structure_plan(project, require_work_items=False):
    """一次只读预检同时产生诊断与可执行写集，直接 API 与 CLI 共用。"""
    project = Path(project).resolve()
    workflow = project / WORKFLOW_DIR
    issues, actions = [], {}
    problem = path_problem(project, workflow, "directory")
    if problem:
        return [problem], [], None, ValueError(problem.message + problem.path)
    if not workflow.exists():
        return [Issue("missing_workflow_dir", WORKFLOW_DIR, "error",
                      ".agent-workflow/ 不存在，请先使用 scaffold_workflow.py 初始化。")], [], None, None
    manifest_path = workflow / CAPABILITIES_FILE
    problem = path_problem(project, manifest_path, "file")
    if problem:
        return [problem], [], None, ValueError(problem.message + problem.path)
    try:
        manifest = read_capability_manifest(manifest_path)
    except (OSError, ValueError) as error:
        return [Issue("invalid_capabilities", str(manifest_path.relative_to(project)), "error",
                      "能力清单无效：" + str(error))], [], None, error
    enabled = manifest["enabled"] if manifest is not None else None
    eligible = manifest is not None
    version_path = workflow / "WORKFLOW_VERSION"
    problem = path_problem(project, version_path, "file")
    if problem:
        return [problem], [], enabled, ValueError(problem.message + problem.path)
    try:
        current = version_path.read_text(encoding="utf-8").strip() if version_path.is_file() else None
        latest = (scaffold_workflow.TEMPLATE_ROOT / WORKFLOW_DIR / "WORKFLOW_VERSION").read_text(encoding="utf-8").strip()
        same_version = (current == latest and latest.isascii() and latest.isdecimal() and not latest.startswith("0"))
    except (OSError, ValueError):
        same_version = False
    eligible = eligible and same_version
    if enabled and not same_version:
        issues.append(Issue("workflow_upgrade_required", str(version_path.relative_to(project)), "warning",
                            "结构版本缺失、不受支持或与模板不同；请先运行 unified_upgrade.py plan 生成升级计划。"))
    blocked = None
    for requirement in requirements(enabled, require_work_items):
        target = workflow / requirement.relative
        problem = path_problem(project, target, requirement.kind)
        if problem:
            if problem not in issues:
                issues.append(problem)
            blocked = ValueError(problem.message + problem.path)
            continue
        if target.exists():
            continue
        issue = Issue(requirement.code, str(target.relative_to(project)), "error",
                      "必需{} {} 缺失。".format("目录" if requirement.kind == "directory" else "文件", requirement.relative))
        issues.append(issue)
        if not eligible or requirement.repair == "diagnose":
            issue.message += "请先核对已启用能力并生成升级计划；check 不启用能力、不迁移任务或补写版本号。"
            continue
        try:
            proposed = repair_actions(workflow, requirement)
        except (OSError, ValueError) as error:
            issue.message += "模板资源不可用：" + str(error)
            continue
        for target_path, kind, content in proposed:
            problem = path_problem(project, target_path, kind)
            if problem:
                issues.append(problem)
                blocked = ValueError(problem.message + problem.path)
            actions[target_path] = (target_path, kind, content)
        issue.auto_fixable = True
    if blocked:
        actions.clear()
        for issue in issues:
            issue.auto_fixable = False
    return issues, list(actions.values()), enabled, blocked


def check_publication(metadata, body, require_pair):
    """项目检查和工作空间快照共用发布内容与替代链检查。"""
    required = {"artifact_id", "artifact_type", "audience", "period", "version", "status", "content_sha256"}
    missing = sorted(required - metadata.keys())
    if missing:
        raise ValueError(f"缺少字段：{'、'.join(missing)}")
    if metadata["status"] not in ("published", "superseded", "withdrawn"):
        raise ValueError("发布物状态必须是 published、superseded 或 withdrawn")
    if metadata["status"] == "superseded":
        replacement = metadata.get("superseded_by", "")
        delivery_context.validate_artifact_id(replacement)
        require_pair(replacement)
    delivery_context.validate_published_digest(metadata, hashlib.sha256(body).hexdigest())
    content = body.decode('utf-8', errors='replace')
    if delivery_context.check_common_content(content):
        raise ValueError("正文包含内部路径或未确认判断")


def check_project(project: Path, require_work_items: bool = False) -> list[Issue]:
    project = Path(project).resolve()
    issues, _, enabled, blocked = structure_plan(project, require_work_items)
    agents = project / "AGENTS.md"
    workflow = project / WORKFLOW_DIR
    if not agents.is_file():
        issues.insert(0, Issue("missing_agents", "AGENTS.md", "error", "AGENTS.md 不存在或不是文件。"))
    elif WORKFLOW_DIR not in agents.read_text(encoding="utf-8", errors="replace"):
        issues.insert(0, Issue("agents_missing_workflow_entry", "AGENTS.md", "warning", "AGENTS.md 未提到 .agent-workflow/。"))
    if blocked:
        return issues

    if enabled is not None and "global-registry" in enabled:
        anchor = project / ".frontier-node.json"
        try:
            if anchor.is_symlink() or not anchor.is_file():
                raise ValueError("身份锚点缺失或类型不安全")
            identity = json.loads(anchor.read_text(encoding="utf-8"))
            if (not isinstance(identity, dict) or type(identity.get("schema_version")) is not int or
                    identity.get("schema_version") != 1 or not isinstance(identity.get("node_id"), str) or
                    not identity["node_id"].strip()):
                raise ValueError("身份锚点格式无效")
        except (OSError, ValueError, UnicodeError) as error:
            issues.append(Issue("global_registry_identity_gap", ".frontier-node.json", "warning",
                                str(error) + "；请显式 reconcile。检查和低风险修复不访问中央库或补身份。"))

    work_items_root = workflow / "30-records" / "work-items"
    if require_work_items:
        current_status = workflow / "30-records" / "current-status.md"
        if current_status.is_file():
            text = current_status.read_text(encoding="utf-8", errors="replace")
            block = re.search(r"```yaml\s*(.*?)\s*```", text, re.DOTALL)
            if not block:
                issues.append(Issue("missing_project_state", str(current_status.relative_to(project)), "warning", "项目状态缺少结构化 YAML 区块。"))
            else:
                values = dict(re.findall(r"^([a-z_]+):\s*(.*?)\s*$", block.group(1), re.MULTILINE))
                missing = [field for field in PROJECT_STATE_FIELDS if field not in values]
                if missing:
                    issues.append(Issue("invalid_project_state", str(current_status.relative_to(project)), "warning", f"项目状态缺少字段：{'、'.join(missing)}。"))
                primary = values.get("primary_work_item", "").strip(" `")
                if primary and primary not in {path.name for path in work_items_root.glob("W-*") if path.is_dir()} and primary not in ("null", "待补充"):
                    issues.append(Issue("unknown_primary_work_item", str(current_status.relative_to(project)), "warning", f"项目主工作项不存在：{primary}。"))

    artifact_problem = path_problem(project, work_items_root, "directory")
    if artifact_problem:
        issues.append(Issue("unsafe_artifact_path", artifact_problem.path, "error", artifact_problem.message))
    elif work_items_root.is_dir():
        for item_path in sorted(work_items_root.glob("W-*")):
            for finding in artifact_policy.inspect_work_item(item_path):
                issues.append(Issue(finding["code"], str(Path(finding["path"]).relative_to(project.absolute())),
                                    "error", finding["message"]))
            if item_path.is_symlink():
                continue
            if not item_path.is_dir():
                continue
            try:
                task_context.require_idle_item(item_path)
            except ValueError as error:
                issues.append(Issue('pending_finalize', str(item_path.relative_to(project)), 'error', str(error)))
            state_file = item_path / STATE_FILENAME
            if not state_file.is_file():
                if require_work_items or (enabled is not None and "work-items" in enabled):
                    issues.append(Issue("missing_work_item_state", str(item_path.relative_to(project)), "warning",
                                        "工作项缺少 .state.json：旧记录仍可读，状态待迁移；请先执行 task_context.py migration-check 核对，不保证可自动迁移。"))
                continue
            try:
                task_context.read_state(item_path)
            except (OSError, ValueError, TypeError) as error:
                issues.append(Issue("invalid_work_item_state", str(state_file.relative_to(project)), "error", f"状态文件无效：{error}"))

    published_root = workflow / DELIVERY_DIR / "published"
    try:
        published_root = delivery_context.artifact_directory(project, "published")
    except ValueError as error:
        issues.append(Issue("invalid_delivery_artifact", str(workflow.relative_to(project) / DELIVERY_DIR / "published"), "error", f"交付物无效：{error}"))
        return issues
    if published_root.is_dir():
        for pending in sorted(delivery_context.pending_receipts(published_root)):
            try:
                info, ids = delivery_context.read_receipt(pending)
                links = list(delivery_context.interrupted_links(pending, info))
                message = f"交付写入未完成，请核对现场后按原顺序重试 {info['operation']} {ids!r}"
                if links:
                    message += '。存在本次写入留下的临时硬链接，请勿手动删除。'
            except (OSError, ValueError) as error:
                message = f'交付恢复记录异常，请保留现场人工核对。{error}'
            issues.append(Issue('delivery_pending', str(pending.relative_to(project.resolve())), 'error', message))
        names = sorted({path.stem for path in published_root.iterdir() if path.suffix in {".md", ".json"}})
        for artifact_id in names:
            artifact = published_root / f"{artifact_id}.md"
            metadata_file = published_root / f"{artifact_id}.json"
            if artifact_id.casefold() == "readme" and not (metadata_file.exists() or metadata_file.is_symlink()):
                continue
            try:
                artifact, metadata_file = delivery_context.artifact_pair(project, "published", artifact_id, required=True)
                metadata = delivery_context.read_artifact_metadata(metadata_file, artifact_id)
                check_publication(metadata, artifact.read_bytes(), lambda name:
                                  delivery_context.artifact_pair(project, "published", name, required=True))
            except (OSError, json.JSONDecodeError, ValueError) as error:
                relative = Path(DELIVERY_DIR) / "published" / artifact.name
                issues.append(Issue("invalid_delivery_artifact", str(Path(WORKFLOW_DIR) / relative), "error", f"交付物无效：{error}"))

    return issues



def fix_low_risk(project: Path, require_work_items: bool = False) -> None:
    project = Path(project).resolve()
    _, actions, _, blocked = structure_plan(project, require_work_items)
    if blocked:
        raise blocked
    # 在第一笔写入前重新核对整个写集；文件使用新建语义，绝不覆盖后来出现的内容。
    for target, kind, _ in actions:
        problem = path_problem(project, target, kind)
        if problem:
            raise ValueError(problem.message + problem.path)
    for target, kind, content in actions:
        problem = path_problem(project, target, kind)
        if problem:
            raise ValueError(problem.message + problem.path)
        if target.exists():
            continue
        if kind == "directory":
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(content)


def format_text(project: Path, issues: list[Issue]) -> str:
    if not issues:
        return f"通过：{project} 已满足本次检查的结构和字段要求；不表示已恢复丢失的历史事实。"
    lines = [f"智能体工作流自检未通过：{project}"]
    for issue in issues:
        fix = " 可自动修复" if issue.auto_fixable else " 需要确认"
        lines.append(f"- [{issue.severity}] {issue.code}: {issue.path} - {issue.message} ({fix})")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", default=".", help="要检查的项目目录。")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON。")
    parser.add_argument("--fix-low-risk", action="store_true", help="仅补同版本、有效清单中已启用能力的缺失结构；不恢复历史事实、不迁移任务或修改已有文件。")
    parser.add_argument("--require-work-items", action="store_true", help="要求多工作项入口存在，用于启用多需求工作流的项目。")
    args = parser.parse_args(argv)

    project = Path(args.project).resolve()
    if not project.exists() or not project.is_dir():
        print(f"项目目录不存在：{project}", file=sys.stderr)
        return 2

    issues = check_project(project, args.require_work_items)
    if args.fix_low_risk and not any(issue.code == "invalid_capabilities" for issue in issues) and any(issue.auto_fixable for issue in issues):
        try:
            fix_low_risk(project, args.require_work_items)
        except (OSError, ValueError) as error:
            issues = check_project(project, args.require_work_items)
            issues.append(Issue("repair_failed", WORKFLOW_DIR, "error",
                                f"补缺未完成，已写入项未回滚，请按复查结果核对剩余缺口：{error}"))
        else:
            issues = check_project(project, args.require_work_items)

    payload = {
        "ok": not issues,
        "project": str(project),
        "issues": [asdict(issue) for issue in issues],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(format_text(project, issues))
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())
