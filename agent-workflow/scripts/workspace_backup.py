"""稳定采集和压缩归档。只有日常快照进入按身份隔离的轮换记录。"""
from __future__ import annotations

import os
from pathlib import Path
import re
import tempfile
import time
import uuid

import workspace_coverage as coverage
from workspace_store import (FLOW, MARKER, binding, check_grants, checked, digest,
                             directory_lock, fingerprint, persist, policy, private, read_json,
                             remember, require_idle, settings_path, storage, valid_id)

WEEK = 7 * 86400


class RetentionUnverified(ValueError):
    code = 'retention_unverified'


def require_retention(report):
    # 不因普通可选附件缺口阻止复制。期限无法核实时，仍允许只读预览和差异比较。
    from workspace_assets import RETENTION_UNVERIFIED
    if RETENTION_UNVERIFIED in report['restricted_gaps']:
        raise RetentionUnverified(RETENTION_UNVERIFIED)


def contents(files):
    return fingerprint({name: digest(data) for name, data in files.items()})


def capture(root, config, *, grants=(), items=None, external=(), inventory=False, approvals=None,
            previous=None, bindings=None, file_paths=(), expected_files=None, daily_markdown=None):
    from workspace_assets import collect
    from workspace_inventory import inventory as inventory_root
    check_grants(grants)
    require_idle(root)
    files, report = collect(root, grants=grants, items=items, external=external,
                            approvals=approvals, previous=previous, bindings=bindings, file_paths=file_paths,
                            expected_files=expected_files, daily_markdown=daily_markdown)
    files.pop(MARKER, None)
    if not files.get(FLOW + '/WORKFLOW_VERSION') or any(name not in files for name in external):
        reasons = [reason for reason in report['gaps'] if reason.startswith(('外部成果', '外部选入', '文档含有硬性'))]
        raise ValueError('。'.join(['工作流版本或选定成果不可用，请检查许可与路径', *reasons]))
    # 未获准的原件路径也不能借授权清单带出。
    included = [g for g in grants if not g.startswith('verify-expiring:')
                and (not g.startswith('evidence:') or g[len('evidence:'):] in files)]
    if inventory:
        report['inventory'] = inventory_root(root)
    if config['node']:
        report['registry'] = '仅保留节点身份。旧网络、本机定位和关系需要单独核对。'
    meta = dict(workspace=config['id'], node=config['node'], scope='quick' if items else 'full',
                selected=sorted(items or []), external=sorted(external), grants=sorted(included),
                retention='仅限原授权，不含必须限期销毁的资料，带出与复用另行确认',
                report=report, content=contents(files))
    require_idle(root)
    return files, meta


def _publish(output, files, meta, recheck, prepare=None):
    from workspace_archive import write_archive, read_archive, rename_new
    # 在同一文件系统以私有目录暂存，校验和源复查全部成功才独占发布。
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.aw-pack-') as directory:
        temp = Path(directory) / 'snapshot.awpack'
        write_archive(temp, files, meta)
        if read_archive(temp) != (files, meta):
            raise ValueError('归档回读不一致，已保留原版本')
        result = {'path': str(output), 'size': temp.stat().st_size, 'sha256': digest(temp.read_bytes())}
        recheck()
        if prepare:
            prepare(result)
        checked(output)
        if digest(temp.read_bytes()) != result['sha256']:
            raise ValueError('暂存包在发布前发生变化')
        rename_new(temp, output)
    return result


def _stable(root, config, meta, **options):
    if policy(root) != config or capture(root, config, **options)[1] != meta:
        raise ValueError('工作空间内容、授权或身份已变化，请重新预检')


