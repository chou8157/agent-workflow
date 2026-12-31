"""按原位置读取项目跟进资料。只识别明确的编号、标题和状态，不执行文档中的指令。"""
from hashlib import sha256
import re

import markdown_boundaries as markdown
import task_context
import workspace_assets as assets
import workspace_inventory as inventory

BOARD = 'fix-backlog/README.md'
IDEAS = 'capability-ideas.md'
FIXES = 'pending-fixes.md'
STAGES = ('待核实', '待处理', '待验证', '待发布', '待回访')
HISTORY = '历史'
CLOSED = ('已随版本发布', '已发布', '关闭', '已关闭', '已完成', '已结束', '已处理', '已合并',
          '已替代', '已被替代', '已放弃', '明确放弃', 'done')
BUG = re.compile(r'(?:#|BUG-)([0-9]{1,6})([a-z]?)')


def canonical(key):
    match = BUG.fullmatch(key)
    return 'BUG-{:02d}{}'.format(int(match[1]), match[2]) if match else key


def read(root, name):
    try:
        return assets._read(root, assets.RECORDS + '/' + name).decode('utf-8')
    except FileNotFoundError:
        return None


def lines(root, name):
    text = read(root, name)
    if text is not None:
        for index, line in markdown.visible_lines(markdown.source_lines(text)):
            yield f'{name}:{index + 1}', line.strip()


def stage(status):
    if status in STAGES:
        return status
    if status in CLOSED:
        return HISTORY
    if status in ('待认领', '已认领', '搁置', '暂缓', '候选，未排期', '待修复'):
        return '待处理'
    return {'已验证': '待发布', '修复完成待验证': '待验证'}.get(status, '待核实')


def entry(key, title, status, source, **info):
    return dict(id=key, title=title, stage=stage(status), status=status, sources=[source], **info)


def conflict(row, reason):
    row['stage'] = '待核实'
    row.setdefault('conflicts', []).append(reason)


def cells(line):
    return [cell.strip() for cell in re.split(r'(?<!\\)\|', line.strip('|'))]


def check_detail(root, row, link):
    # 仅检查同编号、本目录的详情元数据。正文、验证链接和工作项引用均不作为文件名。
    match = re.fullmatch(r'\[(BUG-[0-9]+[a-z]?)\]\((BUG-[0-9]+[a-z]?[-\w]*\.md)(?:#[^)]*)?\)', link)
    if not match or canonical(match[1]) != row['id'] or not match[2].startswith(match[1] + '-'):
        conflict(row, '详情链接或编号需复核')
        return
    name = 'fix-backlog/' + match[2]
    # 只核对已经获准读取的同一详情页，不跟随其他文档或外部链接。
    anchors = set(re.findall(r'\]\((?:\./)*' + re.escape(match[2]) + r'#([^)]+)\)', row['evidence']))
    found = False
    body = False
    table = []
    fields = {'状态': 'status', '修复版本': 'fix', '认领工作项': 'owner', '发现版本': 'version', '发现及复现版本': 'version'}
    for source, line in lines(root, name):
        heading = re.fullmatch(r'#{2,6}\s+(.+)', line)
        if heading:
            body = True
        if body:
            if not anchors:
                break
            if heading:
                anchors.discard(re.sub(r'[^\w -]', '', heading[1].lower()).replace(' ', '-'))
            continue
        if line.startswith('- ') and '：' in line:
            values = [line[2:].split('：', 1)]
        elif line.startswith('|'):
            parts = cells(line)
            if parts[:2] == ['定级', '状态']:
                table = parts
                continue
            if not table or parts[0].startswith('-'):
                continue
            values = zip(table, parts)
        else:
            continue
        for label, raw in values:
            field = fields.get(label)
            if not field:
                continue
            value = raw.strip().strip('`')
            if field == 'status':
                found = True
                row['sources'].append(source)
            elif field == 'owner':
                owner = re.search(r'/work-items/(W-[\w-]+)/', value)
                if owner:
                    value = owner[1]
            elif field == 'version':
                value = value.split('，实验分支 ')[0]
            if value != row[field]:
                if source not in row['sources']:
                    row['sources'].append(source)
                conflict(row, f"{source} {label}为 {value}，总表为 {row[field]}")
    if not found:
        conflict(row, name + ' 缺少可核对的状态')
    if anchors:
        conflict(row, name + ' 未找到所引用的验证章节')


def board(root, warnings):
    active = False
    for source, line in lines(root, BOARD):
        if line.startswith('## '):
            active = line == '## 看板总表'
        if not active or not line.startswith('|'):
            continue
        parts = cells(line)
        if parts[0] == '编号' or parts[0].startswith('-'):
            continue
        if len(parts) != 10 or not BUG.fullmatch(parts[0]):
            warnings.append(source + ' 看板行格式不明，请核对原文')
            continue
        number, title, priority, status, version, fix, detail, owner, evidence, note = parts
        row = entry(canonical(number), title, status, source, number=number, priority=priority,
                    version=version, fix=fix, detail=detail, owner=owner.strip('`'), evidence=evidence, note=note)
        check_detail(root, row, detail)
        if status in ('已验证', '已随版本发布', '已发布') and evidence in ('', '—', '-'):
            conflict(row, '缺少验证证据')
        if status in ('已随版本发布', '已发布') and fix in ('', '—', '-'):
            conflict(row, '缺少修复版本')
        yield row


