from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent-workflow" / "scripts"))
import delivery_context
import check_workflow


def test_generate_and_publish_creates_independent_artifact(tmp_path: Path) -> None:
    content = "# 阶段报告\n\n本阶段完成状态模型验证。"
    draft = delivery_context.write_artifact(tmp_path, "report-20260914", "phase_report", "项目负责人", "2026-09-08/2026-09-14", content)

    delivery_context.approve_artifact(tmp_path, "report-20260914")
    published = delivery_context.publish_artifact(tmp_path, "report-20260914")

    assert draft.is_file()
    assert published.read_text(encoding="utf-8") == content + "\n"
    metadata = published.with_suffix(".json").read_text(encoding="utf-8")
    assert '"status": "published"' in metadata
    assert '"content_sha256"' in metadata
    assert '"source_snapshot"' in metadata
    assert '"approved_at"' in metadata


@pytest.mark.parametrize("content", [
    "可能的风险已消除，结论明确。", "另见 SW-203 说明", "另见 AW-20 说明",
    "按SW-203计划推进。", "按AW-20计划推进。", "按prefix_W-alpha计划推进。",
])
def test_bug03_normal_content_is_accepted_by_generation_and_check(tmp_path: Path, content: str) -> None:
    delivery_context.write_artifact(tmp_path, "report", "weekly", "负责人", "2026-W37", content)
    delivery_context.approve_artifact(tmp_path, "report")
    delivery_context.publish_artifact(tmp_path, "report")

    issues = check_workflow.check_project(tmp_path)
    assert not any(issue.code == "invalid_delivery_artifact" for issue in issues)


@pytest.mark.parametrize("content", [
    "按 W-alpha-1 计划推进。", "按 W-20261201-x 计划推进。",
    "按W-20261201-x计划推进。", "按W-alpha-1计划推进。", "内部 W-a事项已完成。",
    "計画W-20261201-x完了。", "작업W-20261201-x완료。",
    "[按W-20261201-x计划](https://example.invalid)",
])
def test_bug03_generation_rejects_internal_work_item_ids(tmp_path: Path, content: str) -> None:
    before = _phase3_snapshot(tmp_path)
    with pytest.raises(ValueError):
        delivery_context.write_artifact(
            tmp_path, "report", "weekly", "负责人", "2026-W37", content
        )
    assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize("content,invalid", [
    ("可能的风险已消除，结论明确。", False),
    ("另见 SW-203 说明", False),
    ("按SW-203计划推进。", False),
    ("按prefix_W-alpha计划推进。", False),
    ("按 W-alpha-1 计划推进。", True),
    ("按 W-20261201-x 计划推进。", True),
    ("按W-20261201-x计划推进。", True),
    ("按W-alpha-1计划推进。", True),
    ("内部 W-a事项已完成。", True),
    ("計画W-20261201-x完了。", True),
    ("작업W-20261201-x완료。", True),
    ("[按W-20261201-x计划](https://example.invalid)", True),
    ("详见 .agent-workflow/30-records/current-status.md", True),
    ("结论待确认", True),
    ("结果未验证", True),
    ("token=example", False),
])
def test_bug03_checker_common_rules_and_sensitive_compatibility(tmp_path, content, invalid):
    # 独立构造存量 published；哈希合法，避免哈希错误掩盖正文规则。
    root = tmp_path / ".agent-workflow/30-records/delivery/published"
    root.mkdir(parents=True)
    body = (content + "\n").encode("utf-8")
    (root / "report.md").write_bytes(body)
    metadata = {
        "artifact_id": "report", "artifact_type": "weekly", "audience": "负责人",
        "period": "2026-W37", "version": 1, "status": "published",
        "content_sha256": hashlib.sha256(body).hexdigest(),
    }
    (root / "report.json").write_text(json.dumps(metadata), encoding="utf-8")
    before = _phase3_snapshot(tmp_path)

    issues = check_workflow.check_project(tmp_path)

    findings = [issue for issue in issues if issue.code == "invalid_delivery_artifact"]
    assert bool(findings) == invalid
    if invalid:
        assert len(findings) == 1
        assert "正文包含内部路径或未确认判断" in findings[0].message
    assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize("content", [
    "按 W-alpha-1 计划推进。", "token=example",
    "按W-20261201-x计划推进。", "按W-alpha-1计划推进。", "内部 W-a事项已完成。",
    "計画W-20261201-x完了。", "작업W-20261201-x완료。",
    "[按W-20261201-x计划](https://example.invalid)",
])
def test_bug03_publish_rechecks_common_and_sensitive_rules(tmp_path, content):
    draft = _phase3_draft(tmp_path)
    delivery_context.approve_artifact(tmp_path, "report")
    draft.write_text(content, encoding="utf-8")
    before = _phase3_snapshot(tmp_path)

    with pytest.raises(ValueError):
        delivery_context.publish_artifact(tmp_path, "report")

    assert _phase3_snapshot(tmp_path) == before


