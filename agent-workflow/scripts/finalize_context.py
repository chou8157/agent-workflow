#!/usr/bin/env python3
"""开发任务结束时收口已发生的低风险事实。"""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess
from datetime import datetime, timezone
from pathlib import Path
import task_context
import artifact_policy

def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

def changed_files(project: Path) -> list[str]:
    """保留 Git 路径原字符；-z 的 rename/copy 字段顺序为目标、来源。"""
    try:
        out = subprocess.run(["git", "status", "--porcelain=v1", "-z"], cwd=project,
                             capture_output=True, check=True,
                             env=dict(os.environ, GIT_OPTIONAL_LOCKS="0")).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    records = iter(out.split(b"\0"))
    paths = []
    for record in records:
        if len(record) < 4:
            continue
        paths.append(os.fsdecode(record[3:]))
        if b"R" in record[:2] or b"C" in record[:2]:
            source = next(records, b"")
            if source:
                paths.append(os.fsdecode(source))
    return list(dict.fromkeys(paths))


def legacy_changed_files(project: Path) -> list[str] | None:
    """旧算法仅查询既有 marker；读取失败不能伪装为空工作区参与去重。"""
    try:
        out = subprocess.run(["git", "status", "--short"], cwd=project, text=True,
                             capture_output=True, check=True,
                             env=dict(os.environ, GIT_OPTIONAL_LOCKS="0")).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [line[3:].strip() for line in out.splitlines() if len(line) >= 4]


def render_paths(files: list[str]) -> str:
    """只用于 Markdown 呈现；真实路径及指纹不使用转义后的字符串。"""
    def escape(path):
        path = path.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
        for character in ("`", "*", "_", "[", "]", "<", ">", "|"):
            path = path.replace(character, "\\" + character)
        return path
    return ", ".join(escape(path) for path in files)


def fingerprint_for(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]

def update_current_status(item_path: Path, summary: str) -> None:
    status_path = item_path / "current-status.md"
    if not status_path.is_file():
        return
    text = status_path.read_text(encoding="utf-8")
    line = f"- 最近收口：{summary.strip()}"
    if "- 最近收口：" in text:
        text = "\n".join(line if item.startswith("- 最近收口：") else item for item in text.splitlines()) + "\n"
    else:
        text = text.rstrip() + f"\n\n## 自动收口摘要\n\n{line}\n"
    status_path.write_text(text, encoding="utf-8")


def finalize(project: Path, item_id: str, summary: str, tests: list[str] | None = None) -> dict[str, object]:
    if not summary.strip():
        raise ValueError("收口摘要不能为空")
    task_context.validate_work_item_id(item_id)
    artifact_policy.require_clean(task_context.work_items_dir(project) / item_id)
    item = task_context.get_work_item(project, item_id)
    if not item:
        raise ValueError(f"找不到工作项：{item_id}")
    item_path = Path(item["path"])
    files = changed_files(project)
    payload = {"item": item_id, "summary": summary.strip(), "tests": tests or [], "files": files}
    fingerprint = fingerprint_for(payload)
    progress_dir = item_path / "progress"
    marker = progress_dir / f"finalize-{fingerprint}.md"
    if marker.exists():
        return {"recorded": False, "pending_confirmation": False, "path": str(marker)}
    legacy_files = legacy_changed_files(project)
    if legacy_files is not None and legacy_files != files:
        legacy_fingerprint = fingerprint_for(dict(payload, files=legacy_files))
        legacy_marker = progress_dir / f"finalize-{legacy_fingerprint}.md"
        if legacy_marker.exists():
            return {"recorded": False, "pending_confirmation": False, "path": str(legacy_marker)}
    progress_dir.mkdir(parents=True, exist_ok=True)
    displayed_files = render_paths(files)
    target = progress_dir / f"finalize-{fingerprint}.md"
    target.write_text(f"# 开发收口\n\n- 时间：{now_iso()}\n- 摘要：{summary.strip()}\n- 实际变更：{displayed_files if files else '未检测到（可能未使用 Git）'}\n- 收口指纹：`{fingerprint}`\n", encoding="utf-8")
    update_current_status(item_path, summary)
    validation = item_path / "validation-log.md"
    with validation.open("a", encoding="utf-8") as fh:
        fh.write(f"\n## 收口 {now_iso()}\n- 摘要：{summary.strip()}\n- 测试：{'; '.join(tests or []) or '未提供测试命令，未推断结果'}\n- 变更文件：{displayed_files if files else '未检测到'}\n")
    return {"recorded": True, "pending_confirmation": True, "path": str(target), "fingerprint": fingerprint}

def main() -> int:
    parser = argparse.ArgumentParser(description="收口开发事实")
    parser.add_argument("project", type=Path); parser.add_argument("item_id"); parser.add_argument("--summary", required=True); parser.add_argument("--test", action="append", default=[])
    args = parser.parse_args()
    print(json.dumps(finalize(args.project.resolve(), args.item_id, args.summary, args.test), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
