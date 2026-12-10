#!/usr/bin/env python3
"""按需启用项目工作流能力模块。"""
from __future__ import annotations

import argparse, json, shutil, sys
from pathlib import Path

from scaffold_workflow import CAPABILITY_DEPENDS, CAPABILITY_PATHS, PROFILE_CAPABILITIES, read_capability_manifest, validate_capabilities, reconcile_global_registry

WORKFLOW_DIR = ".agent-workflow"
STATE_FILE = ".capabilities.json"
CAPABILITIES = {name: {"depends": CAPABILITY_DEPENDS[name], "paths": CAPABILITY_PATHS[name]} for name in CAPABILITY_PATHS}
PROFILES = PROFILE_CAPABILITIES

def closure(names: list[str]) -> list[str]:
    out: list[str] = []
    def add(name: str) -> None:
        if not isinstance(name, str) or name not in CAPABILITIES:
            raise ValueError(f"未知能力：{name}")
        for dep in CAPABILITIES[name]["depends"]: add(dep)
        if name not in out: out.append(name)
    for name in names: add(name)
    return out

def state_path(project: Path) -> Path: return project / WORKFLOW_DIR / STATE_FILE

def read_state(project: Path) -> dict:
    data = read_capability_manifest(state_path(project))
    return {"version": 1, "enabled": []} if data is None else data

def write_state(project: Path, enabled: list[str], state: dict | None = None) -> None:
    path = state_path(project)
    current = read_state(project) if state is None else validate_capabilities(state, path)
    data = dict(current, enabled=enabled)
    validate_capabilities(data, path)
    if path.exists() and data == current:
        return
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

def enable(project: Path, names: list[str], profile: str | None = None, warnings: list[str] | None = None) -> list[str]:
    requested = list(names)
    if profile is not None:
        if not isinstance(profile, str) or profile not in PROFILES: raise ValueError(f"未知 profile：{profile}")
        requested += PROFILES[profile]
    desired = closure(requested)
    state = read_state(project)
    current = state["enabled"]
    enabled = closure(list(current) + desired)
    template = Path(__file__).resolve().parents[1] / "assets" / "templates" / WORKFLOW_DIR
    for cap in enabled:
        for rel in CAPABILITIES[cap]["paths"]:
            src, dst = template / rel, project / WORKFLOW_DIR / rel
            if src.is_dir():
                for f in src.rglob("*"):
                    if f.is_file():
                        target = dst / f.relative_to(src); target.parent.mkdir(parents=True, exist_ok=True)
                        if not target.exists(): shutil.copy2(f, target)
            elif src.is_file() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
            elif not dst.exists():
                dst.mkdir(parents=True, exist_ok=True)
    write_state(project, enabled, state=state)
    added = [x for x in enabled if x not in current]
    if "global-registry" in added:
        collected = [] if warnings is None else warnings
        reconcile_global_registry(project, collected)
        if warnings is None:
            for warning in collected:
                print("警告：" + warning, file=sys.stderr)
    return added

def suggest(project: Path) -> list[str]:
    root = project / WORKFLOW_DIR
    suggestions = []
    if (root / "30-records" / "delivery").exists() or any(root.rglob("*delivery*")): suggestions.append("delivery")
    if (root / "30-records" / "evidence").exists(): suggestions.append("evidence")
    if any(root.rglob("ADR-*.md")): suggestions.append("decisions")
    return list(dict.fromkeys(suggestions))

def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("project", nargs="?", default=".")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("list", "suggest"): sub.add_parser(name)
    e = sub.add_parser("enable"); e.add_argument("capabilities", nargs="*"); e.add_argument("--profile", choices=sorted(PROFILES))
    args = p.parse_args(argv); project = Path(args.project).resolve()
    try:
        if args.cmd == "list": print(json.dumps(read_state(project), ensure_ascii=False, indent=2))
        elif args.cmd == "suggest": print(json.dumps({"suggestions": suggest(project)}, ensure_ascii=False))
        else:
            warnings = []
            added = enable(project, args.capabilities, args.profile, warnings=warnings); print("已启用：" + ("、".join(added) if added else "无新增能力"))
            for warning in warnings:
                print("警告：" + warning, file=sys.stderr)
        return 0
    except (ValueError, OSError, json.JSONDecodeError) as err:
        p.error(str(err)); return 2
if __name__ == "__main__": raise SystemExit(main())
