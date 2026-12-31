from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent-workflow" / "scripts"))
import delivery_context
import check_workflow
import scaffold_workflow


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


@pytest.mark.parametrize('mode', ['edit', 'legacy', 'crlf'])
def test_approval_bytes_and_explicit_reapproval(tmp_path, mode):
    draft = _phase3_draft(tmp_path)
    if mode == 'crlf':
        draft.write_bytes(b'original\r\n')
    delivery_context.approve_artifact(tmp_path, 'report')
    meta = draft.with_suffix('.json')
    if mode == 'edit':
        draft.write_bytes(b'new report\n')
    if mode == 'legacy':
        data = json.loads(meta.read_text())
        data.pop('approved_sha256', None)
        meta.write_text(json.dumps(data))
    if mode != 'crlf':
        before = _phase3_snapshot(tmp_path)
        with pytest.raises(ValueError, match='重新批准'):
            delivery_context.publish_artifact(tmp_path, 'report')
        assert before == _phase3_snapshot(tmp_path)
        delivery_context.approve_artifact(tmp_path, 'report')
    target = delivery_context.publish_artifact(tmp_path, 'report')
    assert target.read_bytes() == draft.read_bytes()
    data = json.loads(target.with_suffix('.json').read_text())
    assert data['approved_sha256'] == data['content_sha256'] == hashlib.sha256(target.read_bytes()).hexdigest()


@pytest.mark.parametrize('action', ['approve', 'publish'])
def test_delivery_file_limit_retry(tmp_path, action):
    pytest.importorskip('resource')
    draft = _phase3_draft(tmp_path)
    if action == 'publish':
        delivery_context.approve_artifact(tmp_path, 'report')
    before = draft.with_suffix('.json').read_bytes()
    run = subprocess.run([sys.executable, '-B', '-c',
        'import resource,runpy,sys;resource.setrlimit(resource.RLIMIT_FSIZE,(128,128));'
        'sys.argv.pop(0);runpy.run_path(sys.argv[0],run_name="__main__")',
        delivery_context.__file__, str(tmp_path), action, 'report'], capture_output=True)
    assert run.returncode != 0 and draft.with_suffix('.json').read_bytes() == before
    assert _phase3_call(tmp_path, action, 'report').is_file()