def test_bug04_publish_requires_approval_and_preserves_draft(tmp_path: Path) -> None:
    delivery_context.write_artifact(tmp_path, "report", "weekly", "负责人", "2026-W37", "# 周报")
    before = _phase3_snapshot(tmp_path)

    with pytest.raises(ValueError, match="approved"):
        delivery_context.publish_artifact(tmp_path, "report")

    published_root = tmp_path / ".agent-workflow/30-records/delivery/published"
    assert not (published_root / "report.md").exists()
    assert not (published_root / "report.json").exists()
    staging_metadata = json.loads(
        (tmp_path / ".agent-workflow/30-records/delivery/staging/report.json").read_text(encoding="utf-8")
    )
    assert staging_metadata["status"] == "draft"
    assert "approved_at" not in staging_metadata
    assert _phase3_snapshot(tmp_path) == before


def test_bug04_publish_preserves_real_approval_time(tmp_path: Path, monkeypatch) -> None:
    draft = delivery_context.write_artifact(tmp_path, "report", "weekly", "负责人", "2026-W37", "# 周报")
    monkeypatch.setattr(delivery_context, "now_iso", lambda: "2026-12-10T10:00:00+08:00")
    delivery_context.approve_artifact(tmp_path, "report")
    approved_metadata = draft.with_suffix(".json").read_bytes()
    monkeypatch.setattr(delivery_context, "now_iso", lambda: "2026-12-11T11:00:00+08:00")

    published = delivery_context.publish_artifact(tmp_path, "report")

    metadata = json.loads(published.with_suffix(".json").read_text(encoding="utf-8"))
    assert metadata["approved_at"] == "2026-12-10T10:00:00+08:00"
    assert metadata["published_at"] == "2026-12-11T11:00:00+08:00"
    assert draft.with_suffix(".json").read_bytes() == approved_metadata


@pytest.mark.parametrize("status", ["review", "published", "superseded", "withdrawn", "archived"])
def test_bug04_publish_rejects_other_unapproved_states(tmp_path, status):
    draft = _phase3_draft(tmp_path)
    path = draft.with_suffix(".json")
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["status"] = status
    path.write_text(json.dumps(metadata), encoding="utf-8")
    before = _phase3_snapshot(tmp_path)

    with pytest.raises(ValueError, match="approved"):
        delivery_context.publish_artifact(tmp_path, "report")

    assert _phase3_snapshot(tmp_path) == before


def test_bug04_cli_requires_approve_before_publish(tmp_path):
    _phase3_draft(tmp_path)
    args = [sys.executable, "-B", str(Path(delivery_context.__file__)), str(tmp_path)]
    before = _phase3_snapshot(tmp_path)

    rejected = subprocess.run(args + ["publish", "report"], capture_output=True, text=True)
    assert rejected.returncode == 1 and "请先批准草稿" in rejected.stderr
    assert _phase3_snapshot(tmp_path) == before
    approved = subprocess.run(args + ["approve", "report"], capture_output=True, text=True)
    assert approved.returncode == 0, approved.stderr
    published = subprocess.run(args + ["publish", "report"], capture_output=True, text=True)
    assert published.returncode == 0, published.stderr
    assert Path(published.stdout.strip()).read_text(encoding="utf-8") == "# 正常正文\n"


@pytest.mark.parametrize("content", ["详见 .agent-workflow/30-records/current-status.md", "W-20260911-workflow-optimization 已完成", "待确认", "未验证", "token=abc"])
def test_delivery_rejects_internal_or_unconfirmed_content(tmp_path: Path, content: str) -> None:
    with pytest.raises(ValueError):
        delivery_context.write_artifact(tmp_path, "report", "weekly", "负责人", "2026-W37", content)


