"""工作项产物的只读门禁；不创建目录、不迁移或删除用户文件。"""
from __future__ import annotations

from datetime import date
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat

MANIFEST_HEADER = ['路径', '用户授权', '用途', '保留至', '敏感性', 'SHA-256']
POLICY_MARKER = '<!-- agent-workflow:artifact-policy-v7 -->'
WORKFLOW_DIR = '.agent-workflow'
SUGGESTION = re.compile(r'.+\.agent-workflow-v[0-9]+-suggestion')
POLICY_TEXT = (POLICY_MARKER + '\n工作项 progress/ 仅保存可读 Markdown 阶段结论；'
               '原始日志、机器输出和临时脚本仅在授权允许时暂存于系统临时目录，不默认归档。'
               '只有用户明确要求保存的原始证据可放到工作项同级 evidence/，'
               '其 README.md 表格必须列出精确路径、用户授权、用途、保留至、敏感性和 SHA-256。'
               '检查和收口只诊断或阻断，不自动删除历史资料；.state.json 等正式状态文件保持原用途。')


def _issue(issues, code, path, message):
    issues.append({'code': code, 'path': str(path), 'message': message})


def _nested_project_status(folder, root):
    """默认拒绝跨项目。只有证据中的历史升级建议目录可包含同名归档。"""
    marker = folder / WORKFLOW_DIR
    try:
        mode = marker.lstat().st_mode
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(mode):
        return 'unsafe'
    if root.name != 'evidence' or folder != root / 'upgrade-suggestions':
        return 'nested'
    # 不打开正文。旧版、未完成升级、有真实工作记录或混入链接时仍拒绝整棵树。
    pending = [folder]
    while pending:
        for path in pending.pop().iterdir():
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode) and (path == marker or marker in path.parents):
                if path != marker and path.name in (WORKFLOW_DIR, '30-records', 'frontier', 'WORKFLOW_VERSION'):
                    return 'nested'
                pending.append(path)
            elif not stat.S_ISREG(mode) or not SUGGESTION.fullmatch(path.name):
                return 'nested'
    return None


def _files(folder, issues):
    """逐层检查类型；不沿符号链接遍历，也不读取特殊文件。"""
    found = {}
    pending = [folder]
    while pending:
        current = pending.pop()
        try:
            mode = current.lstat().st_mode
            if stat.S_ISLNK(mode):
                _issue(issues, 'unsafe_artifact_path', current, '产物路径不能是符号链接。')
            elif stat.S_ISDIR(mode):
                status = _nested_project_status(current, folder)
                if status == 'nested':
                    _issue(issues, 'unsafe_artifact_path', current, '产物目录包含嵌套项目，未读取其内容。')
                elif status == 'unsafe':
                    _issue(issues, 'unsafe_artifact_path', current, '产物目录包含不安全的 .agent-workflow 路径，未读取其内容。')
                else:
                    pending.extend(sorted(current.iterdir(), reverse=True))
            elif stat.S_ISREG(mode) and current != folder:
                found[current.relative_to(folder).as_posix()] = current
            else:
                _issue(issues, 'unsafe_artifact_path', current, '产物目录和文件类型不符合要求。')
        except OSError:
            _issue(issues, 'unsafe_artifact_path', current, '产物路径无法读取。')
    return found


def _digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            value.update(chunk)
    return value.hexdigest()


