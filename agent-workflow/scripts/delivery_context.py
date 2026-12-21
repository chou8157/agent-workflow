#!/usr/bin/env python3
"""生成、检查和发布独立的外部交付文档。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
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
    metadata = json.loads(path.read_text(encoding="utf-8"))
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
    if metadata["artifact_type"] not in VALID_TYPES:
        raise ValueError("不支持的交付物类型")
    if not str(metadata["audience"]).strip() or not str(metadata["period"]).strip():
        raise ValueError("交付物必须填写 audience 和 period")
    if published and metadata["status"] != "published":
        raise ValueError("发布目录中的交付物必须是 published 状态")
    if metadata["status"] not in VALID_STATUSES:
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


def write_artifact(project: Path, artifact_id: str, artifact_type: str, audience: str, period: str, content: str,
                   source_paths: list[Path] | None = None) -> Path:
    target, meta_path = artifact_pair(project, STAGING, artifact_id, writable=(".md", ".json"))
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


def publish_artifact(project: Path, artifact_id: str) -> Path:
    source, metadata_path = artifact_pair(project, STAGING, artifact_id, required=True)
    target, target_meta = artifact_pair(project, PUBLISHED, artifact_id, absent=True)
    metadata = read_artifact_metadata(metadata_path, artifact_id)
    validate_metadata(metadata)
    if metadata["status"] != "approved":
        raise ValueError("只有 approved 状态可以发布，请先批准草稿")
    content = source.read_text(encoding="utf-8")
    findings = check_content(content)
    if findings:
        raise ValueError("；".join(findings))
    metadata.update({"status": "published", "published_at": now_iso(), "content_sha256": sha256(source)})
    metadata["provenance"] = {"artifact_id": artifact_id, "source_snapshot": metadata.get("source_snapshot", {}), "generated_at": metadata.get("created_at"), "published_at": metadata["published_at"]}
    body, raw_metadata = content.encode("utf-8"), _metadata_bytes(metadata)
    artifact_pair(project, STAGING, artifact_id, required=True)
    artifact_pair(project, PUBLISHED, artifact_id, absent=True)
    ensure_dirs(project)
    _write_bytes(target, body, exclusive=True)
    _write_bytes(target_meta, raw_metadata, exclusive=True)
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
    md, meta_path, directory = _artifact_paths(project, artifact_id)
    if directory != STAGING:
        raise ValueError("只有 staging 草稿可以批准")
    metadata = read_artifact_metadata(meta_path, artifact_id)
    if metadata.get("status") != "draft":
        raise ValueError("只有 draft 状态可以批准")
    metadata.update({"status": "approved", "approved_at": now_iso()})
    raw = _metadata_bytes(metadata)
    artifact_pair(project, directory, artifact_id, required=True, writable=(".json",))
    _write_bytes(meta_path, raw)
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
    metadata.update({"status": status, **extra})
    raw = _metadata_bytes(metadata)
    artifact_pair(project, PUBLISHED, artifact_id, required=True, writable=(".json",))
    _write_bytes(meta_path, raw)
    return md


def supersede_artifact(project: Path, old_id: str, new_id: str) -> Path:
    if old_id == new_id:
        raise ValueError("新旧交付物不能相同")
    old_md, old_meta, old_data = _published_metadata(project, old_id)
    _, new_meta, new_data = _published_metadata(project, new_id)
    old_data.update(status="superseded", superseded_by=new_id, superseded_at=now_iso())
    new_data["supersedes"] = old_id
    old_raw, new_raw = _metadata_bytes(old_data), _metadata_bytes(new_data)
    for artifact_id in (old_id, new_id):
        artifact_pair(project, PUBLISHED, artifact_id, required=True, writable=(".json",))
    _write_bytes(old_meta, old_raw)
    _write_bytes(new_meta, new_raw)
    return old_md


def withdraw_artifact(project: Path, artifact_id: str) -> Path:
    return _transition_published(project, artifact_id, "withdrawn", withdrawn_at=now_iso())


def archive_artifact(project: Path, artifact_id: str) -> Path:
    md, meta_path, directory = _artifact_paths(project, artifact_id)
    if directory not in (PUBLISHED, STAGING):
        raise ValueError("交付物已经归档")
    metadata = read_artifact_metadata(meta_path, artifact_id)
    if metadata.get("status") not in {"published", "withdrawn", "superseded", "draft", "approved"}:
        raise ValueError("当前状态不允许归档")
    metadata.update({"status": "archived", "archived_at": now_iso()})
    raw = _metadata_bytes(metadata)
    target, target_meta = artifact_pair(project, ARCHIVE, artifact_id, absent=True)
    artifact_pair(project, directory, artifact_id, required=True, writable=(".json",))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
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