def test_published_artifact_cannot_be_overwritten(tmp_path: Path) -> None:
    delivery_context.write_artifact(tmp_path, "report", "weekly", "负责人", "2026-W37", "# 周报")
    delivery_context.approve_artifact(tmp_path, "report")
    delivery_context.publish_artifact(tmp_path, "report")
    delivery_context.write_artifact(tmp_path, "report", "weekly", "负责人", "2026-W37", "# 修订")
    with pytest.raises(ValueError, match="不可原地覆盖"):
        delivery_context.publish_artifact(tmp_path, "report")


def test_check_rejects_tampered_published_content_and_internal_id(tmp_path: Path) -> None:
    delivery_context.write_artifact(tmp_path, "report", "weekly", "负责人", "2026-W37", "# 周报")
    delivery_context.approve_artifact(tmp_path, "report")
    delivery_context.publish_artifact(tmp_path, "report")
    published = tmp_path / ".agent-workflow/30-records/delivery/published/report.md"
    published.write_text("# 周报\nW-secret leaked\n", encoding="utf-8")
    issues = check_workflow.check_project(tmp_path)
    assert any(issue.code == "invalid_delivery_artifact" for issue in issues)


def test_delivery_lifecycle_and_provenance(tmp_path: Path) -> None:
    source = tmp_path / "source.md"
    source.write_text("已确认事实\n", encoding="utf-8")
    delivery_context.write_artifact(tmp_path, "v1", "weekly", "负责人", "2026-W37", "# 周报", [source])
    delivery_context.approve_artifact(tmp_path, "v1")
    delivery_context.publish_artifact(tmp_path, "v1")
    delivery_context.write_artifact(tmp_path, "v2", "weekly", "负责人", "2026-W38", "# 新周报")
    delivery_context.approve_artifact(tmp_path, "v2")
    delivery_context.publish_artifact(tmp_path, "v2")
    delivery_context.supersede_artifact(tmp_path, "v1", "v2")
    old_meta = (tmp_path / ".agent-workflow/30-records/delivery/published/v1.json").read_text(encoding="utf-8")
    new_meta = (tmp_path / ".agent-workflow/30-records/delivery/published/v2.json").read_text(encoding="utf-8")
    assert '"status": "superseded"' in old_meta
    assert '"supersedes": "v1"' in new_meta
    assert '"sources"' in old_meta
    delivery_context.withdraw_artifact(tmp_path, "v2")
    archived = delivery_context.archive_artifact(tmp_path, "v2")
    assert archived.is_file()
    assert '"status": "archived"' in archived.with_suffix(".json").read_text(encoding="utf-8")


# 第三阶段：期望结果独立列出，不使用产品校验函数构造正确答案。
import hashlib
import json
import os
import stat
import subprocess


def _phase3_snapshot(root):
    result = {}
    for path in sorted(root.rglob('*')):
        info = path.lstat()
        kind = stat.S_IFMT(info.st_mode)
        value = os.readlink(str(path)) if path.is_symlink() else (
            hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None)
        result[str(path.relative_to(root))] = (kind, value, info.st_ino, info.st_nlink)
    return result


def _phase3_draft(project, name='report', content='# 正常正文'):
    return delivery_context.write_artifact(project, name, 'weekly', '负责人', '2026-W49', content)


def _phase3_call(project, operation, name):
    if operation == 'generate':
        return _phase3_draft(project, name, '# 更新正文')
    if operation == 'supersede-old':
        return delivery_context.supersede_artifact(project, name, 'replacement')
    if operation == 'supersede-new':
        return delivery_context.supersede_artifact(project, 'report', name)
    return getattr(delivery_context, operation + '_artifact')(project, name)