def export(root, output, *, items=None, grants=(), external=(), inventory=False, apply=None,
           stopped=False, retain=False):
    root, output = checked(root), checked(output)
    if (output == root or root in output.parents or not output.parent.is_dir()
            or os.path.lexists(output) or storage(root) in output.parents):
        raise ValueError('请在来源与自动备份目录外选择未占用的新文件名')
    options = dict(grants=grants, items=items, external=external, inventory=inventory)
    with directory_lock(root / FLOW):
        config = policy(root)
        files, meta = capture(root, config, **options)
        from workspace_archive import archive_header
        # 盘点授权只用于本地决策。独立包不携带未选成果文件名、大小或本机差异清单。
        report = meta['report'].copy()
        if inventory:
            git = report.pop('inventory')['git']
            report['git'] = {key: git[key] for key in ('head', 'remote', 'gaps')}
        archived = dict(meta, kind='manual', report=report)
        archive_header(files, archived)
        plan = dict(meta, destination=str(output), count=len(files), bytes=sum(map(len, files.values())),
                    paths=sorted(files), kind='manual')
        token = fingerprint([plan, config, sorted(grants)])
        if apply is None:
            return dict(plan, plan=token, status='preview', coverage=coverage.describe('preview', meta))
        require_retention(report)
        if apply != token or not stopped or not retain:
            raise ValueError('须核对计划、停写及归档留存授权')
        home = storage(root)
        private(home)
        with directory_lock(home):
            if policy(root) != config:
                raise ValueError('授权或本机绑定已变化，请重新预览')
            remember(root, config)
            result = _publish(output, files, archived,
                              lambda: _stable(root, config, meta, **options))
        return dict(result, status='exported', report=meta['report'], external=meta['external'],
                    coverage=coverage.describe('exported', meta), protection='保留原端与此独立归档作为回退点')


def _catalog(folder, key):
    data = read_json(folder / 'catalog.json', local=True)
    if data is None:
        return []
    rows = data.get('entries')
    if data.get('workspace') != key or not isinstance(rows, list) or data.get('checksum') != fingerprint(rows):
        raise ValueError('备份目录索引损坏，请人工核对，暂停轮换')
    seen = set()
    for row in rows:
        if (not isinstance(row, dict) or not re.fullmatch(r'auto-[0-9a-f]{32}\.awpack', row.get('name', ''))
                or type(row.get('time')) != int or type(row.get('marked')) != bool
                or not all(re.fullmatch(r'[0-9a-f]{64}', row.get(k, '')) for k in ('sha256', 'content'))
                or row['name'] in seen):
            raise ValueError('日常备份索引条目无效')
        seen.add(row['name'])
    # 写前索引只绑定将发布的那一件，不按文件名猜测或收编目录中其他文件。
    if rows and rows[-1].get('pending') and not os.path.lexists(folder / rows[-1]['name']):
        rows.pop()
    # 仅承认上次轮换已核准移除的那一件。其他缺失仍按损坏处理。
    for row in rows[:]:
        if row.pop('retiring', False) and not os.path.lexists(folder / row['name']):
            rows.remove(row)
    return rows


def _valid(folder, row):
    try:
        path = checked(folder / row['name'])
        stat = path.lstat()
        return (path.is_file() and stat.st_nlink == 1 and not stat.st_mode & 0o077
                and stat.st_uid == os.getuid() and stat.st_size == row['size']
                and digest(path.read_bytes()) == row['sha256'])
    except (ValueError, OSError, RuntimeError):
        return False


def history(root):
    root = checked(root)
    if os.path.lexists(root / FLOW):
        key = policy(root)['id']
    else:
        config = read_json(settings_path(root), local=True)
        if not config or config.get('binding', {}).get('root') != str(root):
            raise ValueError('此路径缺少本机备份记录，请指定已知的独立归档')
        key = valid_id(config.get('id'))
    folder = storage(root) / key
    return [dict(row, path=str(folder / row['name']), valid=_valid(folder, row)) for row in _catalog(folder, key)]


def _save_index(folder, key, rows):
    persist(folder / 'catalog.json', dict(workspace=key, entries=rows, checksum=fingerprint(rows)))


def _rotate(folder, key, rows):
    from workspace_archive import read_archive
    # 损坏和未知文件不参与淘汰，只有本索引登记且内容仍一致的本空间自动件可删。
    valid = [row for row in rows if _valid(folder, row)]
    keep = valid[-3:] + [row for row in valid if row['marked']][-2:]
    remove = [row for row in valid if row not in keep]
    for row in remove:
        path = folder / row['name']
        _, meta = read_archive(path)
        if (meta.get('workspace') != key or meta.get('kind') != 'automatic'
                or meta.get('name') != row['name'] or not _valid(folder, row)):
            raise ValueError('历史归档归属不明，已停止轮换')
        row['retiring'] = True
        _save_index(folder, key, rows)
        if not _valid(folder, row):
            raise ValueError('待清理快照已变化，请保留现场并核对')
        path.unlink()
        rows.remove(row)
    return len(remove)