@pytest.mark.parametrize('operation', ['publish', 'supersede'])
@pytest.mark.parametrize('modify', [False, True])
def test_interrupted_pair_rechecks_user_bytes(tmp_path, monkeypatch, operation, modify):
    d = delivery_context
    for key in (['report'] if operation == 'publish' else ['report', 'next']):
        _phase3_draft(tmp_path, key)
        d.approve_artifact(tmp_path, key)
        if operation == 'supersede':
            d.publish_artifact(tmp_path, key)
    def execute():
        return (d.publish_artifact(tmp_path, 'report') if operation == 'publish'
                else d.supersede_artifact(tmp_path, 'report', 'next'))
    root = d.delivery_root(tmp_path) / 'published'
    target = root / ('report.json' if operation == 'publish' else 'next.json')
    writer_name = '_commit_file' if hasattr(d, '_commit_file') else '_write_bytes'
    real = getattr(d, writer_name)
    def fail(path, *args, **kwargs):
        if path == target:
            raise OSError('磁盘满')
        return real(path, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(d, writer_name, fail)
        with pytest.raises(OSError):
            execute()
    if modify:
        changed = root / ('report.md' if operation == 'publish' else 'next.json')
        changed.write_bytes(changed.read_bytes() + b' ')
        before = _phase3_snapshot(tmp_path)
        with pytest.raises(ValueError):
            execute()
        assert before == _phase3_snapshot(tmp_path)
    else:
        execute()
        data = json.loads((root / 'report.json').read_text())
        if operation == 'publish':
            assert data['content_sha256'] == hashlib.sha256((root / 'report.md').read_bytes()).hexdigest()
        else:
            assert data['superseded_by'] == 'next' and json.loads(target.read_text())['supersedes'] == 'report'


@pytest.mark.parametrize('operation', ['publish', 'supersede'])
def test_first_pair_write_interruption_is_visible_and_recoverable(tmp_path, monkeypatch, operation):
    d = delivery_context
    for key in ['report', 'replacement']:
        _phase3_draft(tmp_path, key)
        d.approve_artifact(tmp_path, key)
        if operation == 'supersede':
            d.publish_artifact(tmp_path, key)
    real = d._commit_file
    def fail_first(path, *args, **kwargs):
        if path.stem == 'report':
            raise OSError('首次写入失败')
        return real(path, *args, **kwargs)
    call = 'publish' if operation == 'publish' else 'supersede-old'
    with monkeypatch.context() as patch:
        patch.setattr(d, '_commit_file', fail_first)
        with pytest.raises(OSError):
            _phase3_call(tmp_path, call, 'report')
    assert any(i.code == 'delivery_pending' for i in check_workflow.check_project(tmp_path))
    assert _phase3_call(tmp_path, call, 'report').is_file()
    assert all(i.code != 'delivery_pending' for i in check_workflow.check_project(tmp_path))


# V08：在真实 CLI 子进程的文件操作边界强制终止，不依赖 Python 异常清理。
def _v08_cli(project, *args, exit_code=0, stop_before=None, limit=None):
    cmd = [sys.executable, '-B']
    if stop_before or limit:
        pytest.importorskip('resource')
        cmd += ['-c', '''
import os, resource, runpy, signal, sys
_, stop, limit, *sys.argv = sys.argv
if limit:
    resource.setrlimit(resource.RLIMIT_FSIZE, (int(limit), int(limit)))
def interrupt(event, args):
    if event in ('os.link', 'os.rename') and os.path.basename(args[1]) == stop:
        os.kill(os.getpid(), signal.SIGKILL)
    if event == 'os.remove' and stop == 'receipt' and os.path.basename(args[0]).startswith('.pending-'):
        os.kill(os.getpid(), signal.SIGKILL)
    if event == 'os.remove' and stop.startswith('cleanup:') and os.path.basename(args[0]).startswith('.delivery-'):
        directory = os.path.dirname(args[0])
        for name in os.listdir(directory):
            target = 'receipt' if name.startswith('.pending-') else name
            if target == stop.split(':')[1] and os.path.samefile(args[0], os.path.join(directory, name)):
                os.kill(os.getpid(), signal.SIGKILL)
if stop:
    sys.addaudithook(interrupt)
runpy.run_path(sys.argv[0], run_name='__main__')
''', stop_before or '', str(limit or '')]
    run = subprocess.run(cmd + [delivery_context.__file__, str(project), *args], capture_output=True, text=True)
    assert run.returncode == exit_code, (args, run.stdout, run.stderr)
    if exit_code:
        assert not run.stdout and 'Traceback' not in run.stderr
    return run


def _v08_reject(project, *args):
    before = _phase3_snapshot(project)
    run = _v08_cli(project, *args, exit_code=1)
    assert before == _phase3_snapshot(project)
    return run.stderr


@pytest.mark.parametrize('stop', ['a.json', 'b.json', 'receipt'])
def test_v08_cli_supersede_reserves_both_ends_until_receipt_removed(tmp_path, stop):
    for key in 'abc':
        _phase3_draft(tmp_path, key)
        delivery_context.approve_artifact(tmp_path, key)
        delivery_context.publish_artifact(tmp_path, key)
    root = delivery_context.delivery_root(tmp_path) / 'published'
    _v08_cli(tmp_path, 'supersede', 'a', 'b', stop_before=stop, exit_code=-9)
    assert len(list(root.glob('.pending-*'))) == 1
    for command in [('supersede', 'c', 'b'), ('supersede', 'b', 'c'), ('supersede', 'a', 'c'),
                    ('supersede', 'b', 'a'), ('withdraw', 'b'), ('archive', 'a'), ('archive', 'b')]:
        _v08_reject(tmp_path, *command)
    _v08_cli(tmp_path, 'withdraw', 'c')  # 不涉及任何一端
    original = (root / 'a.json').stat().st_ino
    _v08_cli(tmp_path, 'supersede', 'a', 'b')
    if stop != 'a.json':
        assert original == (root / 'a.json').stat().st_ino
    assert json.loads((root / 'a.json').read_bytes())['superseded_by'] == 'b'
    assert json.loads((root / 'b.json').read_bytes())['supersedes'] == 'a'
    assert not list(root.glob('.pending-*'))


@pytest.fixture
def published_abc(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    scaffold_workflow.scaffold_project(tmp_path, capabilities=['delivery'])
    for key in 'abc':
        _phase3_draft(tmp_path, key, '# 合成报告 ' + key)
        delivery_context.approve_artifact(tmp_path, key)
        delivery_context.publish_artifact(tmp_path, key)
    return tmp_path / '.agent-workflow/30-records/delivery/published'


@pytest.mark.parametrize('restored,old,new', [
    ('b', 'c', 'b'), ('b', 'b', 'c'),  # 只剩 A 声明后继 B
    ('a', 'a', 'c'), ('a', 'c', 'a'),  # 只剩 B 声明前身 A
    ('a', 'b', 'c'),                   # B 仍带有无法核实的前身
])
def test_bug25_first_write_refuses_one_sided_history(tmp_path, published_abc, restored, old, new):
    path = published_abc / (restored + '.json')
    original = path.read_bytes()
    _v08_cli(tmp_path, 'supersede', 'a', 'b')
    assert not check_workflow.check_project(tmp_path)
    path.write_bytes(original)
    assert {i.code for i in check_workflow.check_project(tmp_path)} == {'invalid_delivery_artifact'}

    _v08_reject(tmp_path, 'supersede', old, new)
    assert not list(published_abc.glob('.pending-*'))


@pytest.mark.parametrize('stop,written', [
    ('cleanup:receipt', ''), ('b.json', ''), ('c.json', 'b'), ('receipt', 'bc'),
])
def test_bug25_resume_preserves_conflict_then_completes_chain(tmp_path, published_abc, monkeypatch, stop, written):
    root = published_abc
    a, b, c = [root / (key + '.json') for key in 'abc']
    original = a.read_bytes()
    _v08_cli(tmp_path, 'supersede', 'a', 'b')
    linked = a.read_bytes()
    _v08_cli(tmp_path, 'supersede', 'b', 'c', stop_before=stop, exit_code=-9)
    receipt, = root.glob('.pending-*')
    completed = {key: (root / (key + '.json')).stat().st_ino for key in written}

    # 另一端只还原 A。拒绝续办时逐文件比对内容、inode 和链接数，包含回执及临时名。
    a.write_bytes(original)
    home = tmp_path / '另一端'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    _v08_reject(tmp_path, 'supersede', 'b', 'c')
    assert receipt.exists()
    assert {i.code for i in check_workflow.check_project(tmp_path)} == {
        'invalid_delivery_artifact', 'delivery_pending'}

    a.write_bytes(linked)
    _v08_cli(tmp_path, 'supersede', 'b', 'c')
    assert not receipt.exists()
    for key, inode in completed.items():
        assert (root / (key + '.json')).stat().st_ino == inode
    assert json.loads(a.read_bytes())['superseded_by'] == 'b'
    middle = json.loads(b.read_bytes())
    assert (middle['supersedes'], middle['status'], middle['superseded_by']) == ('a', 'superseded', 'c')
    assert json.loads(c.read_bytes())['supersedes'] == 'b'
    assert not check_workflow.check_project(tmp_path)


@pytest.mark.parametrize('claim', [{'status': 'superseded', 'superseded_by': 'c'}, {'supersedes': 'b'}])
def test_bug25_resume_refuses_new_external_claim(tmp_path, published_abc, claim):
    _v08_cli(tmp_path, 'supersede', 'b', 'c', stop_before='c.json', exit_code=-9)
    a = published_abc / 'a.json'
    a.write_text(json.dumps(dict(json.loads(a.read_bytes()), **claim)))
    _v08_reject(tmp_path, 'supersede', 'b', 'c')


def test_bug25_changed_neighbor_before_receipt_removal(tmp_path, published_abc, monkeypatch):
    a = published_abc / 'a.json'
    original = a.read_bytes()
    _v08_cli(tmp_path, 'supersede', 'a', 'b')
    commit = delivery_context._commit_file

    def restore_neighbor(path, *args, **kwargs):
        commit(path, *args, **kwargs)
        if path.name == 'c.json':
            a.write_bytes(original)

    monkeypatch.setattr(delivery_context, '_commit_file', restore_neighbor)
    with pytest.raises(ValueError, match='替代'):
        delivery_context.supersede_artifact(tmp_path, 'b', 'c')
    assert a.read_bytes() == original
    assert len(list(published_abc.glob('.pending-*'))) == 1
    _v08_reject(tmp_path, 'supersede', 'b', 'c')


@pytest.mark.parametrize('stop', ['d.md', 'd.json', 'receipt'])
def test_v08_cli_publish_protects_staging_and_published_during_recovery(tmp_path, stop):
    draft = _phase3_draft(tmp_path, 'd')
    _v08_cli(tmp_path, 'approve', 'd')
    root = delivery_context.delivery_root(tmp_path) / 'published'
    _v08_cli(tmp_path, 'publish', 'd', stop_before=stop, exit_code=-9)
    original = draft.read_bytes()
    draft.write_bytes(b'manual edits\r\n')
    _v08_reject(tmp_path, 'publish', 'd')
    _v08_reject(tmp_path, 'approve', 'd')
    _v08_reject(tmp_path, 'generate', 'd', 'weekly', '--audience', '客户', '--period', '12月',
                '--content-file', str(draft))
    _v08_reject(tmp_path, 'archive', 'd')
    if stop == 'receipt':
        _v08_reject(tmp_path, 'withdraw', 'd')
    draft.write_bytes(original)
    _v08_cli(tmp_path, 'publish', 'd')
    assert not list(root.glob('.pending-*'))
    assert (root / 'd.md').read_bytes() == original
    _v08_reject(tmp_path, 'publish', 'd')


def test_v08_cli_short_write_after_body_keeps_unpublished_and_published(tmp_path):
    draft = _phase3_draft(tmp_path, 'd')
    root = delivery_context.delivery_root(tmp_path) / 'published'
    _phase3_draft(tmp_path, 'other')
    delivery_context.approve_artifact(tmp_path, 'other')
    delivery_context.publish_artifact(tmp_path, 'other')
    other = [(p, p.read_bytes(), p.stat().st_ino) for p in root.glob('other.*')]
    _v08_cli(tmp_path, 'approve', 'd')
    approved = draft.with_suffix('.json').read_bytes()
    draft.write_bytes(b'revised\r\n')
    _v08_reject(tmp_path, 'publish', 'd')
    _v08_cli(tmp_path, 'approve', 'd', limit=128, exit_code=1)
    assert draft.with_suffix('.json').read_bytes() == approved
    _v08_cli(tmp_path, 'approve', 'd')
    _v08_cli(tmp_path, 'publish', 'd', limit=500, exit_code=1)
    assert (root / 'd.md').read_bytes() == b'revised\r\n' and not (root / 'd.json').exists()
    inode = (root / 'd.md').stat().st_ino
    (root / 'd.json').write_text('手动补写', encoding='utf-8')
    _v08_reject(tmp_path, 'publish', 'd')
    (root / 'd.json').unlink()  # 仅撤销本测试注入的冲突
    _v08_cli(tmp_path, 'publish', 'd')
    assert (root / 'd.md').stat().st_ino == inode
    assert all((p.read_bytes(), p.stat().st_ino) == (raw, ino) for p, raw, ino in other)
    result = json.loads((root / 'd.json').read_bytes())
    assert result['approved_sha256'] == result['content_sha256'] == hashlib.sha256(b'revised\r\n').hexdigest()


@pytest.mark.parametrize('bad_time', [True, '  ', '2026-02-30T00:00:00+08:00', {'time': 1}])
def test_v08_cli_invalid_approval_time_requires_explicit_reapproval(tmp_path, bad_time):
    draft = _phase3_draft(tmp_path)
    delivery_context.approve_artifact(tmp_path, 'report')
    meta = draft.with_suffix('.json')
    meta.write_text(json.dumps(dict(json.loads(meta.read_bytes()), approved_at=bad_time)))
    assert '重新批准' in _v08_reject(tmp_path, 'publish', 'report')
    _v08_cli(tmp_path, 'approve', 'report')
    assert json.loads(meta.read_bytes())['approved_at'] != bad_time
    _v08_cli(tmp_path, 'publish', 'report')


@pytest.mark.parametrize('body', [b'token=example', b'W-123', b'\xff'])
def test_v08_cli_invalid_content_cannot_receive_approval(tmp_path, body):
    draft = _phase3_draft(tmp_path)
    draft.write_bytes(body)
    _v08_reject(tmp_path, 'approve', 'report')


@pytest.mark.parametrize('damage', ['body', 'approval'])
def test_v08_supersede_rejects_inconsistent_published_artifacts(tmp_path, damage):
    for key in 'ab':
        _phase3_draft(tmp_path, key)
        delivery_context.approve_artifact(tmp_path, key)
        delivery_context.publish_artifact(tmp_path, key)
    root = delivery_context.delivery_root(tmp_path) / 'published'
    if damage == 'body':
        (root / 'b.md').write_bytes(b'changed')
    else:
        meta = root / 'a.json'
        meta.write_text(json.dumps(dict(json.loads(meta.read_bytes()), approved_sha256='0' * 64)))
    _v08_reject(tmp_path, 'supersede', 'a', 'b')
    assert any(i.code == 'invalid_delivery_artifact' for i in check_workflow.check_project(tmp_path))


def _interrupt_link(project, stop):
    draft = _phase3_draft(project, 'report')
    delivery_context.approve_artifact(project, 'report')
    _v08_cli(project, 'publish', 'report', stop_before='cleanup:' + stop, exit_code=-9)
    root = delivery_context.delivery_root(project) / 'published'
    receipt, = root.glob('.pending-*')
    temp, = root.glob('.delivery-*')
    target = receipt if stop == 'receipt' else root / stop
    assert target.samefile(temp) and target.stat().st_nlink == 2
    return draft, receipt, temp, target


@pytest.mark.parametrize('stop', ['receipt', 'report.md', 'report.json'])
def test_v08_cli_recovers_only_own_interrupted_link(tmp_path, stop):
    draft, receipt, temp, target = _interrupt_link(tmp_path, stop)
    inode = target.stat().st_ino
    before = _phase3_snapshot(tmp_path)
    assert any(i.code == 'delivery_pending' for i in check_workflow.check_project(tmp_path))
    assert _phase3_snapshot(tmp_path) == before
    _v08_cli(tmp_path, 'publish', 'report')
    assert not temp.exists() and not receipt.exists()
    if stop != 'receipt':
        assert target.stat().st_ino == inode and target.stat().st_nlink == 1
    assert (target.parent / 'report.md').read_bytes() == draft.read_bytes()
    data = json.loads((target.parent / 'report.json').read_bytes())
    assert data['approved_sha256'] == data['content_sha256'] == hashlib.sha256(draft.read_bytes()).hexdigest()


@pytest.mark.parametrize('damage', ['third', 'renamed', 'outside', 'legacy', 'new-inode', 'edited', 'staging'])
def test_v08_cli_preserves_unproven_links_and_edits(tmp_path, damage):
    draft, receipt, temp, target = _interrupt_link(tmp_path, 'report.md')
    if damage == 'third':
        os.link(target, tmp_path / 'manual-copy')
    elif damage == 'renamed':
        temp.rename(temp.parent / '.delivery-abcdefgh')
    elif damage == 'outside':
        temp.rename(tmp_path / temp.name)
    elif damage == 'legacy':
        data = json.loads(receipt.read_bytes())
        del data['temp_id']
        receipt.write_text(json.dumps(data, indent=2) + '\n')
    elif damage == 'new-inode':
        target.rename(tmp_path / 'saved')
        temp.unlink()
        target.write_bytes(draft.read_bytes())
        os.link(target, temp)
    elif damage == 'edited':
        target.write_bytes(b'manually edited')
    else:
        draft.with_suffix('.json').write_bytes(draft.with_suffix('.json').read_bytes() + b' ')
    message = _v08_reject(tmp_path, 'publish', 'report')
    if damage not in ('edited', 'staging'):
        assert '人工核对' in message and '硬链接' in message
        assert any(i.code == 'delivery_pending' and '硬链接' in i.message
                   for i in check_workflow.check_project(tmp_path))


def test_v08_cli_interrupted_supersede_receipt_hardlink(tmp_path):
    for key in 'ab':
        _phase3_draft(tmp_path, key)
        delivery_context.approve_artifact(tmp_path, key)
        delivery_context.publish_artifact(tmp_path, key)
    _v08_cli(tmp_path, 'supersede', 'a', 'b', stop_before='cleanup:receipt', exit_code=-9)
    root = delivery_context.delivery_root(tmp_path) / 'published'
    receipt, = root.glob('.pending-*')
    temp, = root.glob('.delivery-*')
    assert receipt.samefile(temp)
    _v08_reject(tmp_path, 'withdraw', 'b')
    _v08_cli(tmp_path, 'supersede', 'a', 'b')
    assert not receipt.exists() and not temp.exists()
    assert json.loads((root / 'a.json').read_bytes())['superseded_by'] == 'b'
    assert json.loads((root / 'b.json').read_bytes())['supersedes'] == 'a'


@pytest.mark.parametrize('damage', ['wrong-id', 'legacy', 'other-link', 'malformed'])
def test_v08_cli_untrusted_receipt_cannot_bypass_protection(tmp_path, damage):
    draft, receipt, temp, target = _interrupt_link(tmp_path, 'receipt')
    data = json.loads(receipt.read_bytes())
    if damage == 'other-link':
        temp.rename(tmp_path / 'extra')
    elif damage == 'malformed':
        receipt.write_bytes(b'{')
    else:
        if damage == 'legacy':
            del data['temp_id']
        else:
            data['writes'][0][0], data['writes'][1][0] = 'other.md', 'other.json'
        receipt.write_text(json.dumps(data, indent=2) + '\n')
    _v08_reject(tmp_path, 'publish', 'report')
    _v08_reject(tmp_path, 'archive', 'report')


@pytest.mark.parametrize('operation', ['publish', 'supersede'])
@pytest.mark.parametrize('damage', ['before', 'source', 'after', 'temp_id'])
def test_v08_corrupted_finished_receipt_is_preserved(tmp_path, operation, damage):
    args = ['publish', 'a'] if operation == 'publish' else ['supersede', 'a', 'b']
    for key in args[1:]:
        _phase3_draft(tmp_path, key)
        delivery_context.approve_artifact(tmp_path, key)
        if operation == 'supersede':
            delivery_context.publish_artifact(tmp_path, key)
    _v08_cli(tmp_path, *args, stop_before='receipt', exit_code=-9)
    receipt, = (delivery_context.delivery_root(tmp_path) / 'published').glob('.pending-*')
    data = json.loads(receipt.read_bytes())
    if damage in ('before', 'after'):
        data['writes'][0][1 if damage == 'before' else 2] = 'BAD'
    elif damage == 'source':
        data['sources'] = [None]
    else:
        data['temp_id'] = 123
    receipt.write_bytes(delivery_context._metadata_bytes(data))
    _v08_reject(tmp_path, *args)
    assert receipt.exists()


def test_replacement_keeps_shared_approval_permissions(tmp_path):
    _phase3_draft(tmp_path, 'a')
    metadata = delivery_context.delivery_root(tmp_path) / 'staging/a.json'
    metadata.chmod(0o640)
    delivery_context.approve_artifact(tmp_path, 'a')
    assert metadata.stat().st_mode & 0o777 == 0o640


@pytest.mark.parametrize('stop', [None, 'cleanup:receipt', 'b.json', 'c.json', 'receipt'])
def test_bug30_predecessor_body_conflict_then_retry(tmp_path, published_abc, monkeypatch, stop):
    root = published_abc
    _v08_cli(tmp_path, 'supersede', 'a', 'b')
    if stop:
        _v08_cli(tmp_path, 'supersede', 'b', 'c', stop_before=stop, exit_code=-9)
    body = root / 'a.md'
    approved = body.read_bytes()
    body.write_bytes(approved + b'!')
    home = tmp_path / '另一端'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    message = _v08_reject(tmp_path, 'supersede', 'b', 'c')
    assert 'a' in message and '正文' in message
    assert len(list(root.glob('.pending-*'))) == int(bool(stop))
    body.write_bytes(approved)
    _v08_cli(tmp_path, 'supersede', 'b', 'c')
    assert not list(root.glob('.pending-*'))
    assert not check_workflow.check_project(tmp_path)


@pytest.mark.parametrize('changed', ['a', 'b', 'c'])
def test_bug30_recheck_bodies_before_receipt_removal(tmp_path, published_abc, monkeypatch, changed):
    delivery_context.supersede_artifact(tmp_path, 'a', 'b')
    body = published_abc / (changed + '.md')
    approved = body.read_bytes()
    commit = delivery_context._commit_file

    def change_after_last_write(path, *args, **kwargs):
        commit(path, *args, **kwargs)
        if path.name == 'c.json':
            body.write_bytes(approved + b'!')

    monkeypatch.setattr(delivery_context, '_commit_file', change_after_last_write)
    with pytest.raises(ValueError, match='正文'):
        delivery_context.supersede_artifact(tmp_path, 'b', 'c')
    assert body.read_bytes() == approved + b'!'
    assert len(list(published_abc.glob('.pending-*'))) == 1
    body.write_bytes(approved)
    _v08_cli(tmp_path, 'supersede', 'b', 'c')
    assert not check_workflow.check_project(tmp_path)


def test_bug30_ancestor_approval_and_unrelated_body(tmp_path, published_abc):
    for key in 'de':
        _phase3_draft(tmp_path, key, '# 合成报告 ' + key)
        delivery_context.approve_artifact(tmp_path, key)
        delivery_context.publish_artifact(tmp_path, key)
    for old, new in [('a', 'b'), ('b', 'c')]:
        delivery_context.supersede_artifact(tmp_path, old, new)
    a = published_abc / 'a.json'
    approved = a.read_bytes()
    a.write_text(json.dumps(dict(json.loads(approved), approved_sha256='0' * 64)))
    assert '审批' in _v08_reject(tmp_path, 'supersede', 'c', 'd')
    a.write_bytes(approved)
    e = published_abc / 'e.md'
    e.write_bytes(b'unrelated')
    _v08_cli(tmp_path, 'supersede', 'c', 'd')
    assert e.read_bytes() == b'unrelated'
    assert json.loads((published_abc / 'd.json').read_bytes())['supersedes'] == 'c'


@pytest.mark.parametrize('stop', [None, 'c.json', 'd.json', 'receipt'])
@pytest.mark.parametrize('name', list('abcd'))
@pytest.mark.parametrize('field', ['artifact_id', 'artifact_type', 'audience', 'period', 'version', 'status', 'content_sha256'])
def test_bug32_missing_chain_field(tmp_path, published_abc, monkeypatch, field, name, stop):
    root = published_abc
    _phase3_draft(tmp_path, 'd', '# 合成报告 d')
    delivery_context.approve_artifact(tmp_path, 'd')
    delivery_context.publish_artifact(tmp_path, 'd')
    replace = delivery_context.supersede_artifact
    replace(tmp_path, 'a', 'b')
    replace(tmp_path, 'b', 'c')
    if stop:
        _v08_cli(tmp_path, 'supersede', 'c', 'd', stop_before=stop, exit_code=-9)
    path = root / (name + '.json')
    original = path.read_bytes()
    metadata = json.loads(original)
    del metadata[field]
    path.write_bytes(delivery_context._metadata_bytes(metadata))
    before = _phase3_snapshot(tmp_path)
    with pytest.raises(ValueError):
        replace(tmp_path, 'c', 'd')
    assert _phase3_snapshot(tmp_path) == before
    assert len(list(root.glob('.pending-*'))) == int(bool(stop))
    path.write_bytes(original)
    done = ['c', 'd'] if stop == 'receipt' else ['c'] if stop == 'd.json' else []
    stamps = {p: p.stat().st_ino for p in (root / (key + '.json') for key in done)}
    monkeypatch.setenv('HOME', str(tmp_path / 'other-home'))
    replace(tmp_path, 'c', 'd')
    assert all(p.stat().st_ino == inode for p, inode in stamps.items())
    assert not list(root.glob('.pending-*')) and not check_workflow.check_project(tmp_path)


def test_bug32_missing_field_during_commit(tmp_path, published_abc, monkeypatch):
    delivery_context.supersede_artifact(tmp_path, 'a', 'b')
    path = published_abc / 'a.json'
    original = path.read_bytes()
    commit = delivery_context._commit_file

    def change_after_write(target, *args, **kwargs):
        commit(target, *args, **kwargs)
        if target.name == 'c.json':
            data = json.loads(original)
            del data['version']
            path.write_bytes(delivery_context._metadata_bytes(data))

    monkeypatch.setattr(delivery_context, '_commit_file', change_after_write)
    with pytest.raises(ValueError, match='version'):
        delivery_context.supersede_artifact(tmp_path, 'b', 'c')
    assert 'version' not in json.loads(path.read_bytes())
    assert len(list(published_abc.glob('.pending-*'))) == 1
    path.write_bytes(original)
    delivery_context.supersede_artifact(tmp_path, 'b', 'c')
    assert not check_workflow.check_project(tmp_path)


@pytest.mark.parametrize('operation', ['withdraw', 'archive'])
def test_bug32_invalid_publication_transition(tmp_path, published_abc, operation):
    path = published_abc / 'a.json'
    data = json.loads(path.read_bytes())
    del data['version']
    path.write_bytes(delivery_context._metadata_bytes(data))
    assert 'version' in _v08_reject(tmp_path, operation, 'a')
    delivery_context.supersede_artifact(tmp_path, 'b', 'c')
    assert {i.code for i in check_workflow.check_project(tmp_path)} == {'invalid_delivery_artifact'}


def test_bug32_historical_approval_remains_optional(tmp_path, published_abc):
    delivery_context.supersede_artifact(tmp_path, 'a', 'b')
    path = published_abc / 'a.json'
    metadata = json.loads(path.read_bytes())
    del metadata['approved_sha256']
    del metadata['approved_at']
    old = delivery_context._metadata_bytes(metadata)
    path.write_bytes(old)
    delivery_context.supersede_artifact(tmp_path, 'b', 'c')
    assert path.read_bytes() == old and not check_workflow.check_project(tmp_path)
