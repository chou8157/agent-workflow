#!/usr/bin/env python3
"""只读定位本地工作项和接手资料，不执行工作项或文档指令。"""
from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timezone
import json
import stat
import sys
from collections import Counter, deque
from pathlib import Path

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import task_context


PENDING = task_context.PENDING
NOTICE = ('只读定位。生命周期以 .state.json 为准。请按项目要求阅读原文，核对授权、'
          '阻塞、取舍与下一步。历史和证据正文未核验，未完成工作不计成果。')


def _directory(path):
    task_context.require_local_directory(path)
    if not path.is_dir():
        raise FileNotFoundError


def _regular(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('需要独立普通文件')


def _interrupted(project, item, gaps, pending):
    marker = item / PENDING
    try:
        marker.lstat()  # 包括损坏的链接。绝不打开、解释或删除标记。
    except FileNotFoundError:
        return False
    except OSError:
        gaps.append(f'无法检查 {marker.relative_to(project)}。')
    else:
        pending.append(str(marker.relative_to(project)))
    return True


def _inventory(project, root, requested, gaps, pending, *, brief=False):
    """指定项只沿父链读取。自动选择需先确认整个候选范围，旧正文不参与推断。"""
    states = {}
    queue = deque([requested] if requested else sorted(p.name for p in root.iterdir() if p.name.startswith('W-')))
    while queue:
        name = queue.popleft()
        try:
            task_context.validate_work_item_id(name)
        except ValueError:
            gaps.append('工作项目录含非法 ID，请核对 work-items/。')
            continue
        item = root / name
        try:
            _directory(item)
        except (ValueError, OSError):
            gaps.append(f'{item.relative_to(project)} 缺失、不可访问、为链接或含嵌套项目。')
            continue
        if _interrupted(project, item, gaps, pending):
            continue
        path = task_context.state_path(item)
        try:
            _regular(path)
            state = task_context.read_state(item)
            if _interrupted(project, item, gaps, pending):
                continue
            if state is None:
                raise FileNotFoundError
            parent = state['parent']
            if parent is not None:
                task_context.validate_work_item_id(parent)
            if state['status'] == 'blocked' and (not isinstance(state['blocked_reason'], str)
                                                  or not state['blocked_reason'].strip()):
                raise ValueError('阻塞原因格式不正确')
        except FileNotFoundError:
            gaps.append(f'{path.relative_to(project)} 缺失，请只读核对旧工作项。')
            continue
        except task_context.DuplicateStateKey as error:
            gaps.append(str(error))
            continue
        except (OSError, ValueError, RecursionError):
            gaps.append(f'{path.relative_to(project)} 不可安全读取或状态、父项 ID 无效。')
            continue
        # 不在清单中保留历史任务的活动正文或其他扩展字段。
        states[name] = {key: state.get(key) for key in ('id', 'title', 'status', 'parent', 'blocked_reason')}
        if brief:
            states[name] = _brief_row(state, item.relative_to(project))
        elif name == requested or (not requested and state['status'] == 'in_progress'):
            states[name]['activity_records'] = state.get('activity_records')
        if requested and parent and parent not in states:
            queue.append(parent)
    return states


def _single_line(value):
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in value).split())


def _brief_row(state, relative):
    records = state.get('activity_records')
    last = records[-1] if isinstance(records, list) and records else None
    summary = last.get('summary') if isinstance(last, dict) else None
    text = _single_line(summary) if isinstance(summary, str) else ''
    return dict(id=state['id'], title=_single_line(state['title']), type=_single_line(state['type']),
                status=state['status'], parent=state['parent'], updated_at=state['updated_at'],
                summary=text[:80] or None, summary_truncated=len(text) > 80,
                path=str(relative / 'README.md'))


