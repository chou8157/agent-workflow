"""组合包跨端交接。只读比对资料，沿用原收口事务，不持久保存授权。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

if __package__:
    from . import node_workflow
else:
    import node_workflow

SCRIPTS = node_workflow.STABLE_SCRIPT.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import finalize_context
import finalize_transaction as transaction
import resume_context
import task_context


def _runtime():
    if not (SCRIPTS / 'release_package.py').is_file():
        raise ValueError('跨端交接须使用已核实来源的完整组合包，请先核对双方入口')
    import release_package
    package = SCRIPTS.parent
    manifest = release_package.verify(package)
    info = json.loads((package / 'release-info.json').read_bytes())
    return {'version': manifest['version'], 'workflow_version': info['workflow_version'],
            'content_sha256': info['source']['content_sha256']}


def _verify(path, ref):
    try:
        raw = transaction.read(path)
        if raw is None:
            return False
        scope = ref.get('hash_scope', 'file')
        actual = node_workflow.evidence_digest(raw, ref['line_start'], ref['line_end'], scope)
        return isinstance(ref.get('sha256'), str) and actual == ref['sha256'].lower()
    except (OSError, ValueError):
        return False


def _recovery_sources(item, raw, state, state_digest):
    """只核对中断前的依据。状态可能已写入，但新活动尚不能当作成果。"""
    plan, _ = transaction.parse_plan(item, raw)
    task_context.require_local_directory(item / 'progress')
    combined = 'operation_id' in plan
    transaction.verify(plan, transaction.targets(item, plan['key'], combined))
    before, after = plan['paths']['state']
    if state_digest not in (before, after):
        raise ValueError('工作项状态与收口计划不一致，请保留现场')
    if combined and before != after and state_digest == after:
        records = state.get('activity_records')
        if (not isinstance(records, list) or not records or not isinstance(records[-1], dict)
                or records[-1].get('id') != 'closeout-' + plan['operation_id']):
            raise ValueError('工作项活动与收口计划不一致，请保留现场')
        return dict(state, activity_records=records[:-1])
    return state


def inspect(project, item_id):
    """手动指定已获准的项目与工作项。快照仅用于发现两次操作之间的变化。"""
    project = Path(project).resolve(strict=True)
    task_context.validate_work_item_id(item_id)
    runtime = _runtime()
    workflow = project / task_context.WORKFLOW_DIR
    root = task_context.work_items_dir(project)
    for directory in (workflow, root.parent, root):
        try:
            resume_context._directory(directory)
        except FileNotFoundError as error:
            raise ValueError(f'未找到 {directory.relative_to(project)}，请用 --project 指定工作空间根目录') from error
    files = {}

    def capture(path, *, optional=False):
        raw = transaction.read(path)
        name = path.relative_to(project).as_posix()
        if raw is None and not optional:
            raise ValueError(f'交接资料缺失，请先核对 {name}')
        files[name] = transaction.digest(raw)
        return raw

    version = capture(workflow / 'WORKFLOW_VERSION').decode().strip()
    if version != str(runtime['workflow_version']):
        raise ValueError('工作流结构与运行包版本不一致，请只读核对升级计划')
    agents = capture(project / 'AGENTS.md')
    capture(workflow / 'README.md')
    capture(root.parent / 'current-status.md')
    # 只核对公开约定的规则位置，不从 Markdown 提取路径或递归扫描可选模块。
    for folder, names in (('00-core', ('workflow.md', 'preferences.md')),
                          ('10-project', ('conventions.md',)),
                          ('20-gates', ('task-gates.md', 'quality-gates.md', 'safety-gates.md'))):
        directory = workflow / folder
        if os.path.lexists(directory):
            resume_context._directory(directory)
            for name in names:
                capture(directory / name, optional=True)
    chain = []
    visited = set()
    current = item_id
    while current is not None:
        task_context.validate_work_item_id(current)
        if current in visited:
            raise ValueError('工作项父链成环，请先核对依赖')
        visited.add(current)
        item = root / current
        if not item.is_dir():
            raise ValueError(f'工作项不存在或目录不可访问：{current}，请核对项目和工作项 ID')
        resume_context._directory(item)
        marker = item / task_context.PENDING
        if current != item_id and os.path.lexists(marker):
            raise ValueError('父项有未完成收口，请先核对父项')
        state = json.loads(capture(task_context.state_path(item)))
        if not isinstance(state, dict):
            raise ValueError('工作项状态必须是对象')
        task_context.validate_state(state, current)
        capture(item / 'README.md')
        capture(item / 'work-item.md')
        status_page = capture(item / 'current-status.md')
        row = {'id': current, 'status': state['status']}
        if state['status'] == 'blocked':
            if not isinstance(state['blocked_reason'], str) or not state['blocked_reason'].strip():
                raise ValueError('阻塞原因格式不正确，请核对工作项状态')
            row['blocked_reason'] = state['blocked_reason']
        chain.append(row)
        if current == item_id:
            target = state
            summary_review = finalize_context.summary_needs_review(status_page)
            capture(item / 'validation-log.md', optional=True)
            pending = capture(marker, optional=True)
        current = state['parent']

    item = root / item_id
    result = {'runtime': runtime, 'chain': chain, 'evidence': [], 'gaps': []}
    if pending is not None:
        # 部分写入不能当作新成果，也不向普通查看者返回中断参数。
        chain[0] = {'id': item_id, 'status': 'pending'}
        decision = 'recover'
        try:
            state_name = task_context.state_path(item).relative_to(project).as_posix()
            previous = _recovery_sources(item, pending, target, files[state_name])
        except ValueError as error:
            result['gaps'].append(str(error))
            decision = 'review'
        else:
            prior = {'evidence': [], 'gaps': []}
            if (previous.get('activity_records', []) != [] and
                    not resume_context._evidence(prior, project, item, previous, verify=_verify)):
                result['gaps'].append('中断前近期活动的证据缺失或已变化，请先核对原文。')
                decision = 'review'
    else:
        decision = 'resume' if target['status'] == 'in_progress' else 'reference'
        if target.get('activity_records', []) != []:
            if not resume_context._evidence(result, project, item, target, verify=_verify):
                decision = 'review'
    if any(row['status'] != 'in_progress' for row in chain[1:]) or (
            pending is None and target['status'] == 'blocked'):
        decision = 'blocked'
    # 沿用检查器的入口判断，只提示人工核对，不改变证据和生命周期决策。
    if task_context.WORKFLOW_DIR not in agents.decode('utf-8', errors='replace'):
        result['gaps'].append('AGENTS.md 未提到 .agent-workflow/，请核对入口建议是否已合并，保留原有规则。')
    if summary_review:
        result['gaps'].append(f'{item_id}/current-status.md 的自动收口摘要归属不明，请回读进展和活动记录。')
    result['decision'] = decision
    result['notice'] = '只读核对。摘要一致仅说明引用未变。请回读原文并复核当前授权、阻塞和下一步。'
    result['snapshot'] = transaction.identity({'project': str(project), 'files': files, 'result': result})
    return result


def guard(project, item_id, expected, access, source_package, writers_stopped):
    """调用方逐次核实最新授权。摘要不授予写权限，也不代替宿主权限控制。"""
    if access != 'write':
        raise ValueError('只读或写入授权未核实，请先核对本次权限')
    if not expected:
        raise ValueError('缺少交接快照，请先运行 handoff')
    if writers_stopped is not True:
        raise ValueError('尚未确认原端停写，暂时只读接手')
    if not source_package:
        raise ValueError('缺少原端运行包内容摘要，请先核对交出方记录')
    result = inspect(project, item_id)
    if source_package != result['runtime']['content_sha256']:
        raise ValueError('两端运行包内容不一致，请切回相同完整包再接手')
    if result['snapshot'] != expected:
        raise ValueError('交接后项目、运行包或依据已变化，请重新核对 handoff 结果和授权')
    if any(row['status'] != 'in_progress' for row in result['chain'][1:]):
        raise ValueError('父项受阻或未在进行中，请先复核恢复条件')
    if result['decision'] == 'review':
        raise ValueError('交接证据或回执未通过校验，请先核对差异。' + ' '.join(result['gaps']))
    # 新检出可能没有任何锁文件。先检查整条父链，避免碰到只读祖先时在沿途留下锁。
    for row in result['chain'][1:]:
        parent = task_context.work_items_dir(project) / row['id']
        lock = task_context.state_lock_path(task_context.state_path(parent))
        if os.path.lexists(lock):
            resume_context._regular(lock)
            if os.access(lock, os.R_OK):
                continue
        elif parent.stat().st_mode & 0o222 and os.access(parent, os.W_OK):
            continue
        raise ValueError(f'父项 {parent.name} 无法读取或创建共享锁，请核对目录权限后重试')
    return result
