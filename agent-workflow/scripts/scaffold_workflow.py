#!/usr/bin/env python3
"""从内置模板生成 智能体工作流文件。"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_ROOT = SKILL_ROOT / "assets" / "templates"
WORKFLOW_DIR = ".agent-workflow"
SHARED_DIR = ".agent-workflow-shared"
CAPABILITIES_FILE = ".capabilities.json"
PROFILE_CAPABILITIES = {
    "minimum": ["core", "work-items"],
    "standard": ["core", "work-items", "decisions", "knowledge", "evidence", "delivery"],
    "advanced": ["core", "work-items", "decisions", "contracts", "knowledge", "evidence", "delivery", "audit", "shared-workflow"],
}
CAPABILITY_DEPENDS = {
    "core": [], "work-items": ["core"], "decisions": ["core"], "contracts": ["core"],
    "knowledge": ["core"], "evidence": ["core"], "delivery": ["evidence"],
    "audit": ["evidence", "decisions"], "shared-workflow": ["core"],
    "global-registry": ["core"],
}
CAPABILITY_PATHS = {
    "core": ["README.md", "WORKFLOW_VERSION", "00-core", "30-records/current-status.md"],
    "work-items": ["30-records/work-items"],
    "decisions": ["30-records/decision-log.md"],
    "knowledge": ["10-project/overview.md", "10-project/unknowns.md"],
    "contracts": ["10-project/architecture.md", "10-project/dependencies.md"],
    "evidence": ["30-records/validation-log.md", "30-records/risk-log.md"],
    "delivery": ["30-records/delivery"],
    "audit": ["20-gates"],
    "shared-workflow": [],
    "global-registry": [],
}


def validate_capabilities(data: object, path: Path) -> dict:
    """仅校验清单格式，不补默认字段、依赖或修改原对象。"""
    prefix = f"能力清单 {path}"
    if not isinstance(data, dict):
        raise ValueError(f"{prefix}：根必须是 JSON 对象。")
    if "enabled" not in data or not isinstance(data["enabled"], list):
        raise ValueError(f"{prefix}：enabled 必须存在且为列表。")
    for index, name in enumerate(data["enabled"]):
        if not isinstance(name, str) or name not in CAPABILITY_PATHS:
            raise ValueError(f"{prefix}：enabled[{index}] 必须是已知能力名称。")
    if "version" in data and (type(data["version"]) is not int or data["version"] != 1):
        raise ValueError(f"{prefix}：version 不受支持，只接受整数 1 或缺省。")
    return data


def read_capability_manifest(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeError) as error:
        raise ValueError(f"能力清单 {path}：JSON 或 UTF-8 编码无效：{error}") from error
    return validate_capabilities(data, path)


def copy_missing(src: Path, dst: Path, overwrite: bool = False) -> list[str]:
    written: list[str] = []
    if src.is_dir():
        for child in src.rglob("*"):
            rel = child.relative_to(src)
            target = dst / rel
            if child.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and not overwrite:
                continue
            shutil.copy2(child, target)
            written.append(str(target))
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if overwrite or not dst.exists():
            shutil.copy2(src, dst)
            written.append(str(dst))
    return written


def reconcile_global_registry(project: Path, warnings: list[str]) -> None:
    """本地操作完成后调用独立 CLI；基础源码缺组合模块时仅警告。"""
    if os.environ.get('AGENT_WORKFLOW_AUTO_REGISTER') == '0':
        return
    script = Path(__file__).resolve().parent / "frontier" / "global_registry_cli.py"
    if not script.is_file():
        script = SKILL_ROOT.parent / "experiments" / "frontier" / "global_registry_cli.py"
    prefix = "本地工作流已完成，全局登记待补；请检查后显式 reconcile："
    if not script.is_file():
        warnings.append(prefix + "当前基础脚本不含全局模块，请使用完整组合包。")
        return
    try:
        result = subprocess.run([sys.executable, "-B", str(script), "--json", "auto-register", str(project.resolve())],
                                capture_output=True, text=True, timeout=15)
        payload = json.loads(result.stdout)
        if not isinstance(payload, dict) or payload.get("schema") != "aw-global-registry-result/1":
            raise ValueError("登记入口返回了无效结果")
        backup_notices = [w['message'] for w in payload.get('warnings', []) if isinstance(w, dict)
                          and w.get('code') in ('automatic_backup_failed', 'invalid_backup')]
        warnings.extend(backup_notices)
        notice = payload.get('data', {}).get('backup_result', {}).get('notice')
        if isinstance(notice, str) and notice:
            print(notice, file=sys.stderr)
        if (result.returncode or payload.get('status') != 'ok') and (not backup_notices or payload.get('gaps')):
            warnings.append(prefix + (result.stderr.strip() or json.dumps(payload.get("gaps", []), ensure_ascii=False)))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        warnings.append(prefix + str(error))


def scaffold_project(project: Path, overwrite: bool = False, profile: str = "minimum", capabilities: list[str] | None = None) -> tuple[list[str], list[str]]:
    written: list[str] = []
    warnings: list[str] = []
    if not isinstance(profile, str) or profile not in PROFILE_CAPABILITIES:
        raise ValueError(f"未知 profile：{profile}")
    requested = list(capabilities or PROFILE_CAPABILITIES[profile])
    enabled: list[str] = []
    def add_capability(name: str) -> None:
        if not isinstance(name, str) or name not in CAPABILITY_PATHS:
            raise ValueError(f"未知能力：{name}")
        for dependency in CAPABILITY_DEPENDS[name]:
            add_capability(dependency)
        if name not in enabled:
            enabled.append(name)
    for name in requested:
        add_capability(name)

    workflow_dst = project / WORKFLOW_DIR
    manifest = workflow_dst / CAPABILITIES_FILE
    for path, is_directory in ((workflow_dst, True), (manifest, False)):
        if path.is_symlink():
            raise ValueError(f"初始化路径不能是符号链接：{path}")
        if path.exists() and not (path.is_dir() if is_directory else path.is_file()):
            raise ValueError(f"初始化路径类型冲突：{path}")
    previous = read_capability_manifest(manifest)
    if not overwrite:
        if previous is not None:
            missing = [name for name in enabled if name not in previous["enabled"]]
            if missing:
                raise ValueError("项目已初始化；新增能力请使用 capability_context.py enable：" + "、".join(missing))
            return [], ["项目已初始化，未执行写入；这不代表结构完整，缺口请先检查并生成升级计划。"]
        if workflow_dst.exists() and any(workflow_dst.iterdir()):
            raise ValueError("工作流目录非空但缺少能力清单；请先检查现有内容并生成升级计划，不重复初始化。")

    # 在复制第一个模板前核对将要重建的基线和入口，防止覆盖后才发现路径或格式冲突。
    import document_baseline
    document_baseline.preflight_scaffold(project)
    content = json.dumps(dict(previous or {}, profile=profile, enabled=enabled), ensure_ascii=False, indent=2) + "\n"
    project.mkdir(parents=True, exist_ok=True)

    agents_src = TEMPLATE_ROOT / "AGENTS.md"
    agents_dst = project / "AGENTS.md"
    if agents_dst.exists():
        text = agents_dst.read_text(encoding="utf-8", errors="replace")
        if WORKFLOW_DIR not in text:
            suggestion = project / "AGENTS.md.agent-workflow-suggestion"
            try:
                with suggestion.open('x', encoding='utf-8') as stream:
                    stream.write("\n## 智能体工作流入口\n\n- 请阅读 `.agent-workflow/README.md`。\n- 项目状态见 `.agent-workflow/30-records/current-status.md`。\n- 需求或任务状态见 `.agent-workflow/30-records/work-items/`。\n")
            except FileExistsError:
                warnings.append(f"已有 AGENTS.md 缺少工作流入口，保留已有 {suggestion.name}，请人工核对。")
            else:
                warnings.append("已有 AGENTS.md 缺少工作流入口，已生成 AGENTS.md.agent-workflow-suggestion 供确认。")
    else:
        written += copy_missing(agents_src, agents_dst, overwrite=overwrite)

    for capability in enabled:
        for rel in CAPABILITY_PATHS[capability]:
            written += copy_missing(TEMPLATE_ROOT / WORKFLOW_DIR / rel, workflow_dst / rel, overwrite=overwrite)
    if not manifest.exists() or overwrite:
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(content, encoding="utf-8")
        written.append(str(manifest))
    if written:
        document_baseline.scaffold_baseline(project, written)
        reconcile_global_registry(project, warnings)
    return written, warnings


def scaffold_shared(project: Path, name: str = SHARED_DIR, overwrite: bool = False) -> tuple[list[str], list[str]]:
    project.mkdir(parents=True, exist_ok=True)
    written = copy_missing(TEMPLATE_ROOT / SHARED_DIR, project / name, overwrite=overwrite)
    return written, []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", default=".", help="目标项目目录。")
    parser.add_argument('--new-directory', action='store_true', help='仅创建全新项目目录，同名文件、目录或链接均拒绝接入。')
    parser.add_argument("--shared", action="store_true", help="生成多项目共享工作流目录。")
    parser.add_argument("--shared-name", default=SHARED_DIR, help="共享工作流目录名称。")
    parser.add_argument("--overwrite", action="store_true", help="显式替换已有模板及请求配置；日常扩展请用 enable，请谨慎使用。")
    parser.add_argument("--profile", choices=sorted(PROFILE_CAPABILITIES), default="minimum", help="初始化能力组合，默认 minimum。")
    parser.add_argument("--capability", action="append", dest="capabilities", help="在 profile 预设上追加能力和依赖，可重复指定；已有项目请用 enable。")
    args = parser.parse_args(argv)

    target = Path(args.project)
    if args.new_directory:
        if args.shared or args.overwrite:
            parser.error('新建目录不能同时覆盖或初始化共享目录')
        if any(name not in CAPABILITY_PATHS for name in args.capabilities or []):
            parser.error('创建目录前请核对能力名称')
        try:
            target.mkdir(exist_ok=False)
        except FileExistsError:
            parser.error('目标已存在，未接入。请核对目录归属及上次进度')
        except OSError as error:
            parser.error(f'未能创建目录，请检查父目录及权限：{error}')
        print(f'目录已创建：{target.resolve()}')
    project = target.resolve()
    if args.shared:
        written, warnings = scaffold_shared(project, args.shared_name, args.overwrite)
    else:
        try:
            requested = PROFILE_CAPABILITIES[args.profile] + (args.capabilities or [])
            written, warnings = scaffold_project(project, args.overwrite, args.profile, requested)
        except (ValueError, OSError) as error:
            parser.error(str(error))

    for path in written:
        print(f"已创建：{path}")
    for warning in warnings:
        print(f"警告：{warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
