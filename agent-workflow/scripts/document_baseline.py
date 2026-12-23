#!/usr/bin/env python3
"""项目入口文档的基线、受管理区块和三方合并辅助。"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import tempfile
import task_context
from markdown_boundaries import source_lines, visible_lines
from pathlib import Path
from typing import Any


WORKFLOW_DIR = ".agent-workflow"
BASELINE_FILE = f"{WORKFLOW_DIR}/.document-baseline.json"
SCHEMA_VERSION = 1
SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_ROOT = SKILL_ROOT / "assets" / "templates"

DOCUMENTS = (
    ("AGENTS.md", "AGENTS.md", "根入口"),
    (f"{WORKFLOW_DIR}/README.md", f"{WORKFLOW_DIR}/README.md", "工作流入口"),
    (f"{WORKFLOW_DIR}/00-core/workflow.md", f"{WORKFLOW_DIR}/00-core/workflow.md", "核心流程"),
)

BLOCK_140 = '95bb75b441f384d3a0d6c68cbc23086eb773c0d45efdbc85810928d286e959d7'
RELEASE_140 = {
    'AGENTS.md': '844dc11ee71bf966c48a811507cc0620a388512c3ad91862acf750c996741a33',
    '.agent-workflow/README.md': 'ed914b9a1c116eb26aab587283cb03d608a470605de4944d401a9b638db744a3',
    '.agent-workflow/00-core/workflow.md': 'a5313ea85f2bcbd1c828290a572bfec9868bacb9fd7086de15ce11ae574784d0',
}

# 首个实验候选的导航文字与 1.4.0 不同。后续模板变化仍能验证旧基线的来源。
PREVIEW_200 = {
    'AGENTS.md': 'd3c18fe8f98203288c6fc8eb16781545109554ddd25b0e22a7496bd9caabfe63',
    '.agent-workflow/README.md': '0d5a5c43834cf4454d5b18b7a7c7002ee237c001bf41dad9f1746af4a585f82c',
    '.agent-workflow/00-core/workflow.md': RELEASE_140['.agent-workflow/00-core/workflow.md'],
}

MANAGED_START = re.compile(r'^<!-- agent-workflow:managed:start id="([A-Za-z0-9._-]+)" -->$')
MANAGED_END = re.compile(r'^<!-- agent-workflow:managed:end id="([A-Za-z0-9._-]+)" -->$')


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _safe_path(project: Path, relative: str) -> Path:
    path = (project / relative).resolve()
    root = project.resolve()
    if path != root and root not in path.parents:
        raise ValueError(f"文档路径越出项目目录：{relative}")
    cursor = root
    for part in Path(relative).parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError(f"文档路径不能包含符号链接：{cursor}")
    return path


def _read(path: Path) -> str:
    if path.is_symlink():
        raise ValueError(f"文档不能是符号链接：{path}")
    return path.read_bytes().decode("utf-8")


def _template(relative: str) -> str:
    path = TEMPLATE_ROOT / relative
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"文档模板不存在：{path}")
    return path.read_bytes().decode("utf-8")


def template_snapshot():
    return {source: _digest(_template(source).encode('utf-8')) for _, source, _ in DOCUMENTS}


def _managed_spans(text: str) -> dict[str, tuple[int, int]]:
    """区块不可嵌套，示例中的标记不能证明归属。偏移量保留原始换行。"""
    spans = {}
    active = None
    offset = 0
    lines = source_lines(text)
    visible = dict(visible_lines(lines))
    for index, raw in enumerate(lines):
        offset += len(raw)
        if 'agent-workflow:managed:' not in raw:
            continue
        if index not in visible:
            raise ValueError('围栏、注释或示例含受管段标记，请人工核对')
        line = visible[index]
        start = MANAGED_START.fullmatch(line)
        end = MANAGED_END.fullmatch(line)
        if start and active is None and start[1] not in spans:
            active, begin = start[1], offset
        elif end and active == end[1]:
            spans[active] = (begin, offset - len(raw))
            active = None
        else:
            raise ValueError('受管段标记重复、嵌套或不匹配，请人工核对')
    if active:
        raise ValueError(f'受管段标记未闭合，需人工核对 {active}')
    return spans


def managed_blocks(text: str) -> dict[str, str]:
    return {name: text[start:end] for name, (start, end) in _managed_spans(text).items()}


def _entry(relative: str, template_relative: str, label: str, content: str) -> dict[str, Any]:
    raw = content.encode("utf-8")
    return {
        "template": template_relative,
        "label": label,
        "sha256": _digest(raw),
        "content": content,
        "managed_blocks": {name: _digest(value.encode("utf-8")) for name, value in managed_blocks(content).items()},
    }


def _baseline_payload(project: Path) -> dict[str, Any]:
    documents: dict[str, Any] = {}
    for relative, template_relative, label in DOCUMENTS:
        path = _safe_path(project, relative)
        if not path.is_file():
            raise ValueError(f"缺少基线文档：{path}")
        content = _read(path)
        documents[relative] = _entry(relative, template_relative, label, content)
    return {"schema_version": SCHEMA_VERSION, "documents": documents}


def _validate_baseline(project: Path, data: Any) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("schema_version") not in (SCHEMA_VERSION, 2) or not isinstance(data.get("documents"), dict):
        raise ValueError("文档基线格式不受支持")
    documents = data["documents"]
    result = {"schema_version": data["schema_version"], "documents": {}}
    if data['schema_version'] == 2 and 'adopted' in data:
        adopted = data['adopted']
        if (not isinstance(adopted, dict) or set(adopted) != {'workflow-upgrade'} or
                not isinstance(adopted['workflow-upgrade'], str) or 'AGENTS.md' in documents):
            raise ValueError('受管段来源记录不合法')
        result['adopted'] = adopted
    for relative, template_relative, label in DOCUMENTS:
        if relative not in documents and data["schema_version"] == 2:
            continue
        entry = documents.get(relative)
        if not isinstance(entry, dict) or set(entry) != {"template", "label", "sha256", "content", "managed_blocks"}:
            raise ValueError(f"文档基线缺少或包含无效条目：{relative}")
        if entry["template"] != template_relative or entry["label"] != label or not isinstance(entry["content"], str):
            raise ValueError(f"文档基线来源无效：{relative}")
        if entry["sha256"] != _digest(entry["content"].encode("utf-8")):
            raise ValueError(f"文档基线摘要不匹配：{relative}")
        blocks = managed_blocks(entry["content"])
        expected_blocks = entry["managed_blocks"]
        if not isinstance(expected_blocks, dict) or expected_blocks != {name: _digest(value.encode("utf-8")) for name, value in blocks.items()}:
            raise ValueError(f"文档基线受管理区块摘要不匹配：{relative}")
        result["documents"][relative] = entry
    return result


def read_baseline(project: Path) -> dict[str, Any] | None:
    path = _safe_path(project, BASELINE_FILE)
    if not path.exists():
        return None
    try:
        data = json.loads(_read(path))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"无法读取文档基线：{path}") from error
    return _validate_baseline(project, data)


def _write_atomic(path: Path, raw: bytes, replace: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".document-baseline-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        task_context.check_upgrade_write(path, temporary)
        if replace:
            if path.is_file():
                os.chmod(temporary, path.stat().st_mode & 0o777)
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def initialize_baseline(project: Path) -> str:
    """仅当当前文档与模板逐字一致时建立基线。"""
    existing = read_baseline(project)
    if existing is not None:
        return "unchanged"
    payload = _baseline_payload(project)
    for relative, template_relative, _label in DOCUMENTS:
        if payload["documents"][relative]["content"] != _template(template_relative):
            raise ValueError(f"{relative} 来源未确认，不能自动建立文档基线")
    _write_atomic(_safe_path(project, BASELINE_FILE), _canonical(payload))
    return "initialized"


def _hunks(base: list[str], other: list[str]) -> list[tuple[int, int, list[str]]]:
    matcher = difflib.SequenceMatcher(a=base, b=other, autojunk=False)
    return [(start, end, other[new_start:new_end]) for tag, start, end, new_start, new_end in matcher.get_opcodes() if tag != "equal"]


def _touches(left: tuple[int, int, list[str]], right: tuple[int, int, list[str]]) -> bool:
    left_start, left_end, _ = left
    right_start, right_end, _ = right
    if left_start == left_end and right_start == right_end:
        return left_start == right_start
    if left_start == left_end:
        return right_start < left_start < right_end
    if right_start == right_end:
        return left_start < right_start < left_end
    return left_start < right_end and right_start < left_end


def three_way_merge(base: str, current: str, target: str) -> dict[str, Any]:
    """合并旧模板、当前项目和新模板；冲突时返回可审阅正文而不写入。"""
    if current == base:
        return {"status": "updated", "content": target, "conflicts": []}
    if target == base or current == target:
        return {"status": "unchanged", "content": current, "conflicts": []}
    base_lines = base.splitlines(keepends=True)
    ours = _hunks(base_lines, current.splitlines(keepends=True))
    theirs = _hunks(base_lines, target.splitlines(keepends=True))
    output: list[str] = []
    conflicts: list[dict[str, int]] = []
    cursor = 0
    index_ours = index_theirs = 0
    while index_ours < len(ours) or index_theirs < len(theirs):
        next_ours = ours[index_ours] if index_ours < len(ours) else None
        next_theirs = theirs[index_theirs] if index_theirs < len(theirs) else None
        # 同一位置先输出插入，再处理后面原有行的替换。两侧同时插入仍需比较。
        start, end = min(h[:2] for h in (next_ours, next_theirs) if h is not None)
        output.extend(base_lines[cursor:start])
        ours_group: list[tuple[int, int, list[str]]] = []
        theirs_group: list[tuple[int, int, list[str]]] = []
        if next_ours is not None and next_ours[:2] == (start, end):
            ours_group.append(next_ours)
            index_ours += 1
        if next_theirs is not None and next_theirs[:2] == (start, end):
            theirs_group.append(next_theirs)
            index_theirs += 1
        changed = True
        while changed:
            changed = False
            if index_ours < len(ours) and any(_touches(ours[index_ours], h) for h in theirs_group + ours_group):
                ours_group.append(ours[index_ours]); end = max(end, ours[index_ours][1]); index_ours += 1; changed = True
            if index_theirs < len(theirs) and any(_touches(theirs[index_theirs], h) for h in ours_group + theirs_group):
                theirs_group.append(theirs[index_theirs]); end = max(end, theirs[index_theirs][1]); index_theirs += 1; changed = True
        # 相交范围可能包含同侧的多个修改，两个修改中间未动的原文也应进入预览。
        def render(group):
            part = base_lines[start:end]
            for first, last, changed_lines in reversed(group):
                part[first - start:last - start] = changed_lines
            return part
        ours_text = render(ours_group)
        theirs_text = render(theirs_group)
        if not ours_group:
            output.extend(theirs_text)
        elif not theirs_group:
            output.extend(ours_text)
        elif ours_text == theirs_text:
            output.extend(ours_text)
        else:
            conflicts.append({"start": start + 1, "end": max(start + 1, end)})
            for side in (ours_text, theirs_text):
                if side and not side[-1].endswith(('\n', '\r')):
                    side.append('\n')
            output.extend(["<<<<<<< 当前项目\n", *ours_text, "=======\n", *theirs_text, ">>>>>>> 新模板\n"])
        cursor = end
    output.extend(base_lines[cursor:])
    return {"status": "conflict" if conflicts else "merged", "content": "".join(output), "conflicts": conflicts}


def preflight_scaffold(project):
    read_baseline(project)
    for relative, source, _ in DOCUMENTS:
        managed_blocks(_template(source))
        target = _safe_path(project, relative)
        if target.exists() and (not target.is_file() or target.stat().st_nlink > 1):
            raise ValueError(f'初始化入口类型或链接异常：{relative}')


def scaffold_baseline(project, written):
    """只登记本轮实际写出的模板。预置文档不进入快照。"""
    generated = {Path(name).resolve() for name in written}
    path = _safe_path(project, BASELINE_FILE)
    prior = read_baseline(project)
    payload = prior or {'schema_version': 2, 'documents': {}}
    changed = False
    for relative, source, label in DOCUMENTS:
        target = _safe_path(project, relative)
        if target in generated:
            text = _template(source)
            if _read(target) != text:
                raise ValueError(f'初始化期间模板内容已变化，请重新核对：{relative}')
            if relative == 'AGENTS.md':
                payload.pop('adopted', None)
            payload['documents'][relative] = _entry(relative, source, label, text)
            changed = True
    if changed:
        if len(payload['documents']) == len(DOCUMENTS):
            payload['schema_version'] = SCHEMA_VERSION
        _write_atomic(path, _canonical(payload), replace=prior is not None)
        written.append(str(path))


def _trusted(entry, source):
    # 只校验本地摘要无法证明模板来源。历史基线需要随包提供的版本摘要。
    return entry['sha256'] in (RELEASE_140[source], PREVIEW_200[source], _digest(_template(source).encode('utf-8')))


def _managed_span(text, name):
    try:
        return _managed_spans(text).get(name)
    except ValueError:
        return None


def review_documents(project, adopt=None):
    """显式审阅入口。普通计划不输出冲突全文，不产生待审文件。"""
    normal = build_plan(project, preview=True)
    actions = []
    conflicts = []
    if adopt is None:
        for item in normal['conflicts']:
            if 'preview' not in item:
                raise ValueError(item['finding'])
            target = item['relative'] + '.conflict.md'
            path = _safe_path(project, target)
            if path.exists():
                conflicts.append(dict(path=str(path), finding=f'已有冲突审阅文件，保留 {path}，本次仅可预览'))
            actions.append(dict(action='export_conflict', relative=target, path=str(path), content=item['preview']))
    else:
        payload = read_baseline(project) or {'schema_version': 2, 'documents': {}}
        entry = payload['documents'].get('AGENTS.md')
        if entry and _trusted(entry, 'AGENTS.md'):
            raise ValueError('根入口已有完整模板基线，请使用普通升级计划')
        current = _read(_safe_path(project, 'AGENTS.md'))
        template = _template('AGENTS.md')
        block = managed_blocks(template).get(adopt)
        span = _managed_span(current, adopt)
        if block is None or not span:
            raise ValueError('请先人工核对模板并补齐唯一的受管段标记，保留自定义内容')
        part = current[slice(*span)]
        diff = ''.join(difflib.unified_diff(part.splitlines(True), block.splitlines(True), '当前项目', '受管模板'))
        if diff:
            return dict(mode='adopt', adopt=adopt, diff=diff, actions=[], conflicts=[])
        if payload.get('adopted') == {adopt: block}:
            return dict(mode='adopt', adopt=adopt, actions=[], conflicts=[])
        payload['schema_version'] = 2
        payload['documents'].pop('AGENTS.md', None)
        payload['adopted'] = {adopt: block}
        actions.append(dict(action='adopt_block', relative=BASELINE_FILE, path=str(_safe_path(project, BASELINE_FILE)),
                            content=_canonical(payload).decode('utf-8')))
    return dict(mode='adopt' if adopt else 'export', adopt=adopt, actions=actions, conflicts=conflicts)


def build_plan(project: Path, preview=False, *, safe_actions=()) -> dict[str, Any]:
    project = project.resolve()
    baseline_path = _safe_path(project, BASELINE_FILE)
    # 统一升级先补缺再处理基线。仅放行同一计划中明确要补齐的入口。
    copies = {Path(item['target']) for item in safe_actions if item['action'] == 'copy_template'}
    try:
        baseline = read_baseline(project)
    except ValueError as error:
        return {"status": "blocked", "baseline": str(baseline_path), "actions": [], "conflicts": [{"path": str(baseline_path), "finding": str(error)}], "up_to_date": False}
    if baseline is None:
        try:
            unknown = []
            for relative, source, _ in DOCUMENTS:
                path = _safe_path(project, relative)
                if path in copies and not path.exists():
                    continue
                if _read(path) != _template(source):
                    unknown.append(relative)
        except (OSError, ValueError, UnicodeError) as error:
            return {"status": "blocked", "baseline": str(baseline_path), "actions": [], "conflicts": [{"finding": str(error)}], "up_to_date": False}
        if unknown:
            return {"status": "review", "baseline": str(baseline_path), "actions": [], "review": [{"path": str(_safe_path(project, relative)), "finding": "未识别来源的旧文档，不能自动建立基线"} for relative in unknown], "conflicts": [], "up_to_date": False}
        return {"status": "planned", "baseline": str(baseline_path), "actions": [{"action": "initialize_baseline", "target": str(baseline_path), "message": "记录当前模板身份和受管理区块基线。"}], "conflicts": [], "up_to_date": False}

    actions: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    user_managed = []
    for relative, template_relative, label in DOCUMENTS:
        path = _safe_path(project, relative)
        target = _template(template_relative)
        if path in copies and not path.exists():
            actions.append(dict(action='record_template', relative=relative, expected_sha256=_digest(target.encode())))
            continue
        current = _read(path)
        entry = baseline['documents'].get(relative)
        try:
            target_blocks = managed_blocks(target)
            current_spans = _managed_spans(current)
        except ValueError:
            user_managed.append(relative)
            continue
        if entry and _trusted(entry, template_relative):
            # 即使有整份基线，已废弃、丢失或变成示例的区块也不能自动删改。
            if not entry['managed_blocks'].keys() <= target_blocks.keys() & current_spans.keys():
                user_managed.append(relative)
                continue
            template_changed = entry['content'] != target
            result = three_way_merge(entry['content'], current, target)
        elif relative == 'AGENTS.md' and baseline.get('adopted'):
            name, base = next(iter(baseline['adopted'].items()))
            span = current_spans.get(name)
            block = target_blocks.get(name)
            if not span or not block or _digest(base.encode()) not in (BLOCK_140, _digest(block.encode())):
                user_managed.append(relative)
                continue
            template_changed = base != block
            result = three_way_merge(base, current[slice(*span)], block)
            result['content'] = current[:span[0]] + result['content'] + current[span[1]:]
        else:
            user_managed.append(relative)
            continue
        item = {"path": str(path), "relative": relative, "label": label, "status": result["status"], "conflicts": result["conflicts"]}
        if result["status"] in ("updated", "merged") and result["content"] != current:
            item['expected_sha256'] = _digest(current.encode('utf-8'))
            item["action"] = "write_document"
            item["content"] = result["content"]
            actions.append(item)
        elif result["status"] == "conflict":
            conflict = dict(path=str(path), relative=relative, finding='文档修改重叠，请使用 review-documents 预览', conflicts=result['conflicts'])
            if preview:
                conflict['preview'] = result['content']
            conflicts.append(conflict)
        elif template_changed:
            # 人工解决后已经对齐新模板，只推进有来源的基线，不重写原件。
            item.update(action='record_template', expected_sha256=_digest(current.encode()))
            actions.append(item)
        elif result["status"] == "unchanged":
            actions.append(item)
    return {"user_managed": user_managed, "status": "blocked" if conflicts else ("planned" if actions and any(item.get("action") for item in actions) else "unchanged"), "baseline": str(baseline_path), "actions": actions, "review": [], "conflicts": conflicts, "up_to_date": not conflicts and not any(item.get("action") for item in actions)}


def apply_plan(project: Path, plan: dict[str, Any]) -> list[str]:
    if plan.get("conflicts"):
        raise ValueError("文档计划存在冲突，未写入文档")
    written: list[str] = []
    if any(item.get("action") == "initialize_baseline" for item in plan.get("actions", [])):
        initialize_baseline(project)
        written.append(str(_safe_path(project, BASELINE_FILE)))
    for item in plan.get("actions", []):
        if item.get('action') in ('export_conflict', 'adopt_block'):
            if not written and plan != review_documents(project, plan.get('adopt')):
                raise ValueError('审阅计划已失效')
            path = _safe_path(project, item['relative'])
            _write_atomic(path, item['content'].encode(), replace=item['action'] == 'adopt_block' and path.exists())
            written.append(str(path))
            continue
        if item.get("action") not in ('write_document', 'record_template'):
            continue
        path = _safe_path(project, item["relative"])
        if _digest(_read(path).encode('utf-8')) != item.get('expected_sha256'):
            raise ValueError('文档已变化，请重新生成升级计划')
        if item['action'] == 'write_document':
            _write_atomic(path, item["content"].encode("utf-8"))
            written.append(str(path))
    updated = {item['relative'] for item in plan.get('actions', [])
               if item.get('action') in ('write_document', 'record_template')}
    if updated:
        baseline = read_baseline(project)
        if baseline is None:
            raise ValueError("文档合并缺少基线，未更新基线")
        for relative, template_relative, label in DOCUMENTS:
            if relative not in updated:
                continue
            content = _template(template_relative)
            if relative == 'AGENTS.md' and baseline.get('adopted'):
                blocks = managed_blocks(content)
                baseline['adopted'] = {name: blocks[name] for name in baseline['adopted']}
                continue
            baseline["documents"][relative] = _entry(relative, template_relative, label, content)
        _write_atomic(_safe_path(project, BASELINE_FILE), _canonical(baseline))
        written.append(str(_safe_path(project, BASELINE_FILE)))
    return written
