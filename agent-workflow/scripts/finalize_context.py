#!/usr/bin/env python3
"""开发任务结束时收口已发生的低风险事实。"""
from __future__ import annotations
import argparse, hashlib, json, os, re, stat, subprocess, sys
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
import task_context
import artifact_policy
import finalize_transaction as transaction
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
        out = subprocess.run(["git", "status", "--porcelain=v1", "-z", "--", "."], cwd=project,
                             capture_output=True, check=True,
                             env=dict(os.environ, GIT_OPTIONAL_LOCKS="0")).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    paths = status_paths(out)
    # 整个授权子目录尚未跟踪时，Git 会将其折叠为一行。仅在该情形展开。
    if any(p.endswith('/') and Path(p).name == project.name for p in paths):
        env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
        prefix = subprocess.run(['git', 'rev-parse', '--show-prefix'], cwd=project,
                                capture_output=True, env=env, check=True).stdout
        if os.fsdecode(prefix[:-1]) in paths:
            raw = subprocess.run(['git', 'status', '--porcelain=v1', '-z', '--untracked-files=all', '--', '.'],
                                 cwd=project, capture_output=True, env=env, check=True).stdout
            return status_paths(raw)
    return paths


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
        out = subprocess.run(["git", "status", "--short", "--", "."], cwd=project, text=True,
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


def workspace_snapshot(project, progress_dir, *, paired=False, omit=None, exclude=()):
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
    scope = project.resolve().relative_to(root.resolve())
    limit = [] if scope == Path('.') else ['--', ':(literal)' + scope.as_posix()]
    raw = git("status", "--porcelain=v1", "-z", "--untracked-files=all", *limit)
    if paired:
        # 仅规范化本项的状态文件。索引仍完整参与，不能吞掉其他业务改动。
        item = progress_dir.parent.resolve()
        state_path = task_context.state_path(item)
        state = task_context.read_state(item)
        if state is not None:
            state.pop('updated_at', None)
            if omit is not None:
                state['activity_records'] = state['activity_records'][:-1]
            if state.get('activity_records') in (None, []):
                state.pop('activity_records', None)
            add(transaction.identity(state).encode())
        skip = {os.fsencode(p.relative_to(root.resolve())) for p in (state_path, item / task_context.PENDING, *exclude)}
        fields = iter(raw.split(b'\0'))
        kept = []
        for field in fields:
            if b'R' in field[:2] or b'C' in field[:2]:
                kept.extend((field, next(fields)))
            elif field[3:] not in skip:
                kept.append(field)
        raw = b'\0'.join(kept)
    add(raw)
    add(git("ls-files", "--stage", "-z", *limit))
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
SUMMARY_WARNING = "已保留原状态页。请核对围栏、标题和标记，确认归属后补建唯一的自动收口摘要区。"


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


def summary_needs_review(raw):
    """只读复用写入时的归属判断。没有摘要节的普通状态页不提示。"""
    if raw is None:
        return False
    try:
        return _summary_location(source_lines(raw.decode('utf-8'))) is False
    except UnicodeDecodeError:
        return True


def _warn_replay(raw):
    if summary_needs_review(raw):
        print(SUMMARY_WARNING, file=sys.stderr)


def _one_line(value):
    return ' '.join(value.strip().splitlines())


def _status_bytes(original, summary):
    if original is None:
        return None
    text = original.decode('utf-8')
    lines = source_lines(text)
    location = _summary_location(lines)
    if location is False:
        print(SUMMARY_WARNING, file=sys.stderr)
        return original
    line = PREFIX + _one_line(summary)
    if location is None:
        newline = re.search(r"\r\n|\r|\n", text)
        text += (newline.group() if newline else "\n").join(["", "", TITLE, "", START, line, END, ""])
    else:
        old = lines[location]
        lines[location] = line + old[len(old.rstrip("\r\n")):]
        text = "".join(lines)
    return text.encode('utf-8')


def update_current_status(item_path: Path, summary: str, expected=None) -> None:
    path = item_path / "current-status.md"
    if path.is_symlink() or path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        print('状态页路径异常，未读写，请核对文件和链接。', file=sys.stderr)
        return
    if not path.is_file():
        return
    original = path.read_bytes()
    if expected is not None and transaction.digest(original) != expected:
        raise FinalizeRefusal('收口期间状态页已变化，请核对原文和未完成记录')
    output = _status_bytes(original, summary)
    if output != original:
        transaction.replace(path, output, transaction.digest(original))


def _require_writable(path, info):
    if not (info.st_mode & 0o222) or not os.access(path, os.W_OK):
        raise FinalizeRefusal(f"路径不可写：{path}，请核对文件权限")


def _item_root(project, item_id):
    """先确定目录边界，不读取其他进程可能正在替换的文件。"""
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
    task_context.require_local_directory(root)
    return root


def _preflight(root):
    """在写入进展前核对工作项、历史状态与写入目标。"""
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
        if name in (task_context.STATE_FILENAME, 'current-status.md', 'validation-log.md'):
            _require_writable(path, info)
        if name in ('current-status.md', 'validation-log.md'):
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
        raise FinalizeRefusal(f"工作项 {root.name} 状态无效：{error}，请先执行只读迁移检查") from error


def _paired_evidence(project, item, records):
    """仅最后一条直接引用且摘要可核对的活动可从快照中扣除。"""
    if not records or not isinstance(records[-1], dict):
        return None
    refs = records[-1].get('evidence_refs')
    if not isinstance(refs, list) or len(refs) != 1 or not isinstance(refs[0], dict):
        return None
    ref = refs[0]
    relative = ref.get('path')
    if not isinstance(relative, str):
        return None
    path = project / relative
    if path.parent != item / 'progress' or not re.fullmatch(r'finalize-[0-9a-f]{16}\.md', path.name):
        return None
    raw = transaction.read(path)
    if raw is None:
        return None
    if ref.get('hash_scope') == 'lines':
        lines = raw.decode().splitlines(keepends=True)
        start, end = ref.get('line_start'), ref.get('line_end')
        if type(start) != int or type(end) != int or not 1 <= start <= end <= len(lines):
            return None
        raw = ''.join(lines[start - 1:end]).encode()
    return path if transaction.digest(raw) == ref.get('sha256') else None


def _central_anchor(project):
    """首次自动登记只生成两字段的本机身份，不排除已有锚点的变化。"""
    path = project / '.frontier-node.json'
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 512:
            return None
        data = json.loads(transaction.read(path))
        if (isinstance(data, dict) and set(data) == {'schema_version', 'node_id'} and
                data['schema_version'] == 1 and isinstance(data['node_id'], str) and
                re.fullmatch(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', data['node_id'])):
            return path
    except (ValueError, TypeError, OSError):
        pass
    return None


def _legacy_references(project, progress, records, summary):
    """仅比对本项的分步进展名，不沿历史引用打开文件。"""
    referenced, unresolved = set(), set()
    directory = progress.relative_to(project)
    for record in records:
        refs = record.get('evidence_refs') if isinstance(record, dict) else None
        if not isinstance(refs, list):
            continue
        for ref in refs:
            value = ref.get('path') if isinstance(ref, dict) else None
            if not isinstance(value, str):
                continue
            path = Path(value)
            if path.parent != directory or not re.fullmatch(r'finalize-[0-9a-f]{16}\.md', path.name):
                continue
            referenced.add(path.name)
            # 凭据遗失时同摘要只用于提示核对，绝不据此认定重放或合并活动。
            if record.get('summary') == summary:
                unresolved.add(path.name)
    return referenced, unresolved


def _legacy_target(project, item, payload):
    progress = item / 'progress'
    request = fingerprint_for(payload)
    snapshot = workspace_snapshot(project, progress, paired=True)
    records = (task_context.read_state(item) or {}).get('activity_records')
    if records is None:
        records = []
    if not isinstance(records, list):
        raise FinalizeRefusal('活动列表异常，请核对工作项状态和原凭据')
    paired = _paired_evidence(project, item, records)
    referenced, unresolved = _legacy_references(project, progress, records, payload['summary'])
    uncertain = None
    old_snapshot = None
    before_registration = {}
    for previous in sorted(progress.glob('finalize-*.md')):
        info = replay_info(previous)
        if info:
            unresolved.discard(previous.name)
        if not info or info[0] != request:
            continue
        if info[1] == 'pending':
            raise FinalizeRefusal(f'上次收口未完成，请先核对已有记录：{previous}')
        if info[1] == snapshot:
            return previous, None
        if previous == paired and info[1] == workspace_snapshot(project, progress, paired=True, omit=paired):
            return previous, None
        text = previous.read_text(encoding='utf-8')
        if text.endswith('- 写前无登记锚点\n'):
            anchor = _central_anchor(project)
            if anchor is not None:
                omit = previous if previous == paired else None
                if omit not in before_registration:
                    before_registration[omit] = workspace_snapshot(project, progress, paired=True,
                                                                   omit=omit, exclude=(anchor,))
                if info[1] == before_registration[omit]:
                    return previous, None
        if '- 快照范围：本项活动配对' not in text:
            if old_snapshot is None:
                old_snapshot = workspace_snapshot(project, progress)
            if info[1] == old_snapshot:
                return previous, None
        # 相同请求已经记账，但工作区与原快照不再一致。先查完其他可直接重放的记录。
        if previous.name in referenced:
            uncertain = previous
    if uncertain is not None:
        raise FinalizeRefusal(f'无法区分重试与独立复做，请核对原凭据 {uncertain.name} 和已有活动。'
                              '重试沿用原 record 参数，独立复做请提供新的核验依据或使用新的 closeout 操作标识')
    files = changed_files(project)
    key = fingerprint_for(dict(payload, files=files))
    marker = progress / f'finalize-{key}.md'
    if marker.exists() and replay_info(marker) is None:
        return marker, None
    legacy = legacy_changed_files(project)
    if legacy is not None and legacy != files:
        old = progress / ('finalize-' + fingerprint_for(dict(payload, files=legacy)) + '.md')
        if old.exists() and replay_info(old) is None:
            return old, None
    if unresolved:
        raise FinalizeRefusal(f'原凭据缺失或无法识别，请核对 {min(unresolved)} 和已有活动后再收口')
    if marker.exists():
        key = fingerprint_for(dict(payload, files=files, snapshot=snapshot))
    return key, files


def _render(plan, payload):
    summary = _one_line(payload['summary'])
    tests = '; '.join(_one_line(test) for test in payload['tests']) or '未提供测试命令，未推断结果'
    timestamp, key = plan['time'], plan['key']
    if 'activity' in payload:
        header = (f"# 工作收口\n- 操作标识：`{payload['activity']['id']}`\n"
                  f"- 输入摘要：`{plan['request']}`\n- 验证：{tests}\n")
        scope = ''
        footer = ''
    else:
        header = (f"# 开发收口\n{REPLAY_TAG}\n- 请求标识：`{fingerprint_for(payload)}`\n"
                  "- 重放快照：`pending`\n")
        files = render_paths(plan['files']) or '未检测到（可能未使用 Git）'
        scope = f'- 工作区差异快照（非本轮归属）：{files}\n'
        footer = f'- 收口指纹：`{key}`\n- 快照范围：本项活动配对\n'
        if plan.get('no_anchor'):
            footer += '- 写前无登记锚点\n'
    detail = f'- 摘要：{summary}\n'
    body = f'{header}\n- 时间：{timestamp}\n{detail}{scope}{footer}'
    validation = f'\n## 收口 {timestamp}\n{detail}- 测试：{tests}\n{scope}'
    return body.encode(), validation.encode()


def _run_plan(project, item, plan, payload, activity, receipt=None):
    paths = transaction.targets(item, plan['key'], activity is not None)
    fresh = receipt is None
    if not fresh:
        transaction.verify(plan, paths)
    if activity is None and not plan.get('sealed'):
        # 进展、摘要和验证分别由事务核对。中断期间新增的业务内容不属于原工作。
        scope = workspace_snapshot(project, paths['progress'].parent, paired=True, exclude=paths.values())
        if not fresh and plan.get('scope') != scope:
            raise FinalizeRefusal('中断期间 Git 内容已变化，请保留新增工作，恢复原工作区后再续办')
        plan['scope'] = scope
    body, entry = _render(plan, payload)
    original = {key: transaction.read(path) for key, path in paths.items()}
    # 预检后原件仍可能被外部替换。按写入计划实际捕获的字节校验，不再另读一次。
    if original['state'] is not None:
        status = task_context.parse_state(item, original['state'])['status']
        if fresh and 'handoff_package' in plan:
            if status == 'blocked':
                raise FinalizeRefusal('工作项受阻，请先复核恢复条件并显式解除阻塞')
            if status != 'in_progress':
                raise FinalizeRefusal('交接时该项仅供查阅，请先核实是否获准启动、重开或另建工作项')
    if fresh and original['progress'] is not None:
        raise FinalizeRefusal('收口目标已存在，请核对原文')
    if plan.get('sealed'):
        if activity is not None or not re.fullmatch(r'[0-9a-f]{64}|no-git', plan['sealed']):
            raise FinalizeRefusal('收口快照异常，请核对原记录')
        body = body.replace(b'`pending`', ('`' + plan['sealed'] + '`').encode(), 1)
    outputs = {'progress': body}
    for field, raw in original.items():
        if field == 'progress':
            continue
        if not fresh and transaction.digest(raw) == plan['paths'][field][1]:
            outputs[field] = raw
            if field == 'status':
                _warn_replay(raw)
        elif field == 'status':
            outputs[field] = _status_bytes(raw, payload['summary'])
        elif field == 'validation':
            outputs[field] = (raw or b'') + entry
        elif activity is None:
            outputs[field] = raw
        else:
            outputs[field] = activity.prepare(paths['progress'], body, raw, plan['time'])
    if fresh:
        plan['paths'] = {k: [transaction.digest(original[k]), transaction.digest(v)] for k, v in outputs.items()}
        receipt = transaction.save(item, plan)
    elif any(transaction.digest(v) != plan['paths'][k][1] for k, v in outputs.items()):
        raise FinalizeRefusal('收口计划无法复原，请保留已有内容并核对原操作')
    if not paths['progress'].parent.exists():
        paths['progress'].parent.mkdir()
        transaction.sync(item)
    for field, path in paths.items():
        before, after = plan['paths'][field]
        if transaction.digest(original[field]) == after:
            continue
        if field == 'status':
            update_current_status(item, payload['summary'], before)
        else:
            if field == 'state':
                transaction.verify(plan, paths)
                activity.validate(paths['progress'], body)
            transaction.replace(path, outputs[field], before)
    transaction.verify(plan, paths, done=True)
    if activity is None and not plan.get('sealed'):
        plan['sealed'] = workspace_snapshot(project, paths['progress'].parent, paired=True)
        sealed = body.replace(b'`pending`', ('`' + plan['sealed'] + '`').encode(), 1)
        plan['paths']['progress'] = [transaction.digest(body), transaction.digest(sealed)]
        receipt = transaction.save(item, plan, receipt)
        transaction.replace(paths['progress'], sealed, transaction.digest(body))
        transaction.verify(plan, paths, done=True)
    result = {'recorded': True, 'pending_confirmation': True, 'path': str(paths['progress']),
              'fingerprint': plan['key']}
    if activity is not None:
        result = activity.result(paths['progress'], body)
    transaction.commit(item, receipt)
    return result


def _locked(project, item, payload, activity, recover, handoff_package=None):
    request = transaction.identity(payload)
    pending = transaction.load(item, request)
    if pending is not None:
        plan, receipt = pending
        if 'handoff_package' in plan and plan['handoff_package'] != handoff_package:
            raise FinalizeRefusal('跨端收口须使用相同运行包，重新核对交接快照和权限后续办')
        if not recover:
            raise FinalizeRefusal('上次收口未完成，请核对原输入并使用 --recover 续办')
        if handoff_package is not None and plan['version'] == 1:
            # 单端中断后第一次由跨端续办。在任何业务写入前保留跨端保护，二次中断也不能降级。
            transaction.verify(plan, transaction.targets(item, plan['key'], True))
            plan.update(version=2, handoff_package=handoff_package, input=payload,
                        handoff_target=transaction.identity(str(item.resolve())))
            receipt = transaction.save(item, plan, receipt)
        return _run_plan(project, item, plan, payload, activity, receipt)
    if activity is None:
        key, files = _legacy_target(project, item, payload)
        if files is None:
            return {'recorded': False, 'pending_confirmation': False, 'path': str(key)}
        if recover:
            raise FinalizeRefusal('未找到可续办的收口，请检查工作项和原输入')
        state = task_context.read_state(item) or task_context.legacy_state_payload(item)
        if state['status'] == 'archived':
            raise FinalizeRefusal('工作项已归档，请用新工作项引用原成果')
    else:
        key, files = fingerprint_for({'item': item.name, 'operation': payload['activity']['id']}), []
        target = transaction.targets(item, key, True)['progress']
        existing = activity.replay(target, request)
        if existing:
            return existing
    plan = {'version': 1, 'request': request, 'item': item.name, 'key': key, 'files': files, 'time': now_iso()}
    # 仅暂存将要记入本次收口的原始参数，供新会话只读复核。提交后随回执移除。
    plan['input'] = payload
    if handoff_package is not None:
        # 旧组合程序仅识别 v1，不能让它忽略跨端保护后续写。
        plan['version'] = 2
        plan['handoff_package'] = handoff_package
        plan['handoff_target'] = transaction.identity(str(item.resolve()))
    if activity is not None:
        plan['operation_id'] = activity.inputs['id']
    else:
        plan['no_anchor'] = not os.path.lexists(project / '.frontier-node.json')
    return _run_plan(project, item, plan, payload, activity)


def finalize(project: Path, item_id: str, summary: str, tests: list[str] | None = None,
             *, recover=False, activity=None, handoff_guard=None) -> dict[str, object]:
    if not summary.strip():
        raise FinalizeRefusal('收口摘要不能为空，请提供实际进展')
    if '\x00' in summary or any('\x00' in test for test in tests or []):
        raise FinalizeRefusal('收口内容不能包含 NUL 字符，请核对摘要和测试命令')
    project = Path(project).resolve()
    payload = {'item': item_id, 'summary': summary.strip(), 'tests': tests or []}
    if activity is not None:
        payload['activity'] = activity.inputs
    try:
        item = _item_root(project, item_id)
        review = handoff_guard() if handoff_guard else None  # 只读或快照失效时，不创建工作项锁。
        replay_target = None
        if review and review['decision'] != 'recover':
            key = fingerprint_for({'item': item_id, 'operation': activity.inputs['id']})
            target = transaction.targets(item, key, True)['progress']
            task_context.require_local_directory(target.parent)
            if os.path.lexists(target):
                # 已有进展只可核对原操作。全量产物预检放在锁外，锁内不允许回退到新写入。
                _preflight(item)
                replay_target = target
            elif review['decision'] == 'blocked':
                raise FinalizeRefusal('工作项受阻，请先复核恢复条件并显式解除阻塞')
            elif review['decision'] == 'reference':
                raise FinalizeRefusal('交接时该项仅供查阅，请先核实是否获准启动、重开或另建工作项')
        lock = task_context.state_lock_path(task_context.state_path(item))
        # 新检出或旧项目可能还没有锁文件。先只读预检，拒绝时不留下新文件。
        # 若期间已有其他写入器建锁，必须在同一把锁内重新判断。
        if replay_target is None and not os.path.lexists(lock):
            try:
                _preflight(item)
            except (ValueError, OSError):
                if not os.path.lexists(lock):
                    raise
        completing = activity is not None and activity.inputs['lifecycle'] == 'completed'
        record_id = activity.fields['id'] if completing else None
        with task_context.item_write(project, item, recover=recover, completing=completing,
                                     completion_record=record_id), ExitStack() as parents:
            package = None
            if review:
                # 父项只取共享锁。发生竞争立即退出，不在持有子项锁时等待父项。
                for row in review['chain'][1:]:
                    parent = item.parent / row['id']
                    task_context.require_local_directory(parent)
                    parents.enter_context(task_context.state_lock(task_context.state_path(parent), timeout=0, shared=True))
                package = handoff_guard()['runtime']['content_sha256']
            if replay_target is not None:
                task_context.require_idle_item(item)
                task_context.require_local_directory(replay_target.parent)
                result = activity.replay(replay_target, transaction.identity(payload))
                if result is None:
                    raise FinalizeRefusal('收口目标已存在但没有对应活动，请核对原文')
            else:
                _preflight(_item_root(project, item_id))
                result = _locked(project, item, payload, activity, recover, package)
            if not result['recorded']:
                # 重放跳过摘要写入，仍按锁内的当前原文提醒，人工修复后不再提示。
                _warn_replay(transaction.read(item / 'current-status.md'))
                if replay_target is not None and review['decision'] == 'blocked':
                    return result  # 不触发父链同步或外部登记。
    except ValueError as error:
        if isinstance(error.__cause__, OSError) and not isinstance(error, FinalizeRefusal):
            raise error.__cause__
        raise FinalizeRefusal(str(error)) from error
    if activity is not None and activity.inputs['lifecycle'] == 'in_progress':
        result['parent_warning'] = task_context.sync_parent(project, item)
    if result['recorded'] or activity is not None:
        # 响应可能在本地提交与登记之间丢失。按当前策略幂等核对，不重写本地活动。
        registration = task_context.after_local_write(project)
        if activity is not None:
            result['registration'] = registration
        if result['recorded']:
            snapshot = task_context.backup_after_save(project)
            if snapshot is not None:
                result['backup'] = snapshot
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="收口开发事实")
    parser.add_argument("project", type=Path); parser.add_argument("item_id"); parser.add_argument("--summary", required=True); parser.add_argument("--test", action="append", default=[])
    parser.add_argument('--recover', action='store_true', help='核对原输入并续办中断的收口')
    args = parser.parse_args()
    try:
        project = args.project.resolve()
    except (OSError, RuntimeError):
        print(f"无法收口：请核对项目路径和链接：{args.project}", file=sys.stderr)
        return 1
    try:
        result = finalize(project, args.item_id, args.summary, args.test, **({'recover': True} if args.recover else {}))
    except (FinalizeRefusal, OSError) as error:
        print(f"无法收口：{error}，请核对路径、权限和待恢复操作", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