def _evidence(folder, files, issues, today, *, verify_content=True):
    index = folder / 'README.md'
    if 'README.md' not in files:
        _issue(issues, 'evidence_manifest_missing', index, '原始证据必须有 README.md 用户授权清单。')
        return
    try:
        lines = index.read_text(encoding='utf-8').splitlines()
    except (OSError, UnicodeError):
        _issue(issues, 'evidence_manifest_invalid', index, '授权清单必须是可读 UTF-8 Markdown。')
        return
    seen, header = set(), False
    for line in lines:
        if not line.strip().startswith('|'):
            continue
        cells = [cell.strip().strip('`') for cell in line.strip().strip('|').split('|')]
        if cells == MANIFEST_HEADER:
            header = True
            continue
        if all(re.fullmatch(r':?-{3,}:?', cell) for cell in cells):
            continue
        if not header or len(cells) != 6 or not all(cells):
            _issue(issues, 'evidence_manifest_invalid', index, '授权清单表格字段缺失或格式无效。')
            continue
        name, authorization, purpose, expiry, sensitivity, digest = cells
        relative = PurePosixPath(name)
        if (relative.is_absolute() or '..' in relative.parts or relative.as_posix() != name or
                name in ('.', 'README.md') or any(c in name for c in '*?[]\\') or
                any(ord(c) < 32 for c in name)):
            _issue(issues, 'evidence_manifest_invalid', index, '证据须使用目录内的精确相对路径，不能含通配符或越界。')
            continue
        valid_row = True
        if name in seen:
            valid_row = False
            _issue(issues, 'evidence_manifest_invalid', index, '授权清单存在重复路径：' + name)
        seen.add(name)
        if any(value in ('待补充', '待确认', '无', '-', 'TODO') for value in (authorization, purpose, expiry, sensitivity)):
            valid_row = False
            _issue(issues, 'evidence_manifest_invalid', index, '授权、用途、期限和敏感性不能使用占位文字。')
        try:
            if expiry != '长期':
                deadline = date.fromisoformat(expiry)
                if deadline.isoformat() != expiry:
                    raise ValueError()
                if deadline < today:
                    valid_row = False
                    _issue(issues, 'evidence_retention_expired', folder / name, '证据已超过保留期限，请取得续期授权或清理。')
        except ValueError:
            valid_row = False
            _issue(issues, 'evidence_manifest_invalid', index, '保留至必须为 YYYY-MM-DD 或用户明确授权的“长期”。')
        target = files.get(name)
        if target is None:
            _issue(issues, 'evidence_file_missing', folder / name, '授权清单中的文件不存在或不安全。')
        elif not re.fullmatch('[0-9a-f]{64}', digest):
            _issue(issues, 'evidence_manifest_invalid', index, 'SHA-256 必须是 64 位小写十六进制。')
        elif verify_content and valid_row:
            try:
                if _digest(target) != digest:
                    _issue(issues, 'evidence_hash_mismatch', target, '证据内容与授权清单哈希不一致。')
            except OSError:
                _issue(issues, 'evidence_file_unreadable', target, '证据文件无法读取。')
    if not header:
        _issue(issues, 'evidence_manifest_invalid', index, '授权清单缺少规定的六列表头。')
    for name in sorted(set(files) - seen - {'README.md'}):
        _issue(issues, 'evidence_file_unlisted', files[name], '原始证据没有逐文件用户授权，不能默认保留。')


def evidence_inventory(folder):
    """只盘点目录和清单，既不读取原件，也不把盘点结果当作内容校验。"""
    issues = []
    files = _files(folder, issues)
    _evidence(folder, files, issues, date.today(), verify_content=False)
    return sorted(set(files) - {'README.md'}), issues


def inspect_work_item(item, today=None):
    """检查已存在的 progress/evidence；同一规则供 check、finalize 和 record 使用。"""
    item = Path(item).absolute()
    issues = []
    for parent in (item,) + tuple(item.parents):
        if parent.is_symlink():
            _issue(issues, 'unsafe_artifact_path', parent, '工作项产物的祖先路径不能是符号链接。')
            return issues
    if os.path.lexists(item / '.agent-workflow'):
        _issue(issues, 'unsafe_artifact_path', item, '工作项包含嵌套项目，未读取其内容。')
        return issues
    for name in ('progress', 'evidence'):
        folder = item / name
        if not folder.exists() and not folder.is_symlink():
            continue
        files = _files(folder, issues)
        if name == 'evidence':
            _evidence(folder, files, issues, today or date.today())
            continue
        for path in files.values():
            if path.suffix != '.md':
                _issue(issues, 'progress_artifact_forbidden', path,
                       'progress/ 只允许 Markdown。临时输出仅在授权允许时暂存于系统临时目录，用户授权证据放同级 evidence/。')
            else:
                try:
                    content = path.read_text(encoding='utf-8')
                    if not content.strip() or '\x00' in content:
                        raise ValueError()
                except (OSError, UnicodeError, ValueError):
                    _issue(issues, 'progress_document_invalid', path, 'progress/ 需要非空、可读的 UTF-8 Markdown。')
    return issues


class ArtifactRefusal(ValueError):
    """已识别的产物违规，区别于检查器内部异常。"""


def require_clean(item):
    issues = inspect_work_item(item)
    if issues:
        raise ArtifactRefusal('工作项产物检查未通过：' + '; '.join(
            finding['path'] + '：' + finding['message'] for finding in issues))
