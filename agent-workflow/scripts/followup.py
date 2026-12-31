#!/usr/bin/env python3
"""只在当前工作空间查询待办、追溯历史或登记用户主动反馈。"""
import argparse
from datetime import date
import json
import re
import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

import document_baseline
import followup_sources as sources
import task_context
import workspace_assets as assets
from workspace_store import checked

LOG = 'feedback-events.md'
HEADER = '# 本地反馈事件\n\n<!-- agent-workflow:feedback-v1 -->\n\n```jsonl\n'
END = '```\n'
COMMON = {'id', 'request', 'date', 'action'}
FIELDS = {'report': {'source', 'scene', 'version', 'symptom', 'impact'},
          'link': {'targets'}, 'merge': {'target', 'reason'}, 'close': {'reason'},
          'visit': {'result'}, 'defer': {'reason', 'review'}}
IDENTIFIER = re.compile(r'FB-[a-zA-Z0-9][a-zA-Z0-9-]{0,60}')


class Invalid(ValueError):
    """可直接显示的错误，不包含原始输入。"""


def check_text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 240 or not value.isprintable():
        raise Invalid('每项须为 1 到 240 字的单行脱敏摘要')
    try:
        assets._check_text(value, ())
    except ValueError:
        raise Invalid('请先移除凭据、路径或限期保留的内容') from None
    if re.search(r'[/\\]|https?:|\S+@\S+|```', value, re.I):
        raise Invalid('请移除链接、路径、邮箱或代码块')


def validate(event, cases):
    if not isinstance(event, dict) or not COMMON <= event.keys():
        raise Invalid('需要 id、request、date 和 action')
    for field in COMMON:
        check_text(event[field])
    key, action = event['id'], event['action']
    if not IDENTIFIER.fullmatch(key) or not re.fullmatch(r'[\w-]{1,80}', event['request']):
        raise Invalid('请核对 FB- 编号和稳定的请求编号')
    if date.fromisoformat(event['date']).isoformat() != event['date']:
        raise Invalid('日期须为 YYYY-MM-DD')
    fields = FIELDS.get(action)
    if fields is None:
        raise Invalid('未识别的反馈操作')
    case = cases.get(key)
    if case and 'target' in case:
        raise Invalid('该条已合并，请使用最终反馈编号')
    if action != 'report' and (not case or case.get('closed')):
        raise Invalid('请先登记初次反馈或真实复发')
    if action == 'report' and case:
        fields = fields | {'reason'}
    if event.keys() != COMMON | fields:
        raise Invalid('请核对本操作的字段，独立复发须附关联依据，禁止附加原件')
    for field in fields - {'targets'}:
        check_text(event[field])
    if action == 'link':
        targets = event['targets']
        if not isinstance(targets, dict) or not 1 <= len(targets) <= 12:
            raise Invalid('请逐项提供本地编号和关联依据')
        for target, reason in targets.items():
            check_text(target)
            check_text(reason)
    if action == 'merge':
        other = cases.get(event['target'])
        if not other or other is case or other.get('target') or other.get('closed'):
            raise Invalid('只能合并到另一条仍在跟进的反馈')


def apply(cases, event, line):
    validate(event, cases)
    key, action = event['id'], event['action']
    if key not in cases:
        cases[key] = dict(id=key, events=[], sources=[], reports=0, versions=[], targets={})
    case = cases[key]
    case['events'].append(event)
    case['sources'].append(f'{LOG}:{line}')
    case['last'] = action
    if action == 'report':
        case['reports'] += 1
        if event['version'] not in case['versions']:
            case['versions'].append(event['version'])
        case.update(title=event['symptom'], closed=False)
    elif action == 'link':
        case['targets'] = event['targets']
    elif action == 'merge':
        case['target'] = event['target']
        other = cases[event['target']]
        other.setdefault('merged', []).append(key)
        other['reports'] += case['reports']
        other['versions'] = list(dict.fromkeys(other['versions'] + case['versions']))
        other['targets'] = {**case['targets'], **other['targets']}
        other['last'] = 'merge'
    elif action in ('close', 'visit'):
        case['closed'] = True


