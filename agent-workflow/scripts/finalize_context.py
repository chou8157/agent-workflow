#!/usr/bin/env python3
"""开发任务结束时收口已发生的低风险事实。"""
from __future__ import annotations
import argparse, hashlib, json, os, re, stat, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
import task_context
import artifact_policy
from markdown_boundaries import source_lines, visible_lines

REPLAY_TAG = "<!-- agent-workflow:finalize-v2 -->"
REPLAY_PREFIX = re.compile(
    r"\A# 开发收口\n" + re.escape(REPLAY_TAG) +
    r"\n- 请求标识：`([0-9a-f]{16})`\n- 重放快照：`([0-9a-f]{64}|no-git|pending)`\n")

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
    return status_paths(out)


def status_paths(raw):
    records = iter(raw.split(b"\0"))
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


def replay_info(path):
    text = path.read_text(encoding="utf-8")
    match = REPLAY_PREFIX.match(text)
    if match:
        return match.groups()
    if text.startswith("# 开发收口\n" + REPLAY_TAG):
        raise FinalizeRefusal("收口重放信息损坏，请核对已有记录：{}".format(path))
    return None


def worktree_mode(root, name):
    """不沿父目录链接读取已从工作树删除的旧 Git 路径。"""
    parent = root
    try:
        for part in Path(name).parts[:-1]:
            parent = parent / part
            if not stat.S_ISDIR(parent.lstat().st_mode):
                return None
        return (root / name).lstat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        return None


def workspace_snapshot(project, progress_dir):
    """单写者 Git 快照；不推断文件归属，也不把收口写入当成新请求。"""
    environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        root_result = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=project,
                                     capture_output=True, env=environment)
    except OSError:
        return "no-git"
    if root_result.returncode:
        return "no-git"
    # 只去掉 Git 输出分隔符，保留合法目录名自带的末尾换行。
    root_bytes = root_result.stdout
    root = Path(os.fsdecode(root_bytes[:-1] if root_bytes.endswith(b"\n") else root_bytes))

    def git(*arguments):
        return subprocess.run(["git", *arguments], cwd=root, capture_output=True,
                              check=True, env=environment).stdout

    digest = hashlib.sha256()

    def add(value):
        digest.update(len(value).to_bytes(8, "big"))
        digest.update(value)

    # 完整未跟踪路径避免目录折叠；索引对象哈希能检测 MM 状态不变的暂存内容变化。
    raw = git("status", "--porcelain=v1", "-z", "--untracked-files=all")
    add(raw)
    add(git("ls-files", "--stage", "-z"))
    for name in status_paths(raw):
        path = root / name
        add(os.fsencode(name))
        mode = worktree_mode(root, name)
        if mode is None:
            add(b"missing")
            continue
        add(str(stat.S_IFMT(mode) | (mode & 0o111)).encode())
        if stat.S_ISLNK(mode):
            add(os.fsencode(os.readlink(path)))
        elif stat.S_ISREG(mode):
            content_digest = hashlib.sha256()
            if path.parent == progress_dir.resolve() and re.fullmatch(r"finalize-[0-9a-f]{16}\.md", path.name):
                body = path.read_text(encoding="utf-8")
                match = REPLAY_PREFIX.match(body)
                if match:
                    # 仅去掉自引用快照行；记录正文、其他工作流文档仍参与变化判断。
                    body = body.replace("- 重放快照：`{}`\n".format(match.group(2)), "", 1)
                content_digest.update(body.encode("utf-8"))
            else:
                with path.open("rb") as fh:
                    for block in iter(lambda: fh.read(1024 * 1024), b""):
                        content_digest.update(block)
            add(content_digest.digest())
    return digest.hexdigest()

class FinalizeRefusal(ValueError):
    """可由调用者修正的收口条件。"""


START = "<!-- agent-workflow:finalize-summary:start -->"
END = "<!-- agent-workflow:finalize-summary:end -->"
TITLE = "## 自动收口摘要"
PREFIX = "- 最近收口："


