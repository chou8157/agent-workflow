"""工作空间的本机身份、独立授权和源目录保护。配置不随归档迁移。"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time
import uuid

FLOW = '.agent-workflow'
ITEMS = FLOW + '/30-records/work-items/'
MARKER = FLOW + '/.workspace-id.json'
ANCHOR = '.frontier-node.json'
GRANTS = {'agents-managed', 'agents-user', 'baseline', 'paths', 'published'}


def encoded(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    return digest(encoded(value))


def checked(path):
    path = Path(path).expanduser().absolute()
    if '..' in path.parts or path.resolve(strict=False) != path:
        raise ValueError('请使用不含链接和回退段的实际路径')
    return path


def storage(root=None):
    home = checked(Path.home() / FLOW / 'workspace-backups')
    if root and (home == root or root in home.parents or home in root.parents):
        raise ValueError('本机备份目录必须与工作空间相互独立')
    return home


def private(folder):
    checked(folder)
    folder.mkdir(mode=0o700, exist_ok=True, parents=True)
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('备份目录必须为当前用户独占的私有目录')


@contextmanager
def directory_lock(folder, *, shared=False, timeout=0):
    fd = os.open(checked(folder), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise ValueError('工作空间或备份目录正在写入，请稍后重试') from None
                time.sleep(min(0.05, left))
        if not os.path.samestat(os.fstat(fd), checked(folder).lstat()):
            raise ValueError('等待时工作空间或备份目录已变化')
        yield
    finally:
        os.close(fd)


def read_json(path, *, local=False):
    checked(path)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 4 * 1024 * 1024
            or (local and (info.st_uid != os.getuid() or info.st_mode & 0o077))):
        raise ValueError('本机配置或身份文件不安全')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError('配置读取期间发生变化')
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError('本机配置或身份格式无效')
    return value


def persist(path, value):
    private(path.parent)
    checked(path)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(encoded(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def global_policy(mode=None):
    home = storage()
    path = home / 'policy.json'
    if mode in ('on', 'off'):
        private(home)
        with directory_lock(home):
            persist(path, {'enabled': mode == 'on'})
    elif mode is not None:
        raise ValueError('全局开关只接受 on 或 off')
    data = read_json(path, local=True)
    if data is not None and type(data.get('enabled')) is not bool:
        raise ValueError('全局策略无效')
    return bool(data and data['enabled'])


def valid_id(value):
    if not isinstance(value, str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,127}', value):
        raise ValueError('身份无效，请核实来源')
    return value


def identity(root):
    root = checked(root)
    flow = checked(root / FLOW)
    if not flow.is_dir() or os.path.lexists(root / '.frontier-backup.json'):
        raise ValueError('需要活动工作空间')
    marker = read_json(root / MARKER)
    node = read_json(root / ANCHOR)
    if node is not None and (node.get('schema_version') != 1 or type(node.get('schema_version')) != int
                             or ('network_enabled' in node and type(node['network_enabled']) != bool)):
        raise ValueError('旧锚点需要人工核对')
    node_id = valid_id(node.get('node_id')) if node is not None else None
    if marker is not None:
        return valid_id(marker.get('id')), node_id
    if node_id:
        return node_id, node_id
    # 无登记簿时先以目录实例定位，确认配置或导出时将此身份固定在本机。
    return str(uuid.uuid5(uuid.NAMESPACE_URL, fingerprint(binding(root)))), None


def binding(root):
    info = checked(root / FLOW).stat()
    return {'root': str(root), 'device': info.st_dev, 'inode': info.st_ino,
            'birth': getattr(info, 'st_birthtime', None)}


def settings_path(root):
    return storage(root) / ('space-' + fingerprint(str(root)) + '.json')


def activation_path(key):
    return storage() / ('activating-' + valid_id(key) + '.json')


def activation(key):
    # 写前意图仅记录将激活的目录实例，不携带旧授权。未生效的意图不改变原绑定。
    return read_json(activation_path(key), local=True)


def _activated(root, key):
    pending = activation(key)
    return (pending is not None and pending == binding(root)
            and read_json(root / MARKER) == {'id': key})


def policy(root):
    root = checked(root)
    key, node_id = identity(root)
    saved = read_json(settings_path(root), local=True)
    if os.path.lexists(root / MARKER) and _activated(root, key):
        # 激活已成功、本机记账中断。用未授权的安全默认值接手，绝不恢复旧许可。
        saved = None
    if saved is not None:
        if (saved.get('binding') != binding(root) or saved.get('node') not in (node_id, None)
                or (os.path.lexists(root / MARKER) and saved.get('id') != key)):
            raise ValueError('工作空间身份或目录已变化，原授权不可沿用')
        key = valid_id(saved.get('id'))
        if saved.get('mode') == 'files-v1':
            from workspace_files import decode_policy
            saved = decode_policy(saved)
        elif any(k in saved for k in ('file_bindings', 'file_mode', 'file_paths')):
            raise ValueError('持续保护配置不完整，请核对原设置')
        if (saved.get('mode') not in ('inherit', 'on', 'off') or type(saved.get('authorized')) != bool
                or saved.get('retention') not in ('rotate', 'keep') or not isinstance(saved.get('grants'), list)):
            raise ValueError('本机工作空间配置无效')
    result = dict(saved or dict(mode='inherit', authorized=False, grants=[], retention='rotate'),
                  binding=binding(root), id=key, node=node_id)
    result.setdefault('approvals', {})
    enabled = global_policy() if result['mode'] == 'inherit' else result['mode'] == 'on'
    return dict(result, enabled=enabled, directory=str(storage(root) / key))


def verification_grants(grants):
    """限期核验单独授权，绑定精确清单行，不授予原件复制权。"""
    rows = {}
    for value in grants:
        if not isinstance(value, str) or not value.startswith('verify-expiring:'):
            continue
        digest, _, path = value[len('verify-expiring:'):].partition(':')
        if (not re.fullmatch('[0-9a-f]{64}', digest) or not path
                or rows.get(path, digest) != digest or 'evidence:' + path in grants):
            raise ValueError('限期核验须绑定唯一的清单行摘要和路径，不能同时授权复制同一原件')
        rows[path] = digest
    return rows


def check_grants(grants):
    from workspace_archive import validate_path
    verification_grants(grants)
    for value in grants:
        if not isinstance(value, str):
            raise ValueError('无效许可')
        if value in GRANTS:
            continue
        if value.startswith('verify-expiring:'):
            path = value.split(':', 2)[2]
        elif value.startswith('evidence:'):
            path = value[len('evidence:'):]
        else:
            raise ValueError('许可须为已知范围或逐文件原件')
        validate_path(path)
        if not path.startswith(ITEMS) or not re.fullmatch(r'W-[A-Za-z0-9][A-Za-z0-9-]*/evidence/.+', path[len(ITEMS):]):
            raise ValueError('原件授权路径必须属于指定工作项')


def configure(root, *, mode=None, authorize=False, revoke=False, grants=(), retention=None,
              files=(), file_paths=(), remove_files=(), apply=None, batch=None):
    root = checked(root)
    if mode not in (None, 'on', 'off', 'inherit') or retention not in (None, 'rotate', 'keep'):
        raise ValueError('开关或保留策略无效')
    if files or file_paths or apply is not None or batch is not None:
        from workspace_files import select_files
        if revoke or remove_files:
            raise ValueError('选入与撤销须分开进行')
        return select_files(root, files, file_paths, mode, retention, grants, authorize, apply, batch)
    if remove_files and (mode or authorize or revoke or grants or retention):
        raise ValueError('单独使用 --remove-file 移除指定文件')
    if (authorize and (not retention or revoke)) or (not authorize and (grants or retention)):
        raise ValueError('授权需明确保留策略，变更范围或清理方式需重新授权')
    check_grants(grants)
    home = storage(root)
    private(home)
    with directory_lock(home):
        config = policy(root)
        if authorize:
            if config.get('file_bindings'):
                raise ValueError('已有持续保护，请列全 --file 重新预览，或先明确撤销')
            from workspace_assets import approval_rows
            config.update(authorized=True, grants=sorted(set(grants)), retention=retention,
                          approvals=approval_rows(root, grants))
        if remove_files or revoke:
            from workspace_files import remove_selection
            remove_selection(config, remove_files, revoke)
        if revoke:
            config.update(authorized=False, grants=[], approvals={})
        if mode:
            config.update(mode=mode)
        if config.get('consent_id') or revoke:
            config['consent_id'] = uuid.uuid4().hex
        remember(root, config)
    return policy(root)


def remember(root, config):
    value = {k: config[k] for k in ('id', 'binding', 'node', 'mode', 'authorized', 'grants', 'retention')}
    value['approvals'] = config.get('approvals', {})
    if 'consent_id' in config:
        value['consent_id'] = config['consent_id']
    if config.get('file_bindings'):
        # 旧端会拒绝陌生模式，防止忽略文件规则后用缺件包轮换。
        value.update(mode='files-v1', file_mode=config['mode'], file_bindings=config['file_bindings'],
                     file_paths=config['file_paths'])
    if len(encoded(value)) > 4 * 1024 * 1024:
        raise ValueError('本机策略超出可读取大小，请缩小范围')
    home = storage(root)
    private(home)
    owner = home / valid_id(config['id']) / 'owner.json'
    previous = read_json(owner, local=True)
    resuming = _activated(root, config['id'])
    if previous is not None and previous != config['binding'] and not resuming:
        raise ValueError('存在另一工作空间绑定，请先核对来源及停写状态')
    persist(owner, config['binding'])
    persist(settings_path(root), value)
    if resuming:
        activation_path(config['id']).unlink()


def require_idle(root):
    import project_upgrade_transaction
    import delivery_context
    published = delivery_context.artifact_directory(root, 'published')
    if any(delivery_context.pending_receipts(published)):
        raise ValueError('交付事务尚未完成，请先核对和续办交付')
    if project_upgrade_transaction.pending(root):
        raise ValueError('请先恢复项目升级事务')
    items = checked(root / ITEMS)
    if items.exists():
        for item in items.iterdir():
            if item.name.startswith('W-'):
                if item.is_symlink() or not item.is_dir() or os.path.lexists(item / '.finalize-pending.json'):
                    raise ValueError('工作项路径异常或收口尚未完成')