@pytest.mark.parametrize('name', ['中文周报', '报告 v1.2', '报告-', r'报告\正文', '  报告  '])
def test_phase3_normal_names_and_full_lifecycle(tmp_path, name):
    project = tmp_path / 'project'; project.mkdir()
    alias = tmp_path / 'project-alias'; alias.symlink_to(project, target_is_directory=True)
    draft = _phase3_draft(alias, name)
    _phase3_draft(alias, name, '# 新正文\n\n')
    assert draft.read_bytes() == '# 新正文\n'.encode()
    delivery_context.approve_artifact(alias, name)
    published = delivery_context.publish_artifact(alias, name)
    assert json.loads(published.with_suffix('.json').read_text())['status'] == 'published'
    _phase3_draft(alias, name, '# 独立新草稿')
    assert published.read_bytes() == '# 新正文\n'.encode()
    _phase3_draft(alias, 'replacement')
    delivery_context.approve_artifact(alias, 'replacement')
    delivery_context.publish_artifact(alias, 'replacement')
    delivery_context.supersede_artifact(alias, name, 'replacement')
    delivery_context.withdraw_artifact(alias, 'replacement')
    target = delivery_context.archive_artifact(alias, name)
    assert json.loads(target.with_suffix('.json').read_text())['status'] == 'archived'


@pytest.mark.parametrize('operation', ['generate', 'approve', 'publish', 'withdraw', 'archive', 'supersede-old', 'supersede-new'])
@pytest.mark.parametrize('name', ['', ' ', '.', '..', '../escape', 'absolute', 'README', 'readme', 'bad\x00name'])
def test_phase3_invalid_names_rejected_without_writes(tmp_path, operation, name):
    project = tmp_path / 'project'; project.mkdir()
    for ident in ['report', 'replacement']:
        _phase3_draft(project, ident)
        delivery_context.approve_artifact(project, ident)
        delivery_context.publish_artifact(project, ident)
    (tmp_path / 'sentinel').write_bytes(b'outside')
    if name == 'absolute': name = str(tmp_path / 'outside')
    before = _phase3_snapshot(tmp_path)
    with pytest.raises(ValueError): _phase3_call(project, operation, name)
    assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize('operation', ['generate', 'approve', 'publish', 'withdraw', 'archive', 'supersede-old', 'supersede-new'])
@pytest.mark.parametrize('kind', ['md-link', 'json-link', 'dangling', 'hardlink', 'directory', 'parent-link'])
def test_phase3_alias_and_type_conflicts_are_read_only(tmp_path, operation, kind):
    project = tmp_path / 'project'; project.mkdir()
    for ident in ['report', 'replacement']:
        _phase3_draft(project, ident)
        if operation not in ['generate', 'approve']:
            delivery_context.approve_artifact(project, ident)
        if operation not in ['generate', 'approve', 'publish']:
            delivery_context.publish_artifact(project, ident)
    name = 'replacement' if operation == 'supersede-new' else 'report'
    directory = 'staging' if operation in ['generate', 'approve', 'publish'] else 'published'
    base = project / '.agent-workflow/30-records/delivery' / directory
    target = base / (name + ('.md' if kind == 'md-link' else '.json'))
    external = tmp_path / 'external'
    if kind == 'parent-link':
        base.rename(external); base.symlink_to(external, target_is_directory=True)
    elif kind == 'hardlink':
        os.link(str(target), str(external))
    elif kind == 'directory':
        target.unlink(); target.mkdir()
    else:
        raw = target.read_bytes(); target.unlink()
        if kind != 'dangling': external.write_bytes(raw)
        target.symlink_to(external)
    before = _phase3_snapshot(tmp_path)
    if kind == 'hardlink' and operation == 'publish':
        # 发布只读取草稿，源元数据硬链接并非改写目标，保留该旧用途。
        _phase3_call(project, operation, name)
        assert external.read_bytes() == target.read_bytes()
    else:
        with pytest.raises(ValueError): _phase3_call(project, operation, name)
        assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize('operation', ['publish', 'archive'])
@pytest.mark.parametrize('suffix', ['.md', '.json'])
def test_phase3_destination_pair_collision_preserves_everything(tmp_path, operation, suffix):
    _phase3_draft(tmp_path)
    if operation == 'publish':
        delivery_context.approve_artifact(tmp_path, 'report')
    directory = 'published' if operation == 'publish' else 'archive'
    (tmp_path / '.agent-workflow/30-records/delivery' / directory / ('report' + suffix)).write_bytes(b'sentinel')
    before = _phase3_snapshot(tmp_path)
    with pytest.raises(ValueError): _phase3_call(tmp_path, operation, 'report')
    assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize('operation', ['generate', 'approve', 'publish', 'archive', 'supersede-new'])