def _summary_location(lines):
    """只认独立的完整摘要节。None 可补建，False 表示归属不明。"""
    markers, titles = [], []
    try:
        visible = list(visible_lines(lines))
    except ValueError:
        return False
    for index, line in visible:
        if re.match(r' *<!--\s*agent-workflow:finalize-summary', line):
            if line not in (START, END):
                return False
            markers.append(index)
        elif re.fullmatch(r' *##[ \t]+自动收口摘要[ \t]*#*[ \t]*', line):
            if line != TITLE:
                return False
            titles.append(index)
    if not markers and titles:
        return False
    if not markers:
        return None
    start = markers[0]
    if (markers == [start, start + 2] and titles == [start - 2] and not lines[start - 1].strip() and
            lines[start].rstrip("\r\n") == START and lines[start + 1].startswith(PREFIX) and
            lines[start + 1][len(PREFIX):].strip() and
            lines[start + 2].rstrip("\r\n") == END):
        # 摘要节里夹有手写说明时，不把其中的演示片段当成实际记录。
        following = next((s for s in lines[start + 3:] if s.strip()), '')
        if following and not re.match(r' {0,3}#{1,2}[ \t]+', following):
            return False
        return start + 1
    return False


def _one_line(value):
    return ' '.join(value.strip().splitlines())


