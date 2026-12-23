"""显式授权的独立 SQLite 工作集迁移。"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import sqlite3
import stat
import sys
import tempfile
from pathlib import Path

if __package__:
    from . import global_registry as central
    from .sqlite_store import SQLiteRegistry, check_maintenance, is_central
    from .storage_common import validate
else:
    import global_registry as central
    from sqlite_store import SQLiteRegistry, check_maintenance, is_central
    from storage_common import validate


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else central._json_bytes(value)).hexdigest()


def _file_id(path):
    info = path.stat()
    return [info.st_dev, info.st_ino]


def _database_hash(connection):
    tables = ['meta', 'nodes', 'edges', 'path_history', 'lifecycle_events', 'migration_receipts',
              'backup_change_months', 'backup_generation']
    schema = connection.execute("SELECT type,name,sql FROM sqlite_master ORDER BY type,name").fetchall()
    names = {name for kind, name, sql in schema if kind == 'table'}
    if names - set(tables):
        raise ValueError('存在未知数据表，禁止迁移')
    return digest([schema] + [sorted(connection.execute('SELECT * FROM ' + table).fetchall(), key=repr)
                              for table in tables if table in names])


def _source(connection):
    if is_central(connection) or connection.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or connection.execute('PRAGMA foreign_key_check').fetchall():
        raise ValueError('来源必须是完整的独立 SQLite 关系库')
    expected = {'meta': ['singleton', 'revision', 'schema_version'], 'nodes': ['id', 'locator'], 'edges': ['source', 'target', 'kind']}
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    constraints = {(row[3], row[2], row[4]) for row in connection.execute('PRAGMA foreign_key_list(edges)')}
    if (tables != set(expected) or constraints != {('source', 'nodes', 'id'), ('target', 'nodes', 'id')} or
            connection.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger','view')").fetchone() or
            any([row[1] for row in connection.execute('PRAGMA table_info(' + name + ')')] != columns
                for name, columns in expected.items())):
        raise ValueError('独立库结构不受支持')
    return SQLiteRegistry._read_snapshot(connection)


def _upgrade():
    scripts = Path(__file__).resolve().parents[1]
    if not (scripts / 'unified_upgrade.py').is_file():
        scripts = scripts.parent / 'agent-workflow/scripts'
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import unified_upgrade
    return unified_upgrade


def _edge(source, target, kind):
    if kind == 'related':
        source, target = sorted((source, target))
    return source, target, kind


def _input_digest(snapshot):
    if not snapshot:
        raise ValueError('项目升级输入不可用')
    return digest({key: value for key, value in snapshot.items() if key != central.IDENTITY})


def _project_inputs(project):
    # beta.3 已准入的计划没有待迁移状态。沿用原快照算法，锚点另验。
    scripts = _upgrade()
    plan = dict(review_actions=scripts.upgrade_workflow.review_targets(project), migration_actions=[])
    return _input_digest(scripts.project_upgrade_transaction.scope_snapshot(project, plan))


def _retention_warnings(items):
    """只读清单提示到期，资料治理不参与已进入维护的事务判定。"""
    warnings = []
    for item in items:
        try:
            result = _upgrade().evidence_plan([item['path']])
            warnings.extend(dict(gap, workflow_id=item['workflow_id']) for gap in result['gaps'])
        except (OSError, ValueError):
            warnings.append(dict(code='evidence_unchecked', workflow_id=item['workflow_id'],
                                 message='历史资料清单不可核对，请另行检查'))
    return warnings


def _split_aliases(value):
    if not isinstance(value, str):
        return []
    parts = []
    for item in value.replace('／', '/').replace('；', ';').replace('，', ',').split('/'):
        for alias in item.split(';'):
            for token in alias.split(','):
                token = token.strip().strip('`').strip()
                if token and token not in parts:
                    parts.append(token)
    return parts


def _legacy_name_map(path, identifiers):
    """只解释明确的名称列或 ID 赋值，不把路径、备注或身份当成名称。"""
    with Path(path).open('rb') as stream:
        return _parse_names(stream.read(NAME_LIMIT + 1), identifiers)


NAME_LIMIT = 1024 * 1024


def _parse_names(raw, identifiers):
    if len(raw) > NAME_LIMIT:
        raise ValueError('旧名称清单超过 1 MiB，请先核对')
    names, columns = {}, None
    for line in raw.decode('utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith(('<!--', '#')):
            columns = None
            continue
        if '|' in line:
            cells = [cell.strip().strip('`').strip() for cell in line.strip('|').split('|')]
            headers = [cell.lower().replace(' ', '') for cell in cells]
            ids = [i for i, key in enumerate(headers) if key in ('id', '节点id', '节点', 'node_id', 'workflow_id')]
            if ids and not any(cell in identifiers for cell in cells):
                labels = [i for i, key in enumerate(headers) if key in (
                    '名称', '中文名称', '中文名', '展示名', '显示名', '项目名称', '中文名称／别名', '中文名称/别名', 'display_name')]
                aliases = [i for i, key in enumerate(headers) if key in ('别名', 'aliases', 'alias')]
                columns = (ids[0], labels[0], aliases) if labels else ()
                continue
            if columns == ():
                continue
            key, label, extra = columns or (0, 1, [2])
            if max(key, label) >= len(cells):
                continue
            identifier, value = cells[key], cells[label]
            rest = [cells[i] for i in extra if i < len(cells)]
        else:
            columns = None
            match = re.fullmatch(r'(?:-\s+)?`?([^`\s=:：]+)`?\s*(?:[=:：]|\s-\s)\s*(.+)', line)
            if not match:
                continue
            identifier, value = match.groups()
            rest = []
        if identifier not in identifiers or value.startswith(('/', './', '../', '~/', 'http:', 'https:')):
            continue
        parts = _split_aliases(value)
        if not parts or parts[0] in identifiers or parts[0] in ('-', '.', '..'):
            continue
        aliases = parts[1:] + [alias for cell in rest for alias in _split_aliases(cell)]
        entry = dict(display_name=parts[0], aliases=list(dict.fromkeys(
            alias for alias in aliases if alias not in (identifier, parts[0]) and alias != '-')))
        if identifier in names and names[identifier] != entry:
            raise ValueError('旧名称清单存在冲突：' + identifier)
        names[identifier] = entry
    return names


def workset_names(project, identifiers):
    """仅从已核对的工作集根读取一次可选名称表，逐级拒绝链接和特殊文件。"""
    folder = Path(project)
    try:
        for part in ('.agent-workflow', 'frontier'):
            folder = folder / part
            if not stat.S_ISDIR(folder.lstat().st_mode):
                raise ValueError('旧名称清单目录不是本地普通目录')
        path = folder / 'nodes.md'
        original = path.lstat()
    except FileNotFoundError:
        return {}, None
    if not stat.S_ISREG(original.st_mode) or path.resolve(strict=True) != path:
        raise ValueError('旧名称清单必须为本地普通文件')
    # macOS 的部分 Python 3.8 构建不提供 dir_fd。核对打开的对象后再读内容。
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        if not os.path.samestat(original, os.fstat(stream.fileno())) or path.resolve(strict=True) != path:
            raise ValueError('旧名称清单位置发生变化')
        raw = stream.read(NAME_LIMIT + 1)
    return _parse_names(raw, identifiers), digest(raw)


def _portable(raw, display_name=None, aliases=None):
    config = json.loads(raw)
    for key in ('registry', 'backend', 'network_enabled'):
        config.pop(key, None)
    if display_name:
        config['display_name'] = display_name
    if aliases:
        config['aliases'] = list(dict.fromkeys(alias for alias in aliases if isinstance(alias, str) and alias.strip()))
    return central._json_bytes(config)


def _inspect(registry, source, old, target, projects):
    snapshot = _source(old)
    allowed = {str(central._path(path)) for path in projects}
    active = {row[0]: row[1:] for row in target.execute('SELECT id,locator,lifecycle FROM nodes')}
    locations = {path: key for key, (path, state) in active.items() if state == 'active'}
    edges = {_edge(*row) for row in target.execute('SELECT source,target,kind FROM edges')}
    imported = {_edge(edge['source'], edge['target'], edge['kind']) for edge in snapshot['edges']}
    gaps, items = [], []
    configs = {}
    children = {target for _, target, kind in imported if kind == 'contains'}
    if not snapshot['nodes']:
        gaps.append(dict(code='empty_source', message='旧库没有项目'))
    for node in snapshot['nodes']:
        identifier, locator = node['id'], node['locator']
        item = dict(workflow_id=identifier, path=locator, status='blocked', minimum=central.MINIMUM_VERSION['migration'])
        items.append(item)
        try:
            if locator not in allowed:
                raise ValueError('尚未授权核对该项目')
            project = central._path(locator)
            if str(project) != locator or not project.is_dir() or (project / '.frontier-backup.json').exists():
                raise ValueError('项目位置不可用或为备份')
            if identifier in active and active[identifier] != (locator, 'active'):
                raise ValueError('中央存在同身份异址或墓碑')
            if locations.get(locator, identifier) != identifier:
                raise ValueError('同路径存在其他身份')
            locations[locator] = identifier
            anchor = project / central.IDENTITY
            config = registry._read_identity(project)
            if config['node_id'] != identifier or config.get('network_enabled') is not True or config.get('backend') != 'sqlite' or config.get('registry') != str(source):
                raise ValueError('来源绑定、网络状态或身份不一致')
            configs[identifier] = config
            item.update(anchor=digest(anchor.read_bytes()), mode=stat.S_IMODE(anchor.stat().st_mode),
                        directory=_file_id(project), files=[central.IDENTITY])
            upgrade = _upgrade().batch_plan([project], include_inputs=True)['items'][0]
            gaps.extend(dict(issue, workflow_id=identifier) for issue in upgrade.get('gaps', []))
            item.update(workflow_version=upgrade.get('current'), readiness=upgrade.get('fingerprint'),
                        review=upgrade.get('review'), pending=upgrade.get('pending', []))
            if upgrade.get('recovery'):
                item['recovery'] = upgrade['recovery']
            if 'scope_snapshot' not in upgrade:
                raise ValueError(upgrade.get('reason', '项目升级输入不可用'))
            item['inputs'] = _input_digest(upgrade['scope_snapshot'])
            central.require_version(project, 'migration')
            if not upgrade['ready']:
                raise ValueError(upgrade.get('reason', '项目尚未就绪，请先升级'))
            item['status'] = 'reuse' if identifier in active else 'add'
        except (OSError, ValueError, RuntimeError) as error:
            gaps.append(dict(code='project_blocked', workflow_id=identifier, message=str(error)))
    # 只有已授权且身份、旧库绑定都有效的根能够给其子树提供名称。
    descendants = {}
    for parent, child, kind in imported:
        if kind == 'contains':
            descendants.setdefault(parent, []).append(child)
    legacy_names = {}
    for item in items:
        key = item['workflow_id']
        if key in children or item['status'] == 'blocked':
            continue
        scope, pending = set(), [key]
        while pending:
            member = pending.pop()
            if member not in scope:
                scope.add(member)
                pending.extend(descendants.get(member, ()))
        try:
            names, checksum = workset_names(item['path'], scope.intersection(configs))
            if checksum:
                item['names_sha256'] = checksum
            legacy_names.update(names)
        except (OSError, ValueError) as error:
            gaps.append(dict(code='legacy_names_invalid', workflow_id=key, message=str(error)))
    for item in items:
        key = item['workflow_id']
        if item['status'] == 'blocked':
            continue
        config = configs[key]
        legacy = legacy_names.get(key, {})
        label = config.get('display_name')
        if not isinstance(label, str) or not label.strip():
            label = legacy.get('display_name') or Path(item['path']).name
        original = config.get('aliases', [])
        aliases = (original if isinstance(original, list) else []) + legacy.get('aliases', [])
        item.update(display_name=label, aliases=list(dict.fromkeys(
            a.strip() for a in aliases if isinstance(a, str) and a.strip() and a.strip() != label)))
    combined = sorted(edges | imported)
    try:
        seen = set()
        for parent, child, kind in combined:
            if parent == child or (kind == 'contains' and child in seen):
                raise ValueError('合并图包含自环或多个父节点')
            if kind == 'contains':
                seen.add(child)
        graph = {identifier: row[0] for identifier, row in active.items()}
        graph.update({node['id']: node['locator'] for node in snapshot['nodes']})
        validate(dict(revision=1, nodes=[dict(id=key, locator=value) for key, value in graph.items()],
                      edges=[dict(source=parent, target=child, kind=kind) for parent, child, kind in combined]))
    except ValueError as error:
        gaps.append(dict(code='graph_conflict', message=str(error)))
    result = dict(registry._meta(target), source=str(source), source_id=_file_id(source), source_revision=snapshot['revision'],
                  source_schema=1, source_hash=_database_hash(old), target_hash=_database_hash(target),
                  target_id=_file_id(registry.database_path), config_hash=digest(registry.config_path.read_bytes()),
                  authorized=sorted(allowed), items=items, gaps=gaps, can_apply=not gaps, report_integrity='not_checked',
                  projected_projects=len({key for key, (_, state) in active.items() if state == 'active'} |
                                         {node['id'] for node in snapshot['nodes']}),
                  projected_edges=len(combined),
                  edges=[dict(source=parent, target=child, kind=kind, status='reuse' if (parent, child, kind) in edges else 'add')
                         for parent, child, kind in sorted(imported)])
    result['plan_fingerprint'] = digest(result)
    return result


def plan(registry, source, projects):
    source = central._path(source)
    check_maintenance(source)
    with contextlib.closing(SQLiteRegistry(source)._connect(readonly=True)) as old, registry._transaction(readonly=True) as target:
        old.execute('BEGIN')
        registry._checked_generation(target)
        return _inspect(registry, source, old, target, projects)


def _backup(database, destination, expected):
    descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as reader, contextlib.closing(sqlite3.connect(str(destination))) as backup:
        reader.backup(backup)
        backup.execute('PRAGMA journal_mode=DELETE')
        if _database_hash(backup) != expected or backup.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or backup.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('迁移备份核验失败')
    with destination.open('rb') as stream:
        os.fsync(stream.fileno())
    central._sync_directory(destination.parent)


def _import(registry, target, journal):
    preview = journal['plan']
    now = central._now()
    revision = registry._bump(target)
    target.execute('CREATE TABLE IF NOT EXISTS migration_receipts (id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, revision INTEGER NOT NULL)')
    target.execute('INSERT INTO migration_receipts VALUES (?,?,?)', (journal['id'], preview['plan_fingerprint'], revision))
    for item in preview['items']:
        if item['status'] == 'reuse':
            continue
        identifier, location = item['workflow_id'], item['path']
        original = json.loads(bytes.fromhex(journal['anchors'][location]['before']))
        name = item.get('display_name') or original.get('display_name') or Path(location).name
        target.execute("INSERT INTO nodes VALUES (?,?,?,?,'active',1,?,?,?,NULL,NULL)",
                       (identifier, location, name, str(item['workflow_version']), now, now, revision))
        target.execute('INSERT INTO path_history VALUES (?,?,?,?)', (identifier, location, now, now))
        target.execute("INSERT INTO lifecycle_events(workflow_id,event,observed_at,path) VALUES (?,'migrated',?,?)", (identifier, now, location))
    for edge in preview['edges']:
        if edge['status'] == 'add':
            target.execute('INSERT INTO edges VALUES (?,?,?)', (edge['source'], edge['target'], edge['kind']))
    registry._validate_database(target, preview['registry_id'])


def _write_anchor(path, saved, rollback):
    expected, desired = (bytes.fromhex(saved[key]) for key in (('after', 'before') if rollback else ('before', 'after')))
    if path.is_symlink() or stat.S_IMODE(path.stat().st_mode) != saved['mode']:
        raise ValueError('锚点权限或路径变化，保留现场')
    if path.read_bytes() == desired:
        return
    descriptor, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            os.fchmod(stream.fileno(), saved['mode'])
            stream.write(desired)
            stream.flush()
            os.fsync(stream.fileno())
        if path.is_symlink() or path.read_bytes() != expected:
            raise ValueError('锚点已被修改，保留现场')
        os.replace(temporary, path)
        central._sync_directory(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _prepare(registry, folder, preview):
    central._private_directory(folder)
    _backup(Path(preview['source']), folder / 'source.sqlite3', preview['source_hash'])
    _backup(registry.database_path, folder / 'central.sqlite3', preview['target_hash'])
    anchors = {}
    for item in preview['items']:
        path = Path(item['path']) / central.IDENTITY
        raw = path.read_bytes()
        if digest(raw) != item['anchor'] or path.is_symlink():
            raise ValueError('锚点已变化，请重新预览')
        anchors[item['path']] = dict(before=raw.hex(), after=_portable(
            raw, item.get('display_name'), item.get('aliases')).hex(), mode=item['mode'])
    journal = dict(id=folder.name, plan=preview, anchors=anchors, state='prepared', progress_schema=1,
                   config=registry.config_path.read_bytes().hex(), done=[])
    central._atomic_json(folder / 'journal.json', journal, overwrite=False)
    central._atomic_json(registry.home / '.migration-pending.json', {'id': folder.name}, overwrite=False)
    return journal


def _verify(registry, journal, old, target):
    preview = journal['plan']
    if (digest({key: value for key, value in preview.items() if key != 'plan_fingerprint'}) != preview['plan_fingerprint'] or
            set(journal['anchors']) != {item['path'] for item in preview['items']} or
            digest(bytes.fromhex(journal['config'])) != preview['config_hash'] or
            digest(registry.config_path.read_bytes()) != preview['config_hash'] or
            _file_id(registry.database_path) != preview['target_id'] or _file_id(Path(preview['source'])) != preview['source_id'] or
            _database_hash(old) != preview['source_hash']):
        raise ValueError('来源库、目标位置或配置已漂移，请保留现场')
    for item in preview['items']:
        project = Path(item['path'])
        saved = journal['anchors'][str(project)]
        path = project / central.IDENTITY
        if (central._path(project) != project or _file_id(project) != item['directory'] or path.is_symlink() or
                saved['mode'] != item['mode'] or _portable(
                    bytes.fromhex(saved['before']), item.get('display_name'), item.get('aliases')).hex() != saved['after'] or
                stat.S_IMODE(path.stat().st_mode) != saved['mode'] or digest(bytes.fromhex(saved['before'])) != item['anchor'] or
                path.read_bytes().hex() not in (saved['before'], saved['after'])):
            raise ValueError('项目位置、身份或权限变化，拒绝覆盖')
        central.require_version(project, 'migration')
        if (project / '.frontier-backup.json').exists() or _project_inputs(project) != item['inputs']:
            raise ValueError('项目配置或就绪状态变化，保留现场')
    observed = _database_hash(target)
    if observed == journal.get('rolled_back_hash'):
        if journal['state'] not in ('rolling_back', 'rolled_back'):
            raise ValueError('回退状态与迁移日志不一致')
        return 'rolled_back_hash'
    if observed == journal.get('committed_hash'):
        if journal['state'] == 'rolled_back':
            raise ValueError('回退结果与中央库不一致，保留现场')
        receipt = target.execute('SELECT fingerprint, revision FROM migration_receipts WHERE id=?', (journal['id'],)).fetchone()
        if receipt != (preview['plan_fingerprint'], preview['revision'] + 1):
            raise ValueError('中央迁移凭据不匹配')
        return 'committed_hash'
    if observed != preview['target_hash'] or journal['state'] == 'completed':
        raise ValueError('中央库存在额外变更，拒绝覆盖')
    return 'original'


def _undo(registry, target, journal):
    preview = journal['plan']
    for edge in preview['edges']:
        if edge['status'] == 'add':
            target.execute('DELETE FROM edges WHERE source=? AND target=? AND kind=?', (edge['source'], edge['target'], edge['kind']))
    restore_trigger = target.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='reject_global_node_delete'").fetchone()[0]
    target.execute('DROP TRIGGER reject_global_node_delete')
    for item in preview['items']:
        if item['status'] == 'add':
            key = (item['workflow_id'],)
            target.execute('DELETE FROM lifecycle_events WHERE workflow_id=?', key)
            target.execute('DELETE FROM path_history WHERE workflow_id=?', key)
            target.execute('DELETE FROM nodes WHERE id=?', key)
    target.execute(restore_trigger)
    target.execute('DELETE FROM migration_receipts WHERE id=?', (journal['id'],))
    registry._bump(target)
    registry._validate_database(target, preview['registry_id'])


def _finish(registry, folder, journal, old, target, rollback):
    preview = journal['plan']
    pending = registry.home / '.migration-pending.json'
    path = folder / 'journal.json'
    marker = Path(preview['source'] + '.aw-migration')
    token = dict(id=journal['id'])
    if central._read_json(pending) != token:
        raise ValueError('迁移事务不匹配')
    observed = _verify(registry, journal, old, target)
    if not marker.exists():
        central._atomic_json(marker, token, overwrite=False)
    source_token = central._read_json(marker)
    if source_token not in (token, dict(token, sealed=True)):
        raise ValueError('来源库维护标记不匹配')
    if journal['state'] in ('rolling_back', 'rolled_back'):
        rollback = True
    if journal['state'] == 'completed' and rollback:
        raise ValueError('切换已核验，请先续办解除维护')
    if rollback:
        if journal['state'] != 'rolling_back':
            journal['done'] = []
        journal['state'] = 'rolling_back'
        central._atomic_json(path, journal)
        if observed == 'committed_hash':
            _undo(registry, target, journal)
            journal['rolled_back_hash'] = _database_hash(target)
    elif observed == 'original':
        _import(registry, target, journal)
        journal['committed_hash'] = _database_hash(target)
    central._atomic_json(path, journal)
    target.commit()
    target.execute('BEGIN IMMEDIATE')
    expected = 'committed_hash'
    if rollback:
        expected = 'rolled_back_hash' if 'rolled_back_hash' in journal else 'original'
    if _verify(registry, journal, old, target) != expected:
        raise ValueError('中央库提交结果不一致，保留维护状态')
    # 旧事务不引入新文件，无法确认归属的进度提示原样保留。
    progress = folder / 'progress.json'
    track = journal.get('progress_schema') == 1 and (not os.path.lexists(progress) or
                                                      _progress_count(folder, journal) is not None)
    # 每个锚点已原子替换并同步到磁盘。进度仅供展示，恢复始终重新核验全部锚点。
    for index, (location, saved) in enumerate(journal['anchors'].items(), 1):
        _write_anchor(Path(location) / central.IDENTITY, saved, rollback)
        if track:
            central._atomic_json(progress, dict(id=journal['id'], state=journal['state'], processed=index))
    if _verify(registry, journal, old, target) != expected:
        raise ValueError('中央库核验结果不一致，保留维护状态')
    for location, saved in journal['anchors'].items():
        if (Path(location) / central.IDENTITY).read_bytes().hex() != saved['before' if rollback else 'after']:
            raise ValueError('切换结果不一致，保留维护状态')
    if central._read_json(pending) != token or central._read_json(marker) != source_token:
        raise ValueError('维护标记已变化，保留现场')
    if rollback:
        marker.unlink()
        central._sync_directory(marker.parent)
    else:
        central._atomic_json(marker, dict(token, sealed=True))
    journal.update(state='rolled_back' if rollback else 'completed', revision=registry._meta(target)['revision'],
                   done=list(journal['anchors']))
    central._atomic_json(path, journal)
    if central._read_json(pending) != token:
        raise ValueError('中央维护标记已变化，保留现场')
    pending.unlink()
    central._sync_directory(registry.home)
    return _status(journal)


def _progress_count(folder, journal):
    progress = folder / 'progress.json'
    try:
        if journal.get('progress_schema') == 1 and progress.is_file() and not progress.is_symlink():
            info = central._read_json(progress)
            if (isinstance(info, dict) and info.get('id') == journal['id'] and info.get('state') == journal['state']
                    and type(info.get('processed')) is int and 0 <= info['processed'] <= len(journal['anchors'])):
                return info['processed']
    except (OSError, ValueError):
        pass
    return None


def _status(journal, folder=None):
    result = dict(transaction=journal['id'], state=journal['state'], processed=len(journal['done']),
                  total=len(journal['anchors']), revision=journal.get('revision'))
    if journal.get('warnings'):
        result['warnings'] = journal['warnings']
    if folder is not None and journal['state'] in ('prepared', 'rolling_back'):
        count = _progress_count(folder, journal)
        if count is not None:
            result['processed'] = count
    return result


def _journal(folder):
    if folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError('迁移事务目录不安全')
    record = central._read_json(folder / 'journal.json')
    if (not isinstance(record, dict) or record.get('id') != folder.name or record.get('schema_version', 1) != 1 or
            record.get('state') not in ('prepared', 'rolling_back', 'completed', 'rolled_back') or
            not isinstance(record.get('anchors'), dict) or not isinstance(record.get('plan'), dict) or
            not isinstance(record.get('done'), list)):
        raise ValueError('迁移日志无效，请保留现场')
    return record


def execute(registry, action, *, source=None, projects=(), fingerprint=None, transaction=None, writers_stopped=False):
    pending = registry.home / '.migration-pending.json'
    if action not in ('apply', 'resume', 'rollback', 'status'):
        raise ValueError('不支持的迁移操作')
    if action == 'apply':
        preview = plan(registry, source, projects)
        if not preview['can_apply'] or fingerprint != preview['plan_fingerprint']:
            raise ValueError('迁移条件未满足或计划已变化，请重新预览')
        transaction = central._uuid().replace('-', '')
    else:
        if transaction is None:
            if action == 'status':
                try:
                    pending.lstat()
                except FileNotFoundError:
                    with registry._transaction(readonly=True) as connection:
                        return dict(registry._meta(connection), state='idle')
            token = central._read_json(pending)
            transaction = token.get('id') if isinstance(token, dict) else None
        if not isinstance(transaction, str) or len(transaction) != 32 or any(character not in '0123456789abcdef' for character in transaction):
            raise ValueError('事务编号无效')
    folder = registry.home / 'migrations' / transaction
    if action != 'apply':
        journal = _journal(folder)
        if action == 'status':
            return _status(journal, folder)
        if journal['state'] in ('completed', 'rolled_back') and not pending.exists():
            if action == 'rollback' and journal['state'] == 'completed':
                raise ValueError('已经开放写入，禁止自动回退')
            # 解除维护后进程仍可能在建立保护点之前退出。只续办当前事务的保护，不重放迁移。
            if action == 'resume':
                with registry._transaction(readonly=True) as reader:
                    current = registry._meta(reader)
                if (current['registry_id'] == journal['plan'].get('registry_id') and
                        current['revision'] == journal.get('revision')):
                    registry.recovery_points.committed(protected=True)
            return _status(journal)
        preview = journal['plan']
        if digest({key: value for key, value in preview.items() if key != 'plan_fingerprint'}) != preview['plan_fingerprint']:
            raise ValueError('迁移日志中的计划已变化，请保留现场')
        if central._read_json(pending) != {'id': transaction}:
            raise ValueError('当前维护事务不匹配')
    if not writers_stopped:
        raise ValueError('请先停止旧写入器并明确确认停写')
    source = central._path(preview['source'])
    with contextlib.ExitStack() as stack:
        for item in sorted(preview['items'], key=lambda item: item['path']):
            project = Path(item['path'])
            if central._path(project) != project or _file_id(project) != item['directory']:
                raise ValueError('参与项目位置已变化')
            stack.enter_context(registry._project_guard(project))
            stack.enter_context(_upgrade().project_upgrade_transaction.project_lock(project))
        if not registry.lock_path.is_file() or registry.lock_path.is_symlink():
            raise ValueError('中央维护锁不可用')
        lock = stack.enter_context(registry.lock_path.open('rb'))
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old = stack.enter_context(contextlib.closing(SQLiteRegistry(source)._connect()))
        old.execute('BEGIN IMMEDIATE')
        target = stack.enter_context(contextlib.closing(registry._connect()))
        registry._checked_generation(target)
        if action == 'apply':
            check_maintenance(source)
            check_maintenance(registry.database_path)
            current = _inspect(registry, source, old, target, projects)
            if current != preview:
                raise ValueError('锁内复核发现变化，请重新预览')
            journal = _prepare(registry, folder, preview)
        else:
            journal = _journal(folder)
            if journal['plan'] != preview or journal['id'] != transaction:
                raise ValueError('锁内复核发现事务变化')
            for name, key in [('central', 'target_hash'), ('source', 'source_hash')]:
                backup = central._path(folder / (name + '.sqlite3'))
                with contextlib.closing(sqlite3.connect(backup.as_uri() + '?mode=ro', uri=True)) as reader:
                    if _database_hash(reader) != preview[key]:
                        raise ValueError('备份已变化，保留现场')
            journal['warnings'] = _retention_warnings(preview['items'])
        result = _finish(registry, folder, journal, old, target, action == 'rollback')
    registry.recovery_points.committed(protected=True)
    return result