def backup(root, *, after_save=False):
    root = checked(root)
    config = policy(root)
    if not config['enabled'] or not config['authorized']:
        status = 'disabled' if not config['enabled'] else 'unauthorized'
        return dict(status=status, coverage=coverage.skipped(status, len(config.get('file_bindings', {}))))
    folder = Path(config['directory'])
    # 两次收口可能同时落盘。限时等待前一份快照完成，取得锁后重新判断有无变化。
    folder_lock = directory_lock(folder, timeout=6 if after_save else 0)
    flow_lock = directory_lock(root / FLOW, timeout=0.5 if after_save else 0)
    with directory_lock(storage(root), shared=True), folder_lock, flow_lock:
        if policy(root) != config or read_json(folder / 'owner.json', local=True) != binding(root):
            raise ValueError('授权或本机绑定已变化')
        options = dict(grants=config['grants'], approvals=config['approvals'])
        if config.get('file_bindings'):
            from workspace_assets import DailyMarkdownChecks
            options.update(daily_markdown=DailyMarkdownChecks(),
                           external=sorted(config['file_bindings']), bindings=config['file_bindings'],
                           file_paths=config['file_paths'])
        files, meta = capture(root, config, **options)
        require_retention(meta['report'])
        from workspace_restore import _check_source
        _check_source(files, meta)
        rows = _catalog(folder, config['id'])
        if rows and rows[-1].get('pending'):
            if not _valid(folder, rows[-1]):
                raise ValueError('上次备份中断且校验失败，请保留并核对原件')
            if config['retention'] == 'rotate' and all(_valid(folder, row) for row in rows):
                _rotate(folder, config['id'], rows)
            rows[-1].pop('pending')
            _save_index(folder, config['id'], rows)
        valid = [row for row in rows if _valid(folder, row)]
        damaged = len(rows) - len(valid)
        if valid and valid[-1]['content'] == meta['content']:
            # 工作流锁不覆盖外部编辑器。持续保护时再复核一遍目录和内容。
            if config.get('file_bindings'):
                _stable(root, config, meta, previous=files, **options)
            elif policy(root) != config:
                raise ValueError('授权已变化')
            return dict(status='unchanged', damaged=damaged, report=meta['report'],
                        coverage=coverage.describe('unchanged', meta, latest=folder / valid[-1]['name']))
        now = int(time.time())
        previous = next((r['time'] for r in reversed(valid) if r['marked']), None)
        name = 'auto-' + uuid.uuid4().hex + '.awpack'
        row = dict(name=name, time=now, marked=previous is None or now - previous >= WEEK,
                   content=meta['content'])
        def prepare(result):
            row.update(size=result['size'], sha256=result['sha256'])
            _save_index(folder, config['id'], rows + [dict(row, pending=True)])

        result = _publish(folder / name, files, dict(meta, **row, kind='automatic'),
                          lambda: _stable(root, config, meta, previous=files, **options), prepare)
        # 发布与轮换全部完成才清除 pending，中断后按磁盘现状接续。
        rows.append(dict(row, pending=True))
        removed = 0
        if config['retention'] == 'rotate' and not damaged:
            removed = _rotate(folder, config['id'], rows)
        rows[-1].pop('pending')
        _save_index(folder, config['id'], rows)
        return dict(result, status='created', marked=row['marked'], removed=removed, damaged=damaged,
                    report=meta['report'], coverage=coverage.describe('created', meta, latest=result['path']))


def protection(root, config, files, meta, recheck):
    folder = Path(config['directory'])
    if policy(root) != config:
        raise ValueError('授权或本机绑定已变化，请重新预览')
    remember(root, config)
    output = folder / ('protect-' + uuid.uuid4().hex + '.awpack')
    return _publish(output, files, dict(meta, kind='protection'), recheck)