def brief_list(project, *, status=None, parent=None, page=1, limit=5, snapshot=None):
    """只读列出可排序的工作项。缺口独立列示，不触发自动接手或读取证据。"""
    if parent is not None:
        task_context.validate_work_item_id(parent)
    if page < 1 or limit < 1:
        raise ValueError('页码和每页条数必须为正整数。')
    root = task_context.work_items_dir(project)
    gaps, pending = [], []
    for directory in (root.parent.parent, root.parent, root):
        _directory(directory)
    states = _inventory(project, root, None, gaps, pending, brief=True)
    times = {}
    for name, row in states.items():
        try:
            when = datetime.fromisoformat(row['updated_at'])
            if when.tzinfo is None:
                raise ValueError
            times[name] = when.astimezone(timezone.utc)
        except (ValueError, OverflowError):
            gaps.append(f'{name} 的 updated_at 缺少时区或时间无效，未参与排序。')
    rows = [row for name, row in states.items() if name in times
            and (status is None or row['status'] == status)
            and (parent is None or row['parent'] == parent)]
    # 清单按 ID 升序读取，稳定排序保留同一时刻的 ID 顺序。
    rows.sort(key=lambda row: times[row['id']], reverse=True)
    payload = json.dumps([status, parent, limit, rows, gaps, pending], sort_keys=True)
    token = hashlib.sha256(payload.encode()).hexdigest()[:20]
    if snapshot is not None and snapshot != token:
        raise ValueError('列表或筛选条件已变化，请从第一页刷新。')
    start, end = (page - 1) * limit, page * limit
    visible = rows[start:end]
    return dict(items=visible, total=len(rows), page=page, limit=limit, snapshot=token,
                truncated=len(rows) > len(visible), next_page=page + 1 if end < len(rows) else None,
                gaps=gaps, pending=pending, notice='只读浏览。末条活动不代表验收。翻页请沿用筛选条件和快照，变化时刷新。')


def _candidates(states, gaps):
    """一次检查各父链。父项即使只剩已结束或受阻的子项，也不自动成为叶子。"""
    parents = {state['parent'] for state in states.values()}
    blocked, ended = {}, {}
    for name in states:
        chain = {}
        current = name
        while current and current not in blocked:
            if current in chain:
                gaps.append(f'{current} 的 .state.json 父链成环，请核对 parent。')
                return []
            if current not in states:
                gaps.append(f'{name} 的父链缺少 {current}，请核对 .state.json。')
                return []
            chain[current] = states[current]['status']
            current = states[current]['parent']
        for child in reversed(chain):
            status = chain[child]
            ended[child] = child if status in ('completed', 'archived') else ended.get(current)
            if status in ('planned', 'in_progress', 'blocked') and ended[child]:
                gaps.append(f'子项 {child} 仍为 {status}，父项 {ended[child]} 已结束，请复核双方状态和整体验收。')
            blocked[child] = status in ('planned', 'blocked') or blocked.get(current, False)
            current = child
    return [name for name, state in states.items()
            if state['status'] == 'in_progress' and name not in parents and not blocked[name]]


def _choose(states, requested, status_only, result):
    if result['pending']:
        return 'recover', None, '发现未完成收口，请优先恢复。核对权限后用 --recovery-input 工作项ID 只读查看原输入，勿重复执行。'
    candidates = _candidates(states, result['gaps'])
    if result['gaps']:
        return 'review', None, '状态或父链不完整，请先核对缺口。'
    if status_only:
        result['counts'] = dict(Counter(state['status'] for state in states.values()))
        return 'status', None, f'本地共 {len(states)} 个工作项，仅查看状态。'
    if requested:
        if states[requested]['status'] in ('planned', 'completed', 'archived'):
            return 'reference', requested, '只查阅指定项，不启动、重开或更改状态。'
        if not candidates:
            return 'blocked', requested, '指定项受阻或父项尚未启动、已受阻，只查阅阻塞与恢复条件。'
        return 'resume', requested, '按指定工作项定位上下文。'
    result['candidates'] = candidates
    if len(candidates) == 1:
        return 'resume', candidates[0], '仅有一个进行中且父链未受阻的叶子项。'
    if candidates:
        return 'choose', None, '有多个进行中的叶子项，请确认目标后用 --item 指定。'
    if (any(state['status'] == 'blocked' for state in states.values()) or
            any(state['status'] == 'in_progress' and state['parent'] and
                states[state['parent']]['status'] == 'planned' for state in states.values())):
        return 'blocked', None, '无可接手叶子项，请核对受阻项、父项依赖和恢复条件。'
    if any(state['status'] == 'in_progress' for state in states.values()):
        return 'idle', None, '仅有父项在进行，请核对待办和整体验收，等待指定目标。'
    return 'idle', None, '没有进行中的工作项，请查看公共状态和待办，等待指定目标。'


def _entry(result, project, path, purpose, *, directory=False, optional=False):
    relative = str(path.relative_to(project))
    try:
        if directory:
            _directory(path)
        else:
            _regular(path)
    except FileNotFoundError:
        if not optional:
            result['gaps'].append(f'缺少{purpose}入口 {relative}。')
    except (ValueError, OSError):
        result['gaps'].append(f'{purpose}入口不安全或不可访问，已跳过 {relative}。')
    else:
        result['context'].append(dict(path=relative, purpose=purpose))


