#!/usr/bin/env python3
"""生成、检查和发布独立的外部交付文档。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

DELIVERY_REL = Path(".agent-workflow") / "30-records" / "delivery"
STAGING = "staging"
PUBLISHED = "published"
ARCHIVE = "archive"
VALID_TYPES = {"weekly", "phase_report", "delivery", "acceptance", "release"}
VALID_STATUSES = {"draft", "review", "approved", "published", "superseded", "withdrawn", "archived"}
FORBIDDEN = (".agent-workflow/", "待确认", "未验证")
# ID 使用 ASCII 标识符边界，中文紧邻编号时仍需识别；SW-203 等前缀业务串不匹配。
INTERNAL_WORK_ITEM = re.compile(r"\bW-[A-Za-z0-9][A-Za-z0-9_-]*\b", re.ASCII)
SENSITIVE = re.compile(r"(?i)(password|passwd|token|secret|手机号|身份证)")


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def delivery_root(project: Path) -> Path:
    return project / DELIVERY_REL


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_artifact_id(artifact_id: str) -> None:
    """交付 ID 是原样保留的单个名称；POSIX 字面反斜杠仍合法。"""
    if (not isinstance(artifact_id, str) or not artifact_id.strip() or
            artifact_id in {".", ".."} or "\x00" in artifact_id or
            "/" in artifact_id or (os.altsep and os.altsep in artifact_id) or
            artifact_id.casefold() == "readme"):
        raise ValueError("交付名称无效：不能使用路径、空白名称或保留名 README")


def artifact_directory(project: Path, directory: str) -> Path:
    """允许项目根别名；根以下交付目录链必须为真实目录。只读预检。"""
    if directory not in {STAGING, PUBLISHED, ARCHIVE}:
        raise ValueError("不支持的交付目录")
    current = Path(project).resolve()
    for part in (None, *DELIVERY_REL.parts, directory):
        if part is not None:
            current = current / part
        if current.is_symlink() or (current.exists() and not current.is_dir()):
            raise ValueError(f"交付目录存在链接或类型冲突：{current}")
    return current


def artifact_pair(project: Path, directory: str, artifact_id: str,
                  required: bool = False, writable=(), absent: bool = False) -> tuple[Path, Path]:
    validate_artifact_id(artifact_id)
    root = artifact_directory(project, directory)
    paths = (root / f"{artifact_id}.md", root / f"{artifact_id}.json")
    present = []
    for path in paths:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"交付文件存在链接或类型冲突：{path}")
        exists = path.exists()
        present.append(exists)
        if exists and path.suffix in writable and path.stat().st_nlink > 1:
            raise ValueError(f"交付改写目标存在多个硬链接：{path}")
    if absent and any(present):
        raise ValueError("已发布版本不可原地覆盖，或归档目标已存在（正文或元数据）")
    if (required and not all(present)) or any(present) != all(present):
        raise ValueError(f"交付正文与旁置元数据不完整：{artifact_id}")
    return paths


def read_artifact_metadata(path: Path, artifact_id: str) -> dict:
    return _parse_metadata(path.read_bytes(), artifact_id)


def _parse_metadata(raw, artifact_id):
    metadata = json.loads(raw)
    if not isinstance(metadata, dict) or metadata.get("artifact_id") != artifact_id:
        raise ValueError("交付元数据身份必须与请求名称及文件名一致")
    return metadata


def ensure_dirs(project: Path) -> None:
    paths = [artifact_directory(project, name) for name in (STAGING, PUBLISHED, ARCHIVE)]
    for path in paths:
        path.mkdir(parents=True, exist_ok=True)


def _metadata_bytes(metadata: dict) -> bytes:
    return (json.dumps(metadata, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _write_bytes(path: Path, content: bytes, exclusive: bool = False) -> None:
    try:
        with path.open("xb" if exclusive else "wb") as stream:
            stream.write(content)
    except OSError as error:
        raise OSError(f"交付写入失败：{path}；此前文件可能已写入，请保留现场核查") from error


def validate_metadata(metadata: dict[str, object], published: bool = False) -> None:
    required = {"artifact_id", "artifact_type", "audience", "period", "version", "status"}
    missing = sorted(required - metadata.keys())
    if missing:
        raise ValueError(f"交付物缺少字段：{'、'.join(missing)}")
    if not isinstance(metadata["artifact_type"], str) or metadata["artifact_type"] not in VALID_TYPES:
        raise ValueError("不支持的交付物类型")
    if not str(metadata["audience"]).strip() or not str(metadata["period"]).strip():
        raise ValueError("交付物必须填写 audience 和 period")
    if published and metadata["status"] != "published":
        raise ValueError("发布目录中的交付物必须是 published 状态")
    if not isinstance(metadata["status"], str) or metadata["status"] not in VALID_STATUSES:
        raise ValueError("不支持的交付物状态")


def check_common_content(content: str) -> list[str]:
    """生成、发布和存量检查共用的普通内容规则。"""
    findings = []
    for marker in FORBIDDEN:
        if marker in content:
            findings.append(f"包含禁止内容：{marker}")
    if INTERNAL_WORK_ITEM.search(content):
        findings.append("包含内部工作项 ID")
    return findings


def check_content(content: str) -> list[str]:
    findings = check_common_content(content)
    if SENSITIVE.search(content):
        findings.append("可能包含敏感信息")
    return findings


def _valid_time(value):
    if not isinstance(value, str) or 'T' not in value:
        return False
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).tzinfo is not None
    except ValueError:
        return False


def _approval_matches(metadata, digest):
    return metadata.get('approved_sha256') == digest and _valid_time(metadata.get('approved_at'))


def validate_published_digest(metadata, digest):
    if metadata.get('content_sha256') != digest:
        raise ValueError('正文内容哈希不匹配')
    # 保留无审批摘要的历史发布件，不追认其为新审批。
    if 'approved_sha256' in metadata and not _approval_matches(metadata, digest):
        raise ValueError('发布正文与审批摘要或审批时间不符')


def read_published_metadata(project, name):
    _, path = artifact_pair(project, PUBLISHED, name, required=True)
    return read_artifact_metadata(path, name)


def validate_replacement(metadata, lookup):
    """只核对相邻两端，避免沿损坏的历史引用递归读取。"""
    current = metadata['artifact_id']
    if (metadata['status'] == 'superseded') != ('superseded_by' in metadata):
        raise ValueError('替代状态与后继记录不一致')
    for key, reverse in (('superseded_by', 'supersedes'), ('supersedes', 'superseded_by')):
        if key not in metadata:
            continue
        other = metadata[key]
        validate_artifact_id(other)
        if other == current:
            raise ValueError('交付物不能替代自身')
        peer = lookup(other)
        if peer.get(reverse) != current or (key == 'supersedes' and peer.get('status') != 'superseded'):
            raise ValueError(f'交付替代关系不一致，请核对 {current} 与 {other}')


def validate_publication(metadata, body, lookup_metadata):
    """项目检查、恢复与发布后的操作共用存量规则，旧版无审批摘要仍可查验。"""
    required = {"artifact_id", "artifact_type", "audience", "period", "version", "status", "content_sha256"}
    missing = sorted(required - metadata.keys())
    if missing:
        raise ValueError(f"缺少字段：{'、'.join(missing)}")
    if metadata["status"] not in ("published", "superseded", "withdrawn"):
        raise ValueError("发布物状态必须是 published、superseded 或 withdrawn")
    validate_replacement(metadata, lookup_metadata)
    validate_published_digest(metadata, hashlib.sha256(body).hexdigest())
    content = body.decode('utf-8', errors='replace')
    if check_common_content(content):
        raise ValueError("正文包含内部路径或未确认判断")


def _validate_supersede_chain(project, old, new):
    """仅本次两端使用拟提交的关系，允许原回执下尚未写齐的那一条边。"""
    chain = {item['artifact_id']: item for item in (old, new)}
    unchecked = [old, new]

    def lookup(name):
        if name not in chain:
            chain[name] = read_published_metadata(project, name)
            unchecked.append(chain[name])
        return chain[name]

    # 写入前和移除回执前均重读链内正文及历史元数据，链外只核对反向引用。
    while unchecked:
        metadata = unchecked.pop()
        name = metadata['artifact_id']
        body, _ = artifact_pair(project, PUBLISHED, name, required=True)
        try:
            validate_publication(metadata, body.read_bytes(), lookup)
        except ValueError as error:
            raise ValueError(f'交付替代链 {name}：{error}，请核对已审批原文') from error

    # 局部还原可能抹掉链内一端的记录。链外若仍指向链内，必是单向引用。
    for path in artifact_directory(project, PUBLISHED).iterdir():
        if path.suffix != '.json' or path.stem in chain:
            continue
        peer = read_published_metadata(project, path.stem)
        for key in ('supersedes', 'superseded_by'):
            other = peer.get(key)
            if isinstance(other, str) and other in chain:
                raise ValueError(f'交付替代关系不一致，请核对 {path.stem} 与 {other}')


def write_artifact(project: Path, artifact_id: str, artifact_type: str, audience: str, period: str, content: str,
                   source_paths: list[Path] | None = None) -> Path:
    target, meta_path = artifact_pair(project, STAGING, artifact_id, writable=(".md", ".json"))
    _pending_for(project, 'generate', artifact_id)
    artifact_pair(project, ARCHIVE, artifact_id, absent=True)
    if artifact_type not in VALID_TYPES:
        raise ValueError(f"不支持的交付物类型：{artifact_type}")
    findings = check_content(content)
    if findings:
        raise ValueError("；".join(findings))
    if meta_path.exists():
        validate_metadata(read_artifact_metadata(meta_path, artifact_id))
    metadata = {
        "artifact_id": artifact_id, "artifact_type": artifact_type,
        "audience": audience, "period": period, "version": 1,
        "status": "draft", "created_at": now_iso(),
    }
    validate_metadata(metadata)
    sources = []
    for source in source_paths or []:
        source = Path(source).resolve()
        if not source.is_file():
            raise ValueError(f"找不到来源文件：{source}")
        if any(source == path or (path.exists() and source.samefile(path)) for path in (target, meta_path)):
            raise ValueError("显式来源不能同时作为交付正文或元数据写入目标")
        sources.append({"path": str(source), "sha256": sha256(source), "captured_at": now_iso()})
    body = (content.rstrip() + "\n").encode("utf-8")
    metadata["source_snapshot"] = {"content_sha256": hashlib.sha256(body).hexdigest(),
                                   "sources": sources, "captured_at": now_iso()}
    raw_metadata = _metadata_bytes(metadata)
    # 所有输入、来源读取和序列化完成后，才允许创建目录与写入。
    artifact_pair(project, STAGING, artifact_id, writable=(".md", ".json"))
    ensure_dirs(project)
    _write_bytes(target, body, exclusive=not target.exists())
    _write_bytes(meta_path, raw_metadata, exclusive=not meta_path.exists())
    return target


def _temp_id(path, name, stat):
    return _digest(_metadata_bytes([path.name, name, stat.st_dev, stat.st_ino]))


def _interrupted_link(path, record):
    """只识别建链前已登记的同目录临时名，未知硬链接一律保留。"""
    stat = path.stat()
    if stat.st_nlink == 1:
        return None
    if stat.st_nlink == 2 and record and record.get('temp_id'):
        for temp in path.parent.iterdir():
            if (re.fullmatch(r'\.delivery-[a-z0-9_]+', temp.name)
                    and _temp_id(path, temp.name, stat) == record['temp_id']
                    and not temp.is_symlink() and temp.samefile(path)):
                return temp
    raise ValueError(f'无法确认硬链接归属：{path}。请保留全部文件，人工核对设备号、inode 和链接来源，'
                     '确认并处理额外链接后再用原 ID 重试')


def _commit_file(path: Path, raw: bytes, previous=None, *, journal=None) -> None:
    """先持久化完整文件。首次写入用独占链接，更新只接受预检时的原件。"""
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.delivery-')
    try:
        with os.fdopen(fd, 'wb') as stream:
            if journal is not None:
                # 同时至多有一个建链窗口。首次写回执时自记，发布文件建链前原子更新回执。
                receipt, record = journal
                prior = _metadata_bytes(record)
                record['temp_id'] = _temp_id(path, Path(temp).name, os.fstat(fd))
                if path == receipt:
                    raw = _metadata_bytes(record)
                else:
                    _commit_file(receipt, _metadata_bytes(record), prior)
            if stream.write(raw) != len(raw):
                raise OSError('交付文件短写')
            stream.flush()
            os.fsync(stream.fileno())
        if previous is None:
            os.link(temp, path)
        else:
            if (path.is_symlink() or path.stat().st_nlink != 1 or not os.access(path, os.W_OK)
                    or path.read_bytes() != previous):
                raise ValueError(f'交付原件已变化或不可写，已保留现场：{path}')
            os.chmod(temp, path.stat().st_mode & 0o777)
            os.replace(temp, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError as error:
        raise OSError(f'写入失败：{path}，请保留现场，排除故障后用原 ID 重试') from error
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _pending_path(operation, paths):
    key = hashlib.sha256(_metadata_bytes([operation, [p.name for p in paths]])).hexdigest()
    return paths[0].parent / ('.pending-' + key)


def _digest(raw):
    return hashlib.sha256(raw).hexdigest() if raw is not None else None


def pending_receipts(directory):
    if directory.is_dir():
        for path in directory.iterdir():
            if re.fullmatch(r'\.pending-[a-f0-9]{64}', path.name):
                yield path


def read_receipt(receipt):
    if receipt.is_symlink() or not receipt.is_file():
        raise ValueError('交付恢复记录路径异常，请保留现场核对')
    raw = receipt.read_bytes()
    try:
        info = json.loads(raw)
    except ValueError as error:
        raise ValueError('交付恢复记录无法解析，请保留现场人工核对') from error
    if (not isinstance(info, dict) or not _valid_time(info.get('time')) or
            not isinstance(info.get('writes'), list) or len(info['writes']) != 2 or
            any(not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], str) for row in info['writes'])):
        raise ValueError('交付恢复记录异常，请保留现场核对')
    names = [row[0] for row in info['writes']]
    operation = info.get('operation')
    ids = tuple(Path(name).stem for name in names if name.endswith('.json'))
    for key in ids:
        validate_artifact_id(key)
    if operation == 'publish' and len(ids) == 1:
        expected = [ids[0] + '.md', ids[0] + '.json']
    elif operation == 'supersede' and len(set(ids)) == 2:
        expected = [key + '.json' for key in ids]
    else:
        raise ValueError('交付恢复操作异常，请保留现场核对')
    def valid_digest(value):
        return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value)

    sources = info.get('sources')
    if (not isinstance(sources, list) or len(sources) != len(ids) or not all(map(valid_digest, sources))
            or ('temp_id' in info and not valid_digest(info['temp_id']))
            or any(not valid_digest(after) or not (before is None if operation == 'publish' else valid_digest(before))
                   for _, before, after in info['writes'])):
        raise ValueError('交付恢复记录摘要异常，请保留现场核对')
    if (names != expected or _pending_path(operation, [receipt.parent / name for name in expected]) != receipt
            or raw != _metadata_bytes(info)):
        raise ValueError('交付恢复记录与目标不符，请保留现场核对')
    return info, ids


def interrupted_links(receipt, info):
    """只读检查回执及其已校验的目标名，供检查器和原操作续办共用。"""
    paths = [receipt] + [receipt.parent / row[0] for row in info['writes']]
    for path in paths:
        if path.is_symlink() or path.exists() and not path.is_file():
            raise ValueError(f'交付恢复目标异常：{path}')
        if path.exists():
            temp = _interrupted_link(path, info)
            if temp is not None:
                yield temp


def _pending_for(project, operation, *ids):
    """仅相同操作、相同顺序的 ID 可续办，另一份回执占用任一端也须停止。"""
    pending = None
    for path in pending_receipts(artifact_directory(project, PUBLISHED)):
        info, reserved = read_receipt(path)
        if not set(ids).intersection(reserved):
            continue
        if operation != info['operation'] or ids != reserved:
            raise ValueError(f"交付写入未完成，请核对现场后以原 ID 重试 {info['operation']} {reserved!r}")
        pending = info
    return pending


def _pair_commit(operation, updates, sources, pending, *, check_links=None):
    """回执只存摘要。两端都与原值或目标值吻合时才续办，绝不重写已完成的一端。"""
    receipt = _pending_path(operation, [p for p, _, _ in updates])
    stamp = pending['time'] if pending else now_iso()
    values = [(p, before, render(stamp)) for p, before, render in updates]
    record = {'operation': operation, 'time': stamp, 'sources': [_digest(raw) for raw in sources], 'writes': []}
    outstanding = []
    interrupted = list(interrupted_links(receipt, pending)) if pending else []
    if pending and 'temp_id' in pending:
        record['temp_id'] = pending['temp_id']
    for index, (path, before, after) in enumerate(values):
        if path.is_symlink() or path.exists() and not path.is_file():
            raise ValueError(f'交付恢复目标异常：{path}')
        current = path.read_bytes() if path.exists() else None
        if pending and current == after:
            original = pending['writes'][index][1]
        elif current == before:
            original = _digest(before)
            outstanding.append((path, after, before))
        else:
            raise ValueError(f'交付目标已变化，未覆盖：{path}')
        record['writes'].append([path.name, original, _digest(after)])
    if pending and (record != pending or receipt.read_bytes() != _metadata_bytes(record)):
        raise ValueError('交付内容在中断后已变化，请保留原件并核对恢复记录')
    if check_links:
        check_links()
    if pending:
        # 两端与来源全部核对成功后，才允许移除本次建链留下的临时名。
        for temp in interrupted:
            temp.unlink()
    else:
        _commit_file(receipt, _metadata_bytes(record), journal=(receipt, record))
    for path, after, before in outstanding:
        if before is None:
            _commit_file(path, after, journal=(receipt, record))
        else:
            _commit_file(path, after, before)
    if check_links:
        check_links()
    if any(p.read_bytes() != after for p, _, after in values) or receipt.read_bytes() != _metadata_bytes(record):
        raise ValueError('交付结果与记录不符，请保留现场核对')
    receipt.unlink()


def publish_artifact(project: Path, artifact_id: str) -> Path:
    source, metadata_path = artifact_pair(project, STAGING, artifact_id, required=True)
    directory = artifact_directory(project, PUBLISHED)
    target = directory / (artifact_id + '.md')
    target_meta = directory / (artifact_id + '.json')
    pending = _pending_for(project, 'publish', artifact_id)
    # 归档后可能仍有原批准稿，不能让历史 ID 再次指向别的发布件。
    artifact_pair(project, ARCHIVE, artifact_id, absent=True)
    if not pending:
        artifact_pair(project, PUBLISHED, artifact_id, absent=True)
    metadata_raw = metadata_path.read_bytes()
    metadata = _parse_metadata(metadata_raw, artifact_id)
    validate_metadata(metadata)
    if pending and pending.get('sources') != [_digest(metadata_raw)]:
        raise ValueError('发布中断后审批记录已变化，请保留原件并人工核对，勿直接重批')
    if metadata['status'] != 'approved':
        raise ValueError('只有 approved 状态可以发布，请先批准草稿')
    body = source.read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    if not _approval_matches(metadata, digest):
        if pending:
            raise ValueError('发布中断后正文与审批记录不符，请保留原件并人工核对，勿直接重批')
        raise ValueError('正文已变化或审批摘要、时间无效，请核对草稿后用 approve 重新批准')
    findings = check_content(body.decode('utf-8'))
    if findings:
        raise ValueError('；'.join(findings))

    def publish_metadata(stamp):
        provenance = {'artifact_id': artifact_id, 'source_snapshot': metadata.get('source_snapshot', {}),
                      'generated_at': metadata.get('created_at'), 'published_at': stamp}
        return _metadata_bytes(dict(metadata, status='published', published_at=stamp,
                                    content_sha256=digest, provenance=provenance))

    ensure_dirs(project)
    _pair_commit('publish', [(target, None, lambda _: body), (target_meta, None, publish_metadata)],
                 [metadata_raw], pending)
    return target


def _artifact_paths(project: Path, artifact_id: str) -> tuple[Path, Path, str]:
    for directory in (PUBLISHED, STAGING, ARCHIVE):
        md, meta = artifact_pair(project, directory, artifact_id)
        if md.exists():
            return md, meta, directory
    raise ValueError(f"找不到交付物：{artifact_id}")


def _save_metadata(path: Path, metadata: dict[str, object]) -> None:
    _write_bytes(path, _metadata_bytes(metadata))


def approve_artifact(project: Path, artifact_id: str) -> Path:
    _pending_for(project, 'approve', artifact_id)
    artifact_pair(project, ARCHIVE, artifact_id, absent=True)
    md, meta_path, directory = _artifact_paths(project, artifact_id)
    if directory != STAGING:
        raise ValueError("只有 staging 草稿可以批准")
    previous = meta_path.read_bytes()
    metadata = _parse_metadata(previous, artifact_id)
    validate_metadata(metadata)
    if metadata.get('status') not in ('draft', 'approved'):
        raise ValueError('只有 draft 或需要重批的 approved 草稿可以批准')
    body = md.read_bytes()
    findings = check_content(body.decode('utf-8'))
    if findings:
        raise ValueError('；'.join(findings))
    digest = _digest(body)
    if metadata['status'] == 'approved' and _approval_matches(metadata, digest):
        return md
    metadata.update(status='approved', approved_at=now_iso(), approved_sha256=digest)
    artifact_pair(project, directory, artifact_id, required=True, writable=('.json',))
    _commit_file(meta_path, _metadata_bytes(metadata), previous)
    return md


def _published_metadata(project: Path, artifact_id: str):
    md, meta_path, directory = _artifact_paths(project, artifact_id)
    if directory != PUBLISHED:
        raise ValueError("该操作只适用于 published 目录中的交付物")
    metadata = read_artifact_metadata(meta_path, artifact_id)
    if metadata.get("status") != "published":
        raise ValueError("只有 published 状态可以执行该操作")
    return md, meta_path, metadata


def _transition_published(project: Path, artifact_id: str, status: str, **extra: object) -> Path:
    md, meta_path, metadata = _published_metadata(project, artifact_id)
    validate_publication(metadata, md.read_bytes(), lambda name: read_published_metadata(project, name))
    metadata.update({"status": status, **extra})
    raw = _metadata_bytes(metadata)
    artifact_pair(project, PUBLISHED, artifact_id, required=True, writable=(".json",))
    _write_bytes(meta_path, raw)
    return md


def supersede_artifact(project: Path, old_id: str, new_id: str) -> Path:
    if old_id == new_id:
        raise ValueError('新旧交付物不能相同')
    pending = _pending_for(project, 'supersede', old_id, new_id)
    old_md, old_meta = artifact_pair(project, PUBLISHED, old_id, required=True, writable=('.json',))
    new_md, new_meta = artifact_pair(project, PUBLISHED, new_id, required=True, writable=('.json',))
    if old_meta.samefile(new_meta):
        raise ValueError('新旧交付物不能相同')
    old_raw, new_raw = old_meta.read_bytes(), new_meta.read_bytes()
    old, new = _parse_metadata(old_raw, old_id), _parse_metadata(new_raw, new_id)
    bodies = [old_md.read_bytes(), new_md.read_bytes()]
    for metadata, body in zip((old, new), bodies):
        validate_published_digest(metadata, _digest(body))
    old_done = (pending and old.get('status') == 'superseded' and old.get('superseded_by') == new_id
                and old.get('superseded_at') == pending['time'])
    new_done = pending and new.get('supersedes') == old_id
    if ((not old_done and (old.get('status') != 'published' or 'superseded_by' in old or 'superseded_at' in old))
            or new.get('status') != 'published' or ('supersedes' in new and not new_done)):
        raise ValueError('只有 published 状态且替代关系未占用时可以执行该操作')

    old.update(status='superseded', superseded_by=new_id)
    new['supersedes'] = old_id

    def replace_old(stamp):
        return _metadata_bytes(dict(old, superseded_at=stamp))

    def replace_new(stamp):
        return _metadata_bytes(new)

    _pair_commit('supersede', [(old_meta, old_raw, replace_old), (new_meta, new_raw, replace_new)], bodies, pending,
                 check_links=lambda: _validate_supersede_chain(project, old, new))
    return old_md


def withdraw_artifact(project: Path, artifact_id: str) -> Path:
    _pending_for(project, 'withdraw', artifact_id)
    return _transition_published(project, artifact_id, "withdrawn", withdrawn_at=now_iso())


def archive_artifact(project: Path, artifact_id: str) -> Path:
    _pending_for(project, 'archive', artifact_id)
    md, meta_path, directory = _artifact_paths(project, artifact_id)
    if directory not in (PUBLISHED, STAGING):
        raise ValueError("交付物已经归档")
    metadata = read_artifact_metadata(meta_path, artifact_id)
    if metadata.get("status") not in {"published", "withdrawn", "superseded", "draft", "approved"}:
        raise ValueError("当前状态不允许归档")
    linked = directory == PUBLISHED and ('supersedes' in metadata or 'superseded_by' in metadata)
    if directory == PUBLISHED:
        validate_publication(metadata, md.read_bytes(), lambda name: read_published_metadata(project, name))
        if linked and metadata['status'] == 'published':
            raise ValueError('仍生效的替代版本不能直接归档，请先核对并撤回')
    metadata.update({"status": "archived", "archived_at": now_iso()})
    raw = _metadata_bytes(metadata)
    target, target_meta = artifact_pair(project, ARCHIVE, artifact_id, absent=True)
    artifact_pair(project, directory, artifact_id, required=True, writable=(".json",))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        if linked:
            # 已撤回或被替代的版本仍是发布链证据，独占归档副本，保留原配对。
            _commit_file(target, md.read_bytes())
            _commit_file(target_meta, raw)
            return target
        shutil.move(str(md), str(target))
        shutil.move(str(meta_path), str(target_meta))
        _write_bytes(target_meta, raw)
    except OSError as error:
        raise OSError("交付归档未全部完成，文件可能已部分移动；请保留现场核查") from error
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", default=".")
    sub = parser.add_subparsers(dest="command", required=True)
    generate = sub.add_parser("generate")
    generate.add_argument("artifact_id")
    generate.add_argument("artifact_type", choices=sorted(VALID_TYPES))
    generate.add_argument("--audience", required=True)
    generate.add_argument("--period", required=True)
    generate.add_argument("--content-file", required=True)
    publish = sub.add_parser("publish")
    publish.add_argument("artifact_id")
    approve = sub.add_parser("approve")
    approve.add_argument("artifact_id")
    supersede = sub.add_parser("supersede")
    supersede.add_argument("old_id")
    supersede.add_argument("new_id")
    withdraw = sub.add_parser("withdraw")
    withdraw.add_argument("artifact_id")
    archive = sub.add_parser("archive")
    archive.add_argument("artifact_id")
    args = parser.parse_args(argv)
    project = Path(args.project).resolve()
    try:
        if args.command == "generate":
            content = Path(args.content_file).read_text(encoding="utf-8")
            print(write_artifact(project, args.artifact_id, args.artifact_type, args.audience, args.period, content))
        elif args.command == "publish":
            print(publish_artifact(project, args.artifact_id))
        elif args.command == "approve":
            print(approve_artifact(project, args.artifact_id))
        elif args.command == "supersede":
            print(supersede_artifact(project, args.old_id, args.new_id))
        elif args.command == "withdraw":
            print(withdraw_artifact(project, args.artifact_id))
        else:
            print(archive_artifact(project, args.artifact_id))
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"错误：{error}", file=__import__("sys").stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