@pytest.mark.parametrize('damage', ['missing-md', 'missing-json', 'invalid-json', 'wrong-id', 'nonobject'])
def test_phase3_incomplete_or_unknown_identity_preserved(tmp_path, operation, damage):
    _phase3_draft(tmp_path)
    name = 'replacement' if operation == 'supersede-new' else 'report'
    if operation == 'supersede-new':
        delivery_context.approve_artifact(tmp_path, 'report')
        delivery_context.publish_artifact(tmp_path, 'report'); _phase3_draft(tmp_path, name)
        delivery_context.approve_artifact(tmp_path, name)
        md = delivery_context.publish_artifact(tmp_path, name)
    else: md = tmp_path / '.agent-workflow/30-records/delivery/staging/report.md'
    if operation == 'publish':
        delivery_context.approve_artifact(tmp_path, 'report')
    meta = md.with_suffix('.json')
    if damage == 'missing-md': md.unlink()
    elif damage == 'missing-json': meta.unlink()
    elif damage == 'invalid-json': meta.write_text('{')
    elif damage == 'nonobject': meta.write_text('[]')
    else:
        data = json.loads(meta.read_text()); data['artifact_id'] = 'someone-else'; meta.write_text(json.dumps(data))
    before = _phase3_snapshot(tmp_path)
    with pytest.raises(ValueError): _phase3_call(tmp_path, operation, name)
    assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize('regenerate', [False, True])
@pytest.mark.parametrize('problem', ['missing', 'directory', 'unreadable', 'hash-error', 'serialization'])
def test_phase3_source_or_preparation_failure_has_no_writes(tmp_path, monkeypatch, regenerate, problem):
    project = tmp_path / 'project'
    if regenerate: _phase3_draft(project)
    source = tmp_path / 'source'; source.write_bytes(b'original evidence')
    second = tmp_path / 'second'
    if problem == 'directory': second.mkdir()
    elif problem != 'missing': second.write_bytes(b'second evidence')
    original_read = Path.read_bytes
    original_hash = delivery_context.sha256
    before = _phase3_snapshot(tmp_path)
    if problem == 'unreadable':
        def read(path):
            if path == second: raise PermissionError('模拟来源不可读')
            return original_read(path)
        monkeypatch.setattr(Path, 'read_bytes', read)
    if problem == 'hash-error':
        def digest(path):
            if path == second: raise OSError('模拟哈希读取失败')
            return original_hash(path)
        monkeypatch.setattr(delivery_context, 'sha256', digest)
    with pytest.raises((ValueError, OSError, TypeError)):
        delivery_context.write_artifact(project, 'report', 'weekly', {'cannot-serialize'} if problem == 'serialization' else '负责人',
                                        '2026-W49', '# 新正文', [source, second])
    monkeypatch.undo()
    assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize('suffix', ['.md', '.json'])
@pytest.mark.parametrize('alias', ['direct', 'symlink', 'hardlink'])
def test_phase3_explicit_source_cannot_be_an_output(tmp_path, suffix, alias):
    md = _phase3_draft(tmp_path / 'project'); source = md.with_suffix(suffix)
    if alias != 'direct':
        other = tmp_path / 'alias'
        if alias == 'symlink': other.symlink_to(source)
        else: os.link(str(source), str(other))
        source = other
    before = _phase3_snapshot(tmp_path)
    with pytest.raises(ValueError):
        delivery_context.write_artifact(tmp_path / 'project', 'report', 'weekly', '负责人', '2026-W49', '# 更新', [source])
    assert _phase3_snapshot(tmp_path) == before