def update_current_status(item_path: Path, summary: str) -> None:
    path = item_path / "current-status.md"
    if path.is_symlink() or path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        print('状态页路径异常，未读写，请核对文件和链接。', file=sys.stderr)
        return
    if not path.is_file():
        return
    original = path.read_bytes()
    text = original.decode('utf-8')
    lines = source_lines(text)
    location = _summary_location(lines)
    if location is False:
        print("已保留原状态页。请核对围栏、标题和标记，确认归属后补建唯一的自动收口摘要区。", file=sys.stderr)
        return
    line = PREFIX + _one_line(summary)
    if location is None:
        newline = re.search(r"\r\n|\r|\n", text)
        text += (newline.group() if newline else "\n").join(["", "", TITLE, "", START, line, END, ""])
    else:
        old = lines[location]
        lines[location] = line + old[len(old.rstrip("\r\n")):]
        text = "".join(lines)
    fd, temp = tempfile.mkstemp(dir=item_path, prefix='.current-status-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(text.encode('utf-8'))
            stream.flush()
            os.fsync(stream.fileno())
        if path.is_symlink() or path.stat().st_nlink != 1 or path.read_bytes() != original:
            raise FinalizeRefusal('收口期间状态页已变化，请核对原文和未完成记录')
        os.chmod(temp, stat.S_IMODE(path.stat().st_mode))
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _require_writable(path, info):
    if not (info.st_mode & 0o222) or not os.access(path, os.W_OK):
        raise FinalizeRefusal(f"路径不可写：{path}，请核对文件权限")


def _preflight(project, item_id):
    """在写入进展前核对工作项、历史状态与两个写入目标。"""
    items = task_context.work_items_dir(project)
    try:
        task_context.validate_work_item_id(item_id)
        for parent in (project / task_context.WORKFLOW_DIR, items.parent, items):
            task_context.require_local_directory(parent)
    except ValueError as error:
        raise FinalizeRefusal(f"{error} 请核对项目路径和工作项 ID") from error
    root = items / item_id
    if not root.is_dir():
        raise FinalizeRefusal(f"工作项不存在：{item_id}，请核对项目和工作项 ID")
    try:
        artifact_policy.require_clean(root)
    except artifact_policy.ArtifactRefusal as error:
        raise FinalizeRefusal(f"{error} 请处理上述产物后重试") from error
    _require_writable(root, root.stat())
    progress = root / 'progress'
    if progress.exists():
        _require_writable(progress, progress.stat())
    for name in (task_context.STATE_FILENAME, 'work-item.md', 'current-status.md', 'validation-log.md'):
        path = root / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise FinalizeRefusal(f"工作项路径异常：{path}，请核对文件类型和链接")
        if name in ('current-status.md', 'validation-log.md'):
            _require_writable(path, info)
            try:
                with path.open(encoding='utf-8') as stream:
                    for line in stream:
                        if '\x00' in line:
                            raise FinalizeRefusal(f"{path} 含 NUL 字符，请核对原始文件")
            except UnicodeDecodeError as error:
                raise FinalizeRefusal(f"无法读取 {path}，请核对 UTF-8 编码") from error
    try:
        if task_context.read_state(root) is None:
            task_context.legacy_state_payload(root)  # 只校验旧正文，不迁移。
    except ValueError as error:
        raise FinalizeRefusal(f"工作项 {item_id} 状态无效：{error}，请先执行只读迁移检查") from error
    return root


def finalize(project: Path, item_id: str, summary: str, tests: list[str] | None = None) -> dict[str, object]:
    if not summary.strip():
        raise FinalizeRefusal("收口摘要不能为空，请提供实际进展")
    if '\x00' in summary or any('\x00' in test for test in tests or []):
        raise FinalizeRefusal("收口内容不能包含 NUL 字符，请核对摘要和测试命令")
    try:
        item_path = _preflight(project, item_id)
    except OSError as error:
        raise FinalizeRefusal(f"工作项路径无法读取：{error.filename or item_id}，请核对路径及权限") from error
    files = changed_files(project)
    payload = {"item": item_id, "summary": summary.strip(), "tests": tests or [], "files": files}
    fingerprint = fingerprint_for(payload)
    progress_dir = item_path / "progress"
    request = fingerprint_for({"item": item_id, "summary": summary.strip(), "tests": tests or []})
    snapshot = workspace_snapshot(project, progress_dir)
    for previous in sorted(progress_dir.glob("finalize-*.md")):
        info = replay_info(previous)
        if info and info[0] == request:
            if info[1] == "pending":
                raise FinalizeRefusal("上次收口未完成，请先核对已有记录：{}".format(previous))
            if info[1] == snapshot:
                return {"recorded": False, "pending_confirmation": False, "path": str(previous)}
    marker = progress_dir / f"finalize-{fingerprint}.md"
    if marker.exists() and replay_info(marker) is None:
        return {"recorded": False, "pending_confirmation": False, "path": str(marker)}
    legacy_files = legacy_changed_files(project)
    if legacy_files is not None and legacy_files != files:
        legacy_fingerprint = fingerprint_for(dict(payload, files=legacy_files))
        legacy_marker = progress_dir / f"finalize-{legacy_fingerprint}.md"
        if legacy_marker.exists() and replay_info(legacy_marker) is None:
            return {"recorded": False, "pending_confirmation": False, "path": str(legacy_marker)}
    if marker.exists():
        # 普通路径首次仍使用旧指纹；相同文件列表上的新内容另存，不覆盖旧记录。
        fingerprint = fingerprint_for(dict(payload, snapshot=snapshot))
    progress_dir.mkdir(parents=True, exist_ok=True)
    displayed_files = render_paths(files)
    target = progress_dir / f"finalize-{fingerprint}.md"
    if target.exists():
        raise FinalizeRefusal("收口记录已存在且快照不匹配，未覆盖，请核对：{}".format(target))
    displayed_summary = _one_line(summary)
    displayed_tests = '; '.join(_one_line(test) for test in tests or [])
    body = (f"# 开发收口\n{REPLAY_TAG}\n- 请求标识：`{request}`\n- 重放快照：`pending`\n\n"
            f"- 时间：{now_iso()}\n- 摘要：{displayed_summary}\n"
            f"- 工作区差异快照（非本轮归属）：{displayed_files if files else '未检测到（可能未使用 Git）'}\n"
            f"- 收口指纹：`{fingerprint}`\n")
    target.write_text(body, encoding="utf-8")
    update_current_status(item_path, summary)
    validation = item_path / "validation-log.md"
    with validation.open("a", encoding="utf-8") as fh:
        fh.write(f"\n## 收口 {now_iso()}\n- 摘要：{displayed_summary}\n- 测试：{displayed_tests or '未提供测试命令，未推断结果'}\n- 工作区差异快照（非本轮归属）：{displayed_files if files else '未检测到'}\n")
    task_context.after_local_write(project)
    recorded_snapshot = workspace_snapshot(project, progress_dir)
    target.write_text(body.replace("- 重放快照：`pending`", "- 重放快照：`{}`".format(recorded_snapshot), 1), encoding="utf-8")
    return {"recorded": True, "pending_confirmation": True, "path": str(target), "fingerprint": fingerprint}

def main() -> int:
    parser = argparse.ArgumentParser(description="收口开发事实")
    parser.add_argument("project", type=Path); parser.add_argument("item_id"); parser.add_argument("--summary", required=True); parser.add_argument("--test", action="append", default=[])
    args = parser.parse_args()
    try:
        project = args.project.resolve()
    except (OSError, RuntimeError):
        print(f"无法收口：请核对项目路径和链接：{args.project}", file=sys.stderr)
        return 1
    try:
        result = finalize(project, args.item_id, args.summary, args.test)
    except FinalizeRefusal as error:
        print(f"无法收口：{error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
