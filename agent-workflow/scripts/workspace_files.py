"""工作空间内指定文件的持续许可。选择规则只存在本机，归档只保存实际入选清单。"""
from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
import re
import shutil
import uuid

import workspace_archive as archive
import workspace_inventory as inventory
import workspace_store as store


def _names(names):
    if (not isinstance(names, (list, tuple)) or len(names) > archive.MAX_FILES
            or not all(isinstance(n, str) for n in names) or len(set(names)) != len(names)):
        raise ValueError('请逐件指定不重复的根相对文件，数量不得超过归档上限')
    for name in names:
        archive.validate_path(name)
        inventory.check_external_name(name)
    return sorted(names)


def decode_policy(saved):
    bindings = saved.get('file_bindings')
    if (saved.get('authorized') is not True or not isinstance(bindings, dict) or not bindings
            or not isinstance(saved.get('consent_id'), str) or not isinstance(saved.get('grants'), list)
            or not re.fullmatch('[0-9a-f]{32}', saved['consent_id'])
            or not all(isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v) for v in bindings.values())
            or not set(_names(saved.get('file_paths'))).issubset(_names(list(bindings)))
            or (saved.get('file_paths') and 'paths' not in saved['grants'])):
        raise ValueError('持续保护配置无效，请核对本机许可')
    saved['mode'] = saved.pop('file_mode', None)
    return saved


def remove_selection(config, names, revoke):
    # 撤权只读本机配置，即使原件已丢失、改名或不可读也能停止后续复制。
    bindings = config.get('file_bindings', {})
    if not revoke:
        names = _names(names)
        if not set(names).issubset(bindings):
            raise ValueError('待移除文件不在持续保护清单中，请核对 policy')
        for name in names:
            del bindings[name]
        config['file_paths'] = sorted(set(config['file_paths']).difference(names))
    if revoke or not bindings:
        config.pop('file_bindings', None)
        config.pop('file_paths', None)


def _binding(root, name):
    try:
        with inventory.external_parent(root, name) as (_, key):
            return key
    except (OSError, ValueError):
        raise ValueError('指定文件的上级目录不安全或无法访问') from None


def _listing(root, current, directory, types, selection=None):
    archive.validate_path(directory)
    if (not types or len(set(types)) != len(types) or not set(types) <= {'md', 'xlsx'}):
        raise ValueError('请明确列出本次获准的类型 md 或 xlsx，不要重复')
    with inventory.candidate_directory(root, directory) as (folder, key):
        prefix = store.fingerprint([current, directory, sorted(types), key]) + '.'
        if selection is not None and not selection.startswith(prefix):
            raise ValueError('目录、类型或策略已变化，请重新列出候选')
        rows, excluded = inventory.direct_candidates(folder, directory, types)
    token = prefix + store.fingerprint(rows)
    if selection is not None and selection != token:
        raise ValueError('候选文件已变化，请重新列出候选')
    return rows, excluded, token, key


def candidates(root, directory, types):
    """只展示获准的文件名与大小。清单指纹不授予正文读取或复制权限。"""
    root = store.checked(root)
    rows, excluded, token, _ = _listing(root, store.policy(root), directory, types)
    files = [dict(index=i, path=path, bytes=stamp[0]) for i, (path, stamp) in enumerate(rows, 1)]
    return dict(status='candidates', directory=directory, types=sorted(types), files=files,
                excluded=excluded, bytes=sum(row['bytes'] for row in files), selection=token if rows else None,
                notice='仅列当前目录直接成员，未读成果正文。获准后按序号选择并预检，不会自动纳入未来新增文件。')


def _picked(root, current, directory, types, selection, picks):
    if not directory or not types or not selection or not picks:
        raise ValueError('批量选择需同时提供 --directory、--type、--selection 和 --pick')
    rows, _, _, key = _listing(root, current, directory, types, selection)
    if picks != ['all']:
        index = {str(i): row for i, row in enumerate(rows, 1)}
        if len(set(picks)) != len(picks) or not set(picks).issubset(index):
            raise ValueError('请使用清单中不重复的序号，或单独使用 --pick all')
        rows = [index[i] for i in picks]
    if not rows:
        raise ValueError('目录内没有可选文件')
    # 沿用列举时的目录身份。即使之后同名目录被替换，采集也不能重新绑定。
    return dict(rows), key