def test_phase3_normal_source_order_and_output_byte_hash(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / 'external'; source.write_bytes(b'evidence\x00bytes')
    link = tmp_path / 'link'; link.symlink_to(source)
    md = delivery_context.write_artifact(tmp_path / 'new-project', 'report', 'weekly', '负责人', '2026-W49', '# 正文\n\n ', [Path('link'), source])
    assert md.read_bytes() == '# 正文\n'.encode()
    snapshot = json.loads(md.with_suffix('.json').read_text())['source_snapshot']
    assert snapshot['content_sha256'] == hashlib.sha256('# 正文\n'.encode()).hexdigest()
    assert [(s['path'], s['sha256']) for s in snapshot['sources']] == [(str(source), hashlib.sha256(b'evidence\x00bytes').hexdigest())] * 2
    assert source.read_bytes() == b'evidence\x00bytes'


@pytest.mark.parametrize('problem', ['identity', 'replacement-path', 'reserved', 'reserved-dangling', 'symlink', 'directory-link'])
def test_phase3_checker_uses_safe_identity_and_paths(tmp_path, problem):
    md = _phase3_draft(tmp_path, 'report')
    delivery_context.approve_artifact(tmp_path, 'report')
    published = delivery_context.publish_artifact(tmp_path, 'report')
    meta = published.with_suffix('.json'); data = json.loads(meta.read_text())
    if problem == 'identity': data['artifact_id'] = 'other'; meta.write_text(json.dumps(data))
    elif problem == 'replacement-path':
        data.update(status='superseded', superseded_by='../staging/report'); meta.write_text(json.dumps(data))
    elif problem == 'reserved':
        published.rename(published.with_name('README.md')); meta.rename(meta.with_name('README.json'))
    elif problem == 'reserved-dangling':
        (published.parent / 'README.json').symlink_to(tmp_path / 'missing.json')
    elif problem == 'symlink':
        published.unlink(); published.symlink_to(md)
    else:
        external = tmp_path / 'external'; published.parent.rename(external)
        published.parent.symlink_to(external, target_is_directory=True)
    before = _phase3_snapshot(tmp_path)
    issues = check_workflow.check_project(tmp_path)
    assert any(x.code == 'invalid_delivery_artifact' for x in issues)
    assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize('operation', ['generate', 'approve', 'publish', 'supersede', 'withdraw', 'archive'])
def test_phase3_cli_rejects_paths_without_writes(tmp_path, operation):
    project = tmp_path / 'project'; project.mkdir()
    content = tmp_path / 'content'; content.write_text('# 正文')
    args = [sys.executable, '-B', str(Path(delivery_context.__file__)), str(project), operation, '../escape']
    if operation == 'generate': args += ['weekly', '--audience', '负责人', '--period', '2026-W49', '--content-file', str(content)]
    if operation == 'supersede': args += ['replacement']
    before = _phase3_snapshot(tmp_path)
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 1
    assert '错误' in result.stderr
    assert _phase3_snapshot(tmp_path) == before


@pytest.mark.parametrize('component', ['.agent-workflow', '.agent-workflow/30-records', '.agent-workflow/30-records/delivery'])
@pytest.mark.parametrize('kind', ['symlink', 'file'])
def test_phase3_entire_delivery_directory_chain_precedes_writes(tmp_path, component, kind):
    project = tmp_path / 'project'; project.mkdir()
    target = project / component; target.parent.mkdir(parents=True, exist_ok=True)
    if kind == 'symlink':
        external = tmp_path / 'outside'; external.mkdir()
        target.symlink_to(external, target_is_directory=True)
    else: target.write_bytes(b'sentinel')
    before = _phase3_snapshot(tmp_path)
    with pytest.raises(ValueError): _phase3_draft(project)
    assert _phase3_snapshot(tmp_path) == before


def test_phase3_checker_does_not_read_unsafe_replacement(tmp_path, monkeypatch):
    _phase3_draft(tmp_path)
    delivery_context.approve_artifact(tmp_path, 'report')
    md = delivery_context.publish_artifact(tmp_path, 'report')
    meta = md.with_suffix('.json'); data = json.loads(meta.read_text())
    data.update(status='superseded', superseded_by='../../outside')
    meta.write_text(json.dumps(data))
    original = Path.is_file
    def reject_probe(path):
        if 'outside' in str(path): pytest.fail('检查器不应沿危险引用探测来源')
        return original(path)
    monkeypatch.setattr(Path, 'is_file', reject_probe)
    assert any(x.code == 'invalid_delivery_artifact' for x in check_workflow.check_project(tmp_path))


def test_phase3_archive_can_move_readonly_body_hardlink(tmp_path):
    md = _phase3_draft(tmp_path / 'project')
    alias = tmp_path / 'body-alias'; os.link(str(md), str(alias))
    before = alias.read_bytes()
    archived = delivery_context.archive_artifact(tmp_path / 'project', 'report')
    assert alias.read_bytes() == before == archived.read_bytes()
    assert alias.samefile(archived)