def replay(text):
    cases, requests = {}, {}
    if text is None:
        return cases, requests
    if not text.startswith(HEADER) or not text.endswith(END):
        raise Invalid('同名文件非受管记录或不完整，原文已保留')
    body = text[len(HEADER):-len(END)]
    if not body.endswith('\n'):
        raise Invalid('反馈记录不完整，请先核对原文')
    for line, raw in enumerate(body[:-1].split('\n'), HEADER.count('\n') + 1):
        event = assets._json(raw)
        apply(cases, event, line)
        if event['request'] in requests:
            raise Invalid('历史请求编号重复，请核对原文')
        requests[event['request']] = event
    return cases, requests


def resolve(root, rows, key):
    if key not in rows and task_context.WORK_ITEM_ID_RE.fullmatch(key):
        item = sources.work(root, key)
        if item:
            rows[key] = item
    return rows.get(key)


def linked_rows(root, rows, case):
    links = {}
    for key in case['targets']:
        row = resolve(root, rows, key)
        if row and row.get('target') and not row.get('conflicts'):
            row = rows.get(row['target'])
        if not row:
            row = sources.entry(key, '去向缺失，请核对原文', '未知', '')
            sources.conflict(row, '原始去向不可用')
        # 原始去向可能在登记之后合流，按最终编号只计一次。
        links[row['id']] = row
    return list(links.values())


def project(root, rows, cases):
    # 只投影当前事实。反馈不复制修复状态，也不把完成工作项推断为发布。
    for case in cases.values():
        links = linked_rows(root, rows, case)
        case['links'] = links
        active = [row for row in links if row['stage'] != sources.HISTORY]
        if case.get('closed') or case.get('target'):
            stage = sources.HISTORY
        elif case['last'] in ('report', 'merge') or any(row.get('conflicts') for row in links):
            stage = '待核实'
        elif case['last'] == 'defer':
            stage = '待处理'
        elif active:
            stage = min((row['stage'] for row in active), key=sources.STAGES.index)
            case['represented'] = True
        else:
            stage = '待回访'
        case['stage'] = stage
        for row in links:
            row.setdefault('feedback', []).append(case['id'])
    # 看板认领关系只作引用。按类别查询仍能单独查看已关联工作项。
    for row in rows.values():
        owner = rows.get(row.get('owner'))
        if owner and row['stage'] != sources.HISTORY and owner['stage'] != sources.HISTORY:
            owner['represented'] = True
    rows.update(cases)


def record(root, event):
    root = checked(root)
    with task_context._workflow_write(root, exclusive=True):
        if assets._read(root, '.agent-workflow/WORKFLOW_VERSION').strip() != b'7':
            raise Invalid('登记前先核对工作空间版本，本入口仅写入 v7')
        text = sources.read(root, LOG)
        cases, requests = replay(text)
        if isinstance(event, dict) and isinstance(event.get('request'), str) and event['request'] in requests:
            if requests[event['request']] != event:
                raise Invalid('请求编号已用于其他内容，请核对原请求')
            return {'id': event['id'], 'recorded': False}
        validate(event, cases)
        if event['action'] in ('link', 'visit'):
            rows, _ = sources.collect(root)
            if event['action'] == 'link':
                for key in event['targets']:
                    row = resolve(root, rows, key)
                    if not row or row.get('conflicts') or row.get('target'):
                        raise Invalid('请引用已核对的本地最终编号及依据')
            else:
                project(root, rows, cases)
                if cases[event['id']]['stage'] != '待回访':
                    raise Invalid('请先核实关联去向，尚未进入待回访')
        prefix = HEADER if text is None else text[:-len(END)]
        raw = (prefix + json.dumps(event, ensure_ascii=False, sort_keys=True) + '\n' + END).encode()
        if len(raw) > assets.MAX_FILE_BYTES:
            raise Invalid('本地反馈文件已达上限，请先核对归档安排')
        if sources.read(root, LOG) != text:
            raise Invalid('反馈文件已变化，请重新读取')
        document_baseline._write_atomic(root / assets.RECORDS / LOG, raw, replace=text is not None)
        return {'id': event['id'], 'recorded': True}


def _month_matches(cases, month):
    # 从最终反馈逐层查原号，每条事件只查一次。旧号按自身事件进历史，当前去向只取最终关联。
    dated = set()
    for case in cases.values():
        if case.get('target'):
            continue
        pending = [case]
        while pending:
            source = pending.pop()
            if any(e['date'].startswith(month + '-') for e in source['events']):
                dated.add(source['id'])
                dated.add(case['id'])
            pending.extend(cases[key] for key in source.get('merged', ()))
        if case['id'] in dated:
            dated.update(link['id'] for link in case['links'])
    return dated


