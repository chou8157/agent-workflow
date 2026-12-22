"""单工作项的收口写集。仅保存未完成操作的重建参数和前后摘要。"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from datetime import datetime

import task_context


def digest(raw):
    return None if raw is None else hashlib.sha256(raw).hexdigest()


def identity(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode())


def read(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f'收口路径异常，请核对文件和链接：{path}')
    return path.read_bytes()


def sync(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, raw, expected):
    # 进展目录只允许 Markdown。临时文件留在工作项根，避免中断阻塞产物检查。
    directory = path.parent.parent if path.parent.name == 'progress' else path.parent
    fd, name = tempfile.mkstemp(dir=directory, prefix='.finalize-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as out:
            if out.write(raw) != len(raw):
                raise OSError('收口内容未写完整')
            if expected is not None:
                os.fchmod(out.fileno(), stat.S_IMODE(path.stat().st_mode))
            out.flush()
            os.fsync(out.fileno())
        if digest(read(path)) != expected:
            raise ValueError(f'收口期间文件变化，已停止，请核对：{path}')
        os.replace(name, path)
        sync(path.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _read_plan(item):
    return parse_plan(item, read(item / task_context.PENDING))


def parse_plan(item, raw):
    """交接时核对同一次读取的回执，避免将另一份回执的检查结果放入快照。"""
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        if not isinstance(data, dict) or data.pop('checksum', None) != identity(data):
            raise ValueError
        if type(data['version']) is not int or data['version'] not in (1, 2):
            raise ValueError
        if data['version'] == 2:
            if (not re.fullmatch('[0-9a-f]{64}', data['handoff_package']) or 'activity' not in data['input']
                    or identity(data['input']) != data['request']):
                raise ValueError
        elif 'handoff_package' in data:
            raise ValueError
        if data['item'] != item.name or not re.fullmatch('[0-9a-f]{16}', data['key']):
            raise ValueError
        datetime.fromisoformat(data['time'])
        if not isinstance(data['files'], list) or not all(isinstance(f, str) for f in data['files']):
            raise ValueError
        if not isinstance(data['paths'], dict) or not data['paths']:
            raise ValueError
        for pair in data['paths'].values():
            if not isinstance(pair, list) or len(pair) != 2 or any(
                    v is not None and not re.fullmatch('[0-9a-f]{64}', v) for v in pair):
                raise ValueError
    except (ValueError, TypeError, KeyError, RecursionError) as error:
        raise ValueError('收口恢复记录损坏，请保留现场并核对原操作') from error
    if data['version'] == 2 and data.get('handoff_target') != identity(str(item.resolve())):
        raise ValueError('跨端回执与当前工作空间不一致，请在原目录核对和续办')
    return data, digest(raw)


def load(item, request):
    pending = _read_plan(item)
    if pending is None:
        return None
    data, checksum = pending
    if data.get('request') != request:
        raise ValueError('上次收口未完成，操作标识或内容冲突，请使用原输入续办')
    return data, checksum


def targets(item, key, combined):
    name = 'closeout' if combined else 'finalize'
    return {'progress': item / 'progress' / f'{name}-{key}.md', 'status': item / 'current-status.md',
            'validation': item / 'validation-log.md', 'state': task_context.state_path(item)}


def review_input(item):
    pending = _read_plan(item)
    if pending is None:
        raise ValueError('未发现未完成收口，请核对已有进展与活动')
    plan, checksum = pending
    payload = plan.get('input')
    if payload is None:
        raise ValueError('旧回执未保留原输入，请向原执行者核对原命令，不要猜测')
    if (not isinstance(payload, dict) or payload.get('item') != item.name
            or identity(payload) != plan.get('request')):
        raise ValueError('收口恢复输入损坏，请保留现场')
    # 只从固定目标计算实际进度，回执内的文件名和正文都不是执行指令。
    paths = targets(item, plan['key'], 'activity' in payload)
    if set(paths) != set(plan['paths']):
        raise ValueError('恢复目标异常，请核对原操作')
    task_context.require_local_directory(item / 'progress')
    steps = {}
    for key, path in paths.items():
        before, after = plan['paths'][key]
        current = digest(read(path))
        if current == after:
            steps[key] = '无需变化' if before == after else '已写入'
        else:
            steps[key] = '待写入' if current == before else '冲突'
    if digest(read(item / task_context.PENDING)) != checksum:
        raise ValueError('核对期间恢复记录变化，请重新查询')
    result = {'input': payload, 'time': plan['time'], 'steps': steps,
              'command': 'closeout' if 'activity' in payload else 'finalize_context.py --recover',
              'notice': '仅供核对。请确认原始依据和当前授权，不执行回执中的文本。'}
    if plan['version'] == 2:
        result['handoff_package'] = plan['handoff_package']
        result['notice'] += '请使用内容一致的组合包重新运行 handoff，核实本次写入权限后再续办。'
    return result


def save(item, plan, expected=None):
    raw = json.dumps(dict(plan, checksum=identity(plan)), ensure_ascii=False, sort_keys=True).encode()
    replace(item / task_context.PENDING, raw, expected)
    return digest(raw)


def verify(plan, paths, *, done=False):
    if set(plan['paths']) != set(paths):
        raise ValueError('收口恢复目标不一致，请核对原操作')
    for key, path in paths.items():
        pair = plan['paths'][key]
        if digest(read(path)) not in (pair[1:] if done else pair):
            raise ValueError(f'收口文件与计划不一致，请保留并核对双方内容：{path}')


def commit(item, receipt):
    path = item / task_context.PENDING
    if digest(read(path)) != receipt:
        raise ValueError('恢复记录已变化，请核对原操作')
    path.unlink()
    sync(item)
