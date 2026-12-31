"""仅解释现有的清单和校验结果。这里不访问源目录，也不向归档或授权指纹写入展示字段。"""
from __future__ import annotations


_SCOPE = '日常备份仅覆盖获准的工作流资料，未盘点或选入工作流外成果。'


def settings(config):
    switch = '开启' if config['enabled'] else '关闭'
    permission = '已授权' if config['authorized'] else '未授权'
    retention = '保留最近 3 份及最近 2 个历史点' if config['retention'] == 'rotate' else '手工清理'
    if config.get('file_bindings'):
        count = len(config['file_bindings'])
        return dict(summary=f'日常备份{switch}，{permission}。持续保护清单含 {count} 件工作流外成果，'
                            f'清理方式为{retention}。尚未核对实际副本。',
                    external_count=count, inventory='not_requested', verification='none',
                    next='用 backup 检查当前版本，用 history --file 查询指定文件的历史副本。撤权不清理已有副本。')
    return dict(summary=f'日常备份{switch}，{permission}。{_SCOPE}清理方式为{retention}。',
                inventory='not_requested', verification='none',
                next='核对 directory 和 grants。授权后执行 backup，再用 history 查看实际快照。')


def history(entries, found=None):
    latest = next((row['path'] for row in reversed(entries) if row['valid']), None)
    if found is not None:
        versions = found['versions']
        checked = len(entries) - found['unchecked']
        return dict(summary=f"核验 {checked} 份日常包，其中 {len(versions)} 份含指定成果。"
                            f"另有 {found['unchecked']} 份未核验，恢复条件待确认。",
                    latest=latest, latest_file=versions[0]['path'] if versions else None,
                    inventory='unknown', verification='archive' if checked else 'none',
                    next='按文件摘要选择版本，再预览 restore。' if versions else '核对独立归档或保留原件。')
    summary = '已按索引核对文件摘要，尚未检查包内清单或恢复条件。' if latest else '未找到摘要有效的日常快照。'
    return dict(summary=summary, latest=latest, inventory='unknown', verification='index_digest',
                next='用 inspect 核对指定文件，再预览 restore。' if latest else '核对独立归档或保留原件。')


def skipped(status, count=0):
    if status == 'failed':
        return dict(summary='最新变化的备份未确认。', verification='none', inventory='unknown',
                    next='用 history 核对上次快照。排除故障后仅重试 workspace.py backup，勿重记活动。')
    reason = '开关已关闭' if status == 'disabled' else '尚未授权'
    if count:
        return dict(summary=f'{reason}，此次未备份。仍保存 {count} 件成果的持续保护设置。',
                    verification='none', inventory='not_requested',
                    next='用 policy 核对许可，用 history --file 查询历史副本。')
    return dict(summary=f'{reason}，此次未备份。{_SCOPE}', verification='none', inventory='not_requested',
                next='用 policy 核对设置。已有快照可用 history 查询。')


# 各阶段只陈述实际完成的校验。旧包没有原目录的盘点明细。
_STAGES = {
    'created': ('已生成日常快照，副本回读通过。', 'readback'),
    'unchanged': ('仅所选内容未变，已核对已有快照摘要。', 'index_digest'),
    'preview': ('仅预览导出清单，尚未生成副本。', 'none'),
    'exported': ('已生成独立归档，副本回读通过。', 'readback'),
    'inspect': ('已核对包内清单和内容摘要，尚未验证恢复条件。', 'archive'),
    'restore': ('已校验归档，仅预览，尚未恢复。', 'archive'),
    'blocked': ('已校验归档，恢复受阻，尚未写入目标。', 'archive'),
    'restored': ('已恢复清单内资料，暂存字节和接手检查已完成。', 'restored_bytes'),
}


def describe(stage, meta, *, latest=None, local=None):
    message, verification = _STAGES[stage]
    report = meta['report']
    count = len(set(meta['external']))
    result = dict(scope=meta['scope'], verification=verification, external_count=count)
    if latest:
        result['latest'] = str(latest)
    message += ('完整范围仅指工作流，不含整个项目。' if meta['scope'] == 'full'
                else '快速包只含选定范围，不能整体恢复。')
    message += f'选入工作流外成果 {count} 件。'
    if stage in ('inspect', 'restore', 'blocked', 'restored'):
        result['inventory'] = 'unknown'
        message += '原目录盘点情况未知。'
    elif 'inventory' in report:
        result['inventory'] = 'local_only'
        names = {entry['path'] for entry in report['inventory']['files']}
        result['not_selected_count'] = len(names.difference(meta['external']))
        message += f"盘点中有 {result['not_selected_count']} 件未选入。盘点本身不复制文件。"
    else:
        result['inventory'] = 'not_requested'
        message += '未盘点，其他成果覆盖情况未知。'
    if report.get('gaps'):
        message += '存在资料缺口，请核对 report.gaps。'
    if stage == 'restored':
        action = {'ready': '核对接手结果', 'binding_pending': '核对本机绑定',
                  'entry_pending': '先按授权补齐 AGENTS.md'}[local] + '。登记、关系和外部依赖须另行核实。'
    elif stage in ('restore', 'blocked'):
        action = '核对 paths、缺口、目标冲突和外部依赖，确认停写、来源及许可后再恢复。'
    elif stage == 'inspect':
        action = '按 paths 核对文件。快速包仅供查阅或增量比较，完整包可另做恢复预览。'
    elif stage == 'preview':
        action = '核对 paths 和缺口。其他成果获准后逐件用 --external 选入，再预览。'
    elif stage in ('created', 'unchanged') and count:
        action = '用 history --file 核对指定成果的历史版本，恢复前请另行预览。'
    else:
        action = '用 inspect 核对具体文件。额外成果获准后可用 export --external 逐件选入。'
    return dict(result, summary=message, next=action)