def sections(root, name, warnings):
    # 旧讨论不凭关键词推断生命周期。保留可查的章节入口，不复制正文。
    group = None
    row = None
    skipped = []
    for source, line in lines(root, name):
        heading = line.startswith('## ' if name == IDEAS else ('## ', '### '))
        if heading:
            if row:
                yield row
            row = None
            status_field = None
            if name == FIXES:
                if line.startswith('## '):
                    group = {'待修复项': '待修复', '已处理': '已处理'}.get(line[3:])
                    continue
                match = re.fullmatch(r'### (PF-[0-9]+)\s*[-·：]\s*(.+)', line)
                if match and group:
                    row = entry(match[1], match[2], group, source)
                else:
                    skipped.append(source)
            else:
                match = re.fullmatch(r'## (\d{4}-\d\d-\d\d) · (.+)（([^（）]+)）', line)
                if not match or (match[3] not in (*STAGES, *CLOSED, '候选，未排期', '搁置')
                                 and not match[3].endswith('正式发布前解决')):
                    skipped.append(source)
                    continue
                day, title, status = match.groups()
                key = 'IDEA-' + sha256((day + title).encode()).hexdigest()[:12]
                row = entry(key, title, status, source, date=day)
                if status in STAGES or status in CLOSED or status == '搁置':
                    status_field = (source, status)
                if status.endswith('正式发布前解决'):
                    row['stage'] = '待处理'
        elif row:
            match = re.fullmatch(r'- (跟进编号|跟进去向|跟进状态|状态|原因|处理|复查条件|证据|登记日期)：\s*(.+)', line)
            if not match:
                continue
            label, value = match.groups()
            if label in ('状态', '跟进状态'):
                # 两个标签描述同一状态，不能让较晚的行把待办移入历史。
                if status_field is None:
                    status_field = (source, value)
                elif value != status_field[1]:
                    if status_field[0] not in row['sources']:
                        row['sources'].append(status_field[0])
                    row['sources'].append(source)
                    conflict(row, source + ' 同一段落含不同的状态')
                    continue
            if label in row.get('fields', {}) and row['fields'][label] != value:
                row['sources'].append(source)
                conflict(row, source + ' 同一段落含不同的' + label)
                continue
            if label == '跟进编号' and name == IDEAS and re.fullmatch(r'IDEA-[\w-]+', value):
                row['id'] = value
            elif label == '跟进去向':
                row['target'] = canonical(value)
            elif label in ('状态', '跟进状态'):
                # 已处理区常见长篇发行说明，仅显式的现行开放状态构成冲突。
                if name == FIXES and group == '已处理' and value not in CLOSED:
                    if value in STAGES or stage(value) in ('待处理', '待验证', '待发布'):
                        row['sources'].append(source)
                        conflict(row, source + ' 与已处理分区冲突')
                elif not row.get('conflicts'):
                    row.update(status=value, stage=stage(value))
            elif label == '登记日期':
                row['date'] = value
            row.setdefault('fields', {})[label] = value
    if row:
        yield row
    if skipped:
        warnings.append(f'{skipped[0]} 起有 {len(skipped)} 个未分类章节，请按需核对原文')


def _closeout_issue(root, key):
    # 只查目录项，不打开回执。损坏的链接、特殊文件等同样表示收口尚未核实。
    try:
        with assets._directory(root, assets.ITEMS + '/' + key) as folder:
            inventory._stat(folder, task_context.PENDING)
    except FileNotFoundError:
        return None
    except OSError:
        reason = '无法检查收口回执，请核实工作项'
    else:
        reason = '收口未完成，请核对原操作并恢复'
    row = entry(key, '工作项收口待核实', '未知', f'work-items/{key}/{task_context.PENDING}')
    conflict(row, reason)
    return row


def work(root, key):
    task_context.validate_work_item_id(key)
    issue = _closeout_issue(root, key)
    if issue:
        return issue
    path = 'work-items/' + key + '/.state.json'
    text = read(root, path)
    # 查询不加写锁，读取状态期间也可能开始收口。
    issue = _closeout_issue(root, key)
    if issue or text is None:
        return issue
    state = assets._json(text)
    if not isinstance(state, dict):
        raise ValueError('工作项状态格式无效')
    task_context.validate_state(state, key)
    row = entry(key, state['title'], state['status'], path)
    row['stage'] = HISTORY if state['status'] in ('completed', 'archived') else '待处理'
    return row


def collect(root):
    rows, warnings = {}, []
    for group in (board(root, warnings), sections(root, FIXES, warnings), sections(root, IDEAS, warnings)):
        for row in group:
            key = row['id']
            if key in rows:
                rows[key]['sources'].extend(row['sources'])
                conflict(rows[key], '同一编号有多处登记，请核对原文')
            else:
                rows[key] = row
    for row in list(rows.values()):
        target = row.get('target')
        if not target or row.get('conflicts'):
            continue
        if target not in rows and task_context.WORK_ITEM_ID_RE.fullmatch(target):
            linked = work(root, target)
            if linked:
                rows[target] = linked
        if target not in rows or target == row['id'] or rows[target].get('target'):
            conflict(row, '请核对去向并直接引用最终编号')
        else:
            row['stage'] = HISTORY
            rows[target].setdefault('origins', []).append(row['id'])
    return rows, warnings