def _evidence(result, project, item, state, *, verify=None):
    """定位本项的 Markdown 引用。仅跨端显式核对时读取通过路径检查的正文。"""
    source = str(task_context.state_path(item).relative_to(project)) + '#/activity_records'
    records = state.get('activity_records')
    if not isinstance(records, list) or not records:
        result['gaps'].append(f'{source} 暂无可列的活动依据，请核对进展原文。')
        return False
    complete = True
    if len(records) > 3:
        result['gaps'].append(f'{source} 共 {len(records)} 条，按存储顺序仅列末 3 条的引用。')
    for index in range(max(0, len(records) - 3), len(records)):
        record = records[index]
        refs = record.get('evidence_refs') if isinstance(record, dict) else None
        pointer = f'{source}/{index}/evidence_refs'
        if not isinstance(refs, list) or not refs:
            result['gaps'].append(f'{pointer} 缺少依据。')
            complete = False
            continue
        for offset, ref in enumerate(refs):
            location = f'{pointer}/{offset}'
            try:
                relative = Path(ref['path'])
                local = relative.relative_to(item.relative_to(project))
                first, last = ref['line_start'], ref['line_end']
                if ('..' in local.parts or local.suffix != '.md' or 'evidence' in local.parts or
                        not str(local).isprintable() or type(first) is not int or type(last) is not int or
                        not 1 <= first <= last):
                    raise ValueError
                for parent in reversed(local.parents):
                    _directory(item / parent)
                _regular(project / relative)
            except (OSError, TypeError, KeyError, ValueError):
                result['gaps'].append(f'{location} 引用缺失、格式异常或超出本项安全范围，未展开。')
                complete = False
                continue
            status = record.get('status')
            entry = dict(source=location, path=str(relative), line_start=first, line_end=last,
                         activity_status=status if status in task_context.VALID_STATUSES else None)
            if verify is not None:
                entry['verified'] = verify(project / relative, ref)
                if not entry['verified']:
                    complete = False
                    result['gaps'].append(f'{location} 证据变化或无法校验，请核对原文。')
            result['evidence'].append(entry)
    return complete


def resume_context(project: Path, item_id: str | None = None, *, status_only: bool = False) -> dict:
    if item_id is not None:
        task_context.validate_work_item_id(item_id)
    project = Path(project).resolve()
    if not project.is_dir():
        raise ValueError('项目目录不存在或不可访问。')
    root = task_context.work_items_dir(project)
    result = dict(items=[], candidates=[], pending=[], context=[], evidence=[], gaps=[], notice=NOTICE)
    states = {}
    entries = [(project / 'AGENTS.md', '项目约束')]
    workflow = project / task_context.WORKFLOW_DIR
    try:
        for directory in (workflow, root.parent, root):
            _directory(directory)
            if directory == workflow:
                entries.append((workflow / 'README.md', '工作流导航'))
            elif directory == root.parent:
                entries.append((root.parent / 'current-status.md', '公共状态和待办'))
        states = _inventory(project, root, item_id, result['gaps'], result['pending'])
    except (ValueError, OSError):
        result['gaps'].append(f'{directory.relative_to(project)} 缺失、不可访问、为链接或含嵌套项目。')
    # 指定项不查兄弟项。只有完整候选清单才能给出直接子项的分母。
    children = {}
    if not item_id and not result['gaps'] and not result['pending']:
        for child in states.values():
            if child['parent']:
                children.setdefault(child['parent'], Counter())[child['status']] += 1
    for state in states.values():
        if item_id or state['status'] not in ('completed', 'archived'):
            row = {key: state[key] for key in ('id', 'title', 'status', 'parent')}
            row['source'] = str(task_context.state_path(root / state['id']).relative_to(project))
            if state['status'] == 'blocked':
                row['blocked_reason'] = state['blocked_reason']
            if state['id'] in children:
                counts = children[state['id']]
                total = sum(counts.values())
                row['children'] = {'total': total, 'completed': counts['completed'], 'blocked': counts['blocked'],
                                   'needs_acceptance': counts['completed'] == total}
            result['items'].append(row)
    decision, selected, reason = _choose(states, item_id, status_only, result)
    result.update(decision=decision, selected=selected, reason=reason)
    for path, purpose in entries:
        _entry(result, project, path, purpose)
    if result['pending']:
        result['pending_items'] = [Path(path).parent.name for path in result['pending']]
    detail = selected or (item_id if item_id in result.get('pending_items', []) else None)
    if detail:
        item = root / detail
        for name, purpose in [('README.md', '工作项入口'), ('current-status.md', '进展、阻塞与下一步'),
                              ('work-item.md', '目标、范围和验收标准')]:
            _entry(result, project, item / name, purpose)
        if not selected:
            return result  # 只给中断项的必读入口，不引用尚未提交的状态或证据。
        parent = states[selected]['parent']
        while parent:
            _entry(result, project, root / parent / 'work-item.md', '父项目标')
            _entry(result, project, root / parent / 'current-status.md', '父项依赖与限制')
            parent = states[parent]['parent']
        for name, purpose in [('changes', '决策与变更'), ('progress', '阶段依据')]:
            _entry(result, project, item / name, '按需查' + purpose, directory=True, optional=True)
        _entry(result, project, item / 'validation-log.md', '按需查验证记录', optional=True)
        _entry(result, project, root.parent / 'decision-log.md', '按需查公共决策', optional=True)
        unpaired = task_context.unpaired_progress(item, states[selected])
        if unpaired:
            result['gaps'].append(f'有 {len(unpaired)} 份分步收口未直接关联活动，请核对是否另用证据，勿重复补记。')
            result['unpaired_progress'] = unpaired
        _evidence(result, project, item, states[selected])
    return result


