"""登记簿恢复点。业务提交后从独立只读连接取快照，轮换只操作有来源记录的普通副本。"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import os
import re
import sqlite3
import stat
import time
import uuid

if __package__:
    from . import global_registry as central
else:
    import global_registry as central


def _month(value):
    if (not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', value)
            or value.startswith('0000')):
        raise ValueError('备份月份记录异常，保留现场')
    return dt.date.fromisoformat(value + '-01')


def _utc_stamp(value):
    try:
        stamp = dt.datetime.fromisoformat(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError('自动备份创建时间异常，已停止轮换') from error
    if stamp.tzinfo != dt.timezone.utc or stamp.isoformat() != value:
        raise ValueError('自动备份创建时间不是标准 UTC 格式，已停止轮换')


def _newest_first(entries):
    return sorted(entries, key=lambda e: (e['created'], e['revision']), reverse=True)


def retention(entries, now):
    """输入只包括校验可用的普通副本。日期、月份固定采用 UTC。"""
    ordered = _newest_first(entries)
    keep = {e['name'] for e in ordered[:10]}
    dates, months = set(), set()
    for entry in ordered:
        date = dt.datetime.fromisoformat(entry['created']).date()
        month = date.year * 12 + date.month
        if 1 <= (now.date() - date).days <= 30 and date not in dates:
            dates.add(date)
            keep.add(entry['name'])
        if 1 <= now.year * 12 + now.month - month <= 12 and month not in months:
            months.add(month)
            keep.add(entry['name'])
    return keep


def _hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _file_stamp(path):
    """仅用于锁内检测已核验文件的变化，不能代替摘要和库内校验。"""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or any(central._location_exists(str(path) + suffix) for suffix in ('-wal', '-shm', '-journal'))):
        return None
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextlib.contextmanager
def _locked(directory):
    central._private_directory(directory)
    descriptor = os.open(directory, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        deadline = time.monotonic() + 5
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ValueError('备份目录正在使用，请稍后重试')
                time.sleep(0.01)
        yield
    finally:
        os.close(descriptor)


class RecoveryPoints:
    def __init__(self, registry):
        self.registry = registry
        self.root = registry.backups_dir / 'automatic'
        self.policy_path = registry.home / 'backup-policy.json'
        self.index = self.root / 'index.json'
        self.warnings = []
        self.last_result = None
        self.batching = False
        self.dirty = False

    def policy(self, action='show'):
        if action != 'show':
            with _locked(self.registry.home):
                settings = self.policy()
                if action not in ('on', 'off', 'cleanup-on', 'cleanup-off'):
                    raise ValueError('无效的备份策略')
                settings['cleanup' if action.startswith('cleanup-') else 'enabled'] = action.endswith('on')
                central._atomic_json(self.policy_path, settings)
                return settings
        settings = dict(enabled=True, cleanup=True)
        if os.path.lexists(self.policy_path):
            data = central._read_json(self.policy_path)
            if not isinstance(data, dict) or set(data) != set(settings) or not all(type(v) is bool for v in data.values()):
                raise ValueError('自动备份策略异常，请核对 backup-policy.json')
            settings.update(data)
        return settings

    def catalog(self, identity):
        if self.registry.backups_dir.is_symlink() or self.root.is_symlink():
            raise ValueError('备份目录不能是符号链接')
        if not os.path.lexists(self.index):
            return dict(registry_id=identity, version=1, entries=[], months=[])
        result = central._read_json(self.index)
        if (not isinstance(result, dict) or result.get('version') != 1 or result.get('registry_id') != identity
                or not isinstance(result.get('entries'), list) or not isinstance(result.get('months'), list)):
            raise ValueError('自动备份清单身份或格式异常，保留现场')
        for key in result['months']:
            _month(key)
        seen = set()
        for row in result['entries']:
            if (not isinstance(row, dict) or not isinstance(row.get('name'), str)
                    or not re.fullmatch(r'(ordinary|protected)-[0-9a-f]{32}\.sqlite3', row['name'])
                    or row['name'] in seen or row.get('registry_id') != identity
                    or type(row.get('revision')) is not int or row['revision'] < 1
                    or not isinstance(row.get('generation'), str) or not row['generation']
                    or not isinstance(row.get('sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', row['sha256'])):
                raise ValueError('自动备份来源异常，已停止轮换')
            _utc_stamp(row.get('created'))
            seen.add(row['name'])
        return result

    def _verified_stamp(self, entry, inspect=True, *, strict=True):
        path = self.root / entry['name']
        try:
            stamp = _file_stamp(path)
            if stamp is None or _hash(path) != entry['sha256']:
                return None
            if inspect:
                with self.registry._backup_reader(path, entry['registry_id']) as reader:
                    if (self.registry._meta(reader)['revision'] != entry['revision']
                            or self.registry._database_generation(reader) != entry['generation']):
                        return None
            return stamp
        except ValueError:
            return None
        except (OSError, sqlite3.Error) as error:
            # 只读诊断按不可用报告。轮换和重试不能把临时读取失败当作已证实的损坏。
            if strict:
                raise ValueError(f'无法核验自动副本 {path.name}，已停止轮换，请稍后重试。{error}') from error
            return None

    def valid(self, entry, inspect=False):
        return self._verified_stamp(entry, inspect, strict=False) is not None

    def verify_restore_source(self, path, meta):
        """自动目录的文件必须与生成时的清单一致。手工提供的外部快照沿用原校验。"""
        if path.parent != self.root:
            return
        entries = self.catalog(meta['registry_id'])['entries']
        entry = next((row for row in entries if row['name'] == path.name), None)
        if not entry or entry['revision'] != meta['revision'] or not self.valid(entry, inspect=True):
            raise ValueError('自动备份来源或摘要与清单不符，请使用 doctor 核对其他可用恢复点')

    def inspect(self, result, changed):
        catalog = self.catalog(result['registry_id'])
        months = set()
        known = {row['name'] for row in catalog['entries']}
        for path in self.root.glob('*.sqlite3'):
            if path.name not in known:
                result['gaps'].append(dict(code='unknown_backup', path=str(path), message='清单外的文件已保留，请核对来源'))
        generation = self.registry._config().get('generation', 'initial')
        for row in catalog['entries']:
            path = str(self.root / row['name'])
            usable = self.valid(row, inspect=True)
            result['backups'].append(dict(row, path=path, usable=usable))
            if usable:
                months.add(row['created'][:7])
            else:
                result['gaps'].append(dict(code='invalid_backup', path=path, message='自动副本缺失或校验失败'))
        now = dt.datetime.now(dt.timezone.utc)
        # 当月未结束，未成功备份由 covered 标示。已存在的副本丢失则立即报告。
        for key in changed:
            _month(key)
        expected = set(catalog['months']) | (changed - {now.strftime('%Y-%m')})
        for key in sorted(expected - months):
            date = _month(key)
            if 0 <= (now.year - date.year) * 12 + now.month - date.month <= 12:
                reason = '曾有变更' if key in changed else '曾有备份'
                result['gaps'].append(dict(code='missing_backup_month', month=key,
                                           message=f'{key} {reason}，缺少可用恢复点'))
        result['automatic'] = dict(self.policy(), directory=str(self.root), timezone='UTC', generation=generation,
                                   bytes=sum(p.stat().st_size for p in self.root.glob('*.sqlite3') if not p.is_symlink() and p.is_file()))
        latest = max((row['revision'] for row in result['backups']
                      if row['usable'] and row.get('generation') == generation), default=None)
        result['automatic'].update(latest_revision=latest, covered=latest == result['revision'])

    def create(self, protected=False, explicit=False):
        registry = self.registry
        if not protected and not explicit and not self.policy()['enabled']:
            return {'status': 'disabled'}

        # 顺序固定为中央维护锁、备份目录锁、取读快照。冷读升级为独占时重新取锁。
        @contextlib.contextmanager
        def lock_catalog():
            if not registry.lock_path.is_file():
                raise ValueError('缺少中央维护锁，拒绝创建备份')
            central._private_directory(registry.backups_dir)
            with _locked(self.root):
                yield

        with registry._guarded_connection(readonly=True, before_open=lock_catalog) as reader:
            meta = registry._meta(reader)
            if central.parent_conflicts(reader):
                raise ValueError('登记簿存在多个父节点，请先核对并修复关系')
            generation = registry._checked_generation(reader)
            index = self.catalog(meta['registry_id'])
            kind = 'protected' if protected else 'ordinary'
            for row in reversed(index['entries']):
                if (row['name'].startswith(kind + '-') and row['generation'] == generation
                        and row['revision'] == meta['revision']
                        and self._verified_stamp(row, strict=not protected) is not None):
                    if explicit and not protected and self.policy()['cleanup']:
                        self.rotate(index, row, dt.datetime.now(dt.timezone.utc))
                    return dict(meta, status='unchanged', destination=str(self.root / row['name']))
            path = self.root / (kind + '-' + uuid.uuid4().hex + '.sqlite3')
            if registry._copy_database(reader, path) != meta:
                raise ValueError('快照与读取修订不一致，停止清理')
            now = dt.datetime.now(dt.timezone.utc)
            entry = dict(meta, name=path.name, generation=generation, created=now.isoformat(), sha256=_hash(path))
            if not self.valid(entry, inspect=True):
                raise ValueError('新快照复核失败，停止清理')
            index['entries'].append(entry)
            index['months'] = sorted(set(index['months']) | {entry['created'][:7]})
            central._atomic_json(self.index, index)
            if not protected and self.policy()['cleanup']:
                self.rotate(index, entry, now)
            result = dict(meta, status='backup_completed', destination=str(path))
            if not protected and not explicit and not any(
                    row['name'].startswith('ordinary-') for row in index['entries'][:-1]):
                result['notice'] = (f'仅备份登记簿，包含项目名称和路径。首份自动备份占用 {path.stat().st_size} 字节，'
                                    f'存放于 {self.root}。关闭用 backup-policy off。')
            return result

    def rotate(self, index, latest, now):
        ordinary = [row for row in index['entries'] if row['name'].startswith('ordinary-')]
        if len(ordinary) <= 10:
            return
        # 失效只会让更早的副本递补。比最早待删项还旧的保留项不会影响任何删除决定，
        # 日常密集写入无需逐一读取旧月份的整库文件。doctor 仍逐个核验。
        ordered = _newest_first(ordinary)
        reserved = retention(ordered, now)
        end = max((i for i, row in enumerate(ordered, 1) if row['name'] not in reserved), default=0)
        if not end:
            return
        # 最近一次创建或重试已完整核验 latest。其余候选也必须能按清单实际恢复。
        stamps = {row['name']: self._verified_stamp(row) for row in ordered[:end] if row is not latest}
        eligible = [row for row in ordered[:end] if row is latest or stamps[row['name']] is not None]
        if len(eligible) < end:
            self.warnings.append(dict(code='invalid_backup', message='无效副本留在原处，请核对 doctor'))
        keep = retention(eligible, now) | {latest['name']}
        if any(row['created'] > latest['created'] for row in eligible):
            raise ValueError('备份时间倒退，本次不清理')
        retained = {self.root / name: stamps[name] for name in keep if name != latest['name']}
        for row in eligible:
            if row['name'] in keep:
                continue
            # 最新和待删副本复查摘要，其余保留依据逐次查变，避免整批重复读取。
            if (not self.valid(latest) or not self.valid(row)
                    or any(_file_stamp(path) != stamp for path, stamp in retained.items())
                    or central._read_json(self.index) != index or not self.policy()['cleanup']):
                raise ValueError('轮换期间文件已变化，停止清理')
            # 先撤销管理再删除。中断最多遗留一份不再自动清理的文件。
            index['entries'].remove(row)
            central._atomic_json(self.index, index)
            (self.root / row['name']).unlink()
            central._sync_directory(self.root)

    def _failure_notice(self, error, protected):
        current = latest = None
        try:
            with self.registry._transaction(readonly=True) as reader:
                meta = self.registry._meta(reader)
                current = meta['revision']
                generation = self.registry._config().get('generation', 'initial')
                rows = self.catalog(meta['registry_id'])['entries']
            # 仅在失败时回查，损坏或上一代的副本不能作为当前可恢复修订。
            for row in sorted(rows, key=lambda item: item['revision'], reverse=True):
                if row['generation'] == generation and self.valid(row, inspect=True):
                    latest = row['revision']
                    break
        except (OSError, ValueError, sqlite3.Error):
            pass  # 诊断不可用时也必须保留原告警与业务已提交的事实。
        retry = 'protect' if protected else 'retry'
        message = (f'登记簿已提交，备份或轮换未完成。当前修订 {current or "未知"}，'
                   f'本代最近可核验的自动恢复点修订 {latest or "未确认"}。'
                   f'请单独执行 backup-policy {retry}，无需重放业务。{error}')
        return dict(code='automatic_backup_failed', message=message,
                    current_revision=current, latest_revision=latest)

    def committed(self, protected=False):
        if self.batching and not protected:
            self.dirty = True
            return
        self.last_result = None
        try:
            self.last_result = self.create(protected=protected)
        except (OSError, ValueError, sqlite3.Error) as error:
            self.warnings.append(self._failure_notice(error, protected))

    @contextlib.contextmanager
    def batch(self):
        self.batching = True
        try:
            yield
        finally:
            self.batching = False
            if self.dirty:
                self.dirty = False
                self.committed()