def select_files(root, files, file_paths, mode, retention, grants, authorize, apply, batch=None):
    from workspace_assets import approval_rows
    from workspace_backup import capture, _stable
    from workspace_restore import _check_source
    names, allowed_paths = _names(files), _names(file_paths)
    if (not names and batch is None) or not retention or authorize != (apply is not None):
        raise ValueError('须列全文件和 --retention，先预览，再同时提供 --authorize 和 --apply')
    store.check_grants(grants)
    home = store.storage(root)
    if authorize:
        store.private(home)
    # 与日常快照保持相同锁顺序。未配置时预览不创建本机目录。
    lock = store.directory_lock(home, shared=not authorize) if home.exists() else nullcontext()
    with lock, store.directory_lock(root / store.FLOW):
        current = store.policy(root)
        picked, directory_key = {}, None
        if batch is not None:
            picked, directory_key = _picked(root, current, **batch)
            names = _names(names + list(picked))
        if not set(allowed_paths).issubset(names) or (allowed_paths and 'paths' not in grants):
            raise ValueError('--file-paths 必须逐件来自已选文件，且已明确授权 --grant paths')
        mode = mode or current['mode']
        grants = sorted(set(grants))
        scope = [current, mode, retention, grants, names, allowed_paths]
        if picked:
            scope.append(batch['selection'])
        prefix = store.fingerprint(scope)
        if authorize and (not isinstance(apply, str) or not apply.startswith(prefix + '.')):
            raise ValueError('选择、许可或工作空间已变化，请重新预览')
        bindings = {name: directory_key if name in picked else _binding(root, name) for name in names}
        prefix += '.' + store.fingerprint(bindings)
        if authorize and not apply.startswith(prefix + '.'):
            raise ValueError('指定文件的上级目录已变化，请重新预览')
        approvals = approval_rows(root, grants)
        options = dict(grants=grants, approvals=approvals, external=names,
                       bindings=bindings, file_paths=allowed_paths, expected_files=picked)
        selected, meta = capture(root, current, **options)
        _check_source(selected, meta)
        header = archive.archive_header(selected, dict(meta, kind='automatic', name='auto-' + '0'*32 + '.awpack',
                                                       time=9999999999, marked=False))
        size = sum(map(len, selected.values()))
        parent = home
        while not parent.exists():
            parent = parent.parent
        free = shutil.disk_usage(parent).free
        estimate = size + len(header) + 64 * len(selected) + 4096
        token = prefix + '.' + store.fingerprint([approvals, meta])
        if not authorize:
            return dict(status='preview', plan=token, files=names, file_paths=allowed_paths, grants=grants,
                        removed_grants=sorted(set(current['grants']).difference(grants)),
                        removed=sorted(set(current.get('file_bindings', {})).difference(names)),
                        mode=mode, retention=retention, directory=current['directory'], bytes=size,
                        estimated_bytes=estimate, free_bytes=free, report=meta['report'],
                        notice='仅预览。确认后按所列路径持续复制后续版本到本机，未加密。请核对范围、容量和保留方式。')
        if apply != token:
            raise ValueError('文件、目录或授权清单已变化，请重新预览')
        if estimate > free:
            raise ValueError('预计新副本空间不足，请核对存储或缩小范围')
        _stable(root, current, meta, previous=selected, **options)
        config = dict(current, authorized=True, mode=mode, retention=retention, grants=grants,
                      approvals=approvals, file_bindings=bindings, file_paths=allowed_paths,
                      consent_id=uuid.uuid4().hex)
        store.remember(root, config)
        return store.policy(root)


def versions(entries, name):
    """只查指定路径在日常包里的实际版本，不需要原目录存在。"""
    from workspace_backup import _valid
    from workspace_restore import _load
    _names([name])
    result, skipped = [], 0
    for row in reversed(entries):
        path = Path(row['path'])
        if not row['valid']:
            skipped += 1
            continue
        try:
            files, meta = _load(path)
            if (meta.get('workspace') != path.parent.name or meta.get('kind') != 'automatic'
                    or meta.get('name') != row['name'] or meta['content'] != row['content']
                    or not _valid(path.parent, row)):
                raise ValueError('快照与索引不一致')
        except (ValueError, OSError, TypeError, KeyError):
            skipped += 1
            continue
        if name in meta['external']:
            result.append(dict(path=str(path), time=row['time'], bytes=len(files[name]),
                               sha256=store.digest(files[name])))
    return dict(versions=result, unchecked=skipped,
                notice='按新到旧列出已核验的日常包内版本，未核实原件最新状态和恢复条件。')