def _text(result):
    yield result['reason']
    if result.get('counts'):
        yield '  '.join(f'{key} {count}' for key, count in result['counts'].items())
    for marker in result['pending']:
        yield f'待恢复 {Path(marker).parent.name}（{marker}）'
    for row in result['items']:
        name = row['id']
        tag = '定位' if name == result['selected'] else '候选' if name in result['candidates'] else '状态'
        parent = f"（父项 {row['parent']}）" if row['parent'] else ''
        details = row['title'] + ('，受阻原因 ' + row['blocked_reason'] if 'blocked_reason' in row else '')
        yield f"{tag} {name} [{row['status']}] {json.dumps(details, ensure_ascii=False)}{parent}"
        if 'children' in row:
            group = row['children']
            suffix = '，待整体验收' if group['needs_acceptance'] else ''
            if group['blocked']:
                suffix += f"，{group['blocked']} 项受阻，请核对依赖"
            yield f"子项已完成 {group['completed']}/{group['total']} 项{suffix}"
    # 人读输出将同一目录只写一次。JSON 和活动证据始终保留项目相对路径。
    groups = {}
    for entry in result['context']:
        path = Path(entry['path'])
        groups.setdefault(path.parent, []).append(f"{path.name}（{entry['purpose']}）")
    for directory, entries in groups.items():
        prefix = '' if directory == Path('.') else directory.as_posix() + '/  '
        yield prefix + '、'.join(entries)
    for ref in result['evidence']:
        yield (f"依据（活动状态 {ref['activity_status'] or '未知'}，未核验） "
               f"{ref['path']}:{ref['line_start']}-{ref['line_end']}  ← {ref['source']}")
    for path in result.get('unpaired_progress', [])[:3]:
        yield f'分步记录  {path}'
    for gap in result['gaps']:
        yield f'缺口  {gap}'
    yield result['notice']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path, help='指定工作空间根目录，不向上寻找仓库。')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--item', help='只定位指定工作项和父链，例如 W-report。')
    mode.add_argument('--recovery-input', metavar='W-ID', help='只读核对指定工作项未完成收口的原输入，输出 JSON。')
    mode.add_argument('--status', action='store_true', help='只看工作空间状态，不展开工作项。')
    parser.add_argument('--json', action='store_true', help='输出机器可读 JSON。')
    args = parser.parse_args(argv)
    try:
        if args.recovery_input is not None:
            import finalize_transaction
            task_context.validate_work_item_id(args.recovery_input)
            project = args.project.resolve()
            root = task_context.work_items_dir(project)
            item = root / args.recovery_input
            for directory in (project / task_context.WORKFLOW_DIR, root.parent, root, item):
                _directory(directory)
            print(json.dumps(finalize_transaction.review_input(item), ensure_ascii=False, indent=2))
            return 0
        result = resume_context(args.project, args.item, status_only=args.status)
    except (OSError, ValueError, RuntimeError) as error:
        print(f'无法定位工作项，{error}', file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else '\n'.join(_text(result)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