def query(root, *, key=None, history=False, kind=None, stage=None, month=None, page=1, limit=8):
    root = checked(root)
    assets._read(root, '.agent-workflow/WORKFLOW_VERSION')
    rows, warnings = sources.collect(root)
    cases, _ = replay(sources.read(root, LOG))
    project(root, rows, cases)
    if key:
        row = rows.get(sources.canonical(key))
        if not row:
            raise Invalid('未找到该编号，请核对原文及筛选范围')
        return row
    if page < 1 or not 1 <= limit <= 50:
        raise Invalid('页码从 1 开始，每页可选 1 到 50 项')
    if month and not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])', month):
        raise Invalid('月份须为 YYYY-MM')
    # 已关联的反馈在日常清单由实际去向表示，跨月筛选也沿用同一关系。
    if month:
        dated = _month_matches(cases, month)
        # 用缺陷代表认领工作项时，按月查询和分类查询必须保留同一个去向。
        owners = {key for key in dated if key.startswith('W-') and rows.get(key, {}).get('represented')}
        dated.update(row['id'] for row in rows.values() if row.get('owner') in owners
                     and row['stage'] != sources.HISTORY)
    buckets = (sources.HISTORY,) if history else sources.STAGES
    selected = []
    counts = dict.fromkeys(buckets, 0)
    for row in rows.values():
        if row['stage'] not in buckets or (kind and not row['id'].startswith(kind + '-')):
            continue
        if not kind and row.get('represented'):
            continue
        if month and row['id'] not in dated and not row.get('date', '').startswith(month + '-'):
            continue
        counts[row['stage']] += 1
        if not stage or row['stage'] == stage:
            summary = {k: row[k] for k in ('id', 'stage', 'reports', 'target') if k in row}
            summary['title'] = row['title'][:60]
            if row.get('feedback'):
                summary['feedback_count'] = len(row['feedback'])
            if row.get('conflicts'):
                summary['conflicts'] = row['sources']
            selected.append(summary)
    selected.sort(key=lambda row: (buckets.index(row['stage']), row['id']))
    start = (page - 1) * limit
    return dict(counts=counts, total=len(selected), page=page, items=selected[start:start + limit], warnings=warnings)


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = cli.add_subparsers(dest='command', required=True, title='操作')
    for command, help_text in [('list', '按阶段分页浏览'), ('show', '按编号查看依据和去向'),
                               ('record', '从标准输入读取一条脱敏反馈事件')]:
        sub = commands.add_parser(command, help=help_text, description=help_text, allow_abbrev=False)
        sub.add_argument('root', help='工作空间根目录')
        if command == 'list':
            scope = sub.add_mutually_exclusive_group()
            scope.add_argument('--history', action='store_true', help='只看历史')
            scope.add_argument('--stage', choices=sources.STAGES, help='仅看指定阶段')
            sub.add_argument('--kind', choices=('BUG', 'PF', 'IDEA', 'FB', 'W'), help='按原始类别查询，FB 含已关联反馈')
            sub.add_argument('--month', help='仅看指定月份有明确登记或事件的条目，格式 YYYY-MM')
            sub.add_argument('--page', type=int, default=1, help='从第 1 页开始')
            sub.add_argument('--limit', type=int, default=8, help='每页 1 到 50 条，默认 8 条')
        if command == 'show':
            sub.add_argument('key', help='本地编号，例如 BUG-21')
    args = vars(cli.parse_args())
    try:
        if args.pop('command') == 'record':
            raw = sys.stdin.buffer.read(32769)
            if len(raw) > 32768:
                raise Invalid('输入过长，请仅保留必要摘要')
            result = record(args['root'], assets._json(raw.decode('utf-8')))
        else:
            result = query(**args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Invalid as error:
        cli.exit(1, str(error) + '\n')
    except (ValueError, OSError, RecursionError, RuntimeError):
        cli.exit(1, '输入、路径或本地记录无法安全核对，请检查格式、日期和项目状态。\n')


if __name__ == '__main__':
    main()
