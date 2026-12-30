"""无 Git 空间的恢复范围与 BUG-21。仅使用现场生成的独立样本。"""
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow/scripts'))
import finalize_context
import scaffold_workflow
import task_context
import workspace
import workspace_archive
import workspace_assets as assets
import workspace_backup as backup
import workspace_restore as restore
import workspace_store as store
from experiments.frontier import activity_closeout


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENT_WORKFLOW_AUTO_REGISTER', '0')
    path = tmp_path / '调研'
    scaffold_workflow.scaffold_project(path)
    return path


def workbook(n=7, level=1, *, cell='', extra=None):
    s = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    r = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    p = 'http://schemas.openxmlformats.org/package/2006/relationships'
    content = 'application/vnd.openxmlformats-officedocument.spreadsheetml.'
    rows = ''.join(f'<row r="{i}"><c r="A{i}"><v>{(271*i+33*n)%1079}</v></c></row>' for i in range(1, 25*n+1))
    parts = {
        '[Content_Types].xml': '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/xl/workbook.xml" ContentType="{content}sheet.main+xml"/>'
        f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{content}worksheet+xml"/></Types>',
        '_rels/.rels': f'<Relationships xmlns="{p}"><Relationship Id="rId1" Type="{r}/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>',
        'xl/workbook.xml': f'<workbook xmlns="{s}" xmlns:r="{r}"><sheets><sheet name="成本" sheetId="1" '
        'r:id="rId1"/></sheets></workbook>',
        'xl/_rels/workbook.xml.rels': f'<Relationships xmlns="{p}"><Relationship Id="rId1" Type="{r}/worksheet" '
        'Target="/xl/worksheets/sheet1.xml"/></Relationships>',
        'xl/worksheets/sheet1.xml': f'<worksheet xmlns="{s}"><sheetData>{rows}{cell}</sheetData></worksheet>',
    }
    parts.update(extra or {})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as package:
        for name, data in parts.items():
            entry = zipfile.ZipInfo(name, (2026, 12, 30, 0, 0, 0))
            package.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=level)
    return buf.getvalue()


def test_compression_does_not_change_permission(tmp_path):
    failures = []
    for n in range(1, 31):
        for level in (1, 6):
            raw = workbook(n, level)
            (tmp_path / 'cost.xlsx').write_bytes(raw)
            result = assets._Collection(tmp_path, frozenset(), None, None)
            result.take('cost.xlsx', '外部成果', binary=True)
            if result.files.get('cost.xlsx') != raw:
                failures.append((n, level, result.gaps))
    assert not failures, failures


@pytest.mark.parametrize('content,reason', [
    ('<t>/Users/private/cost.xlsx</t>', '绝对路径'),
    ('<t>&#47;home/user/file</t>', '绝对路径'),
    ('<r><t>/Us</t></r><r><t>ers/demo/data</t></r>', '绝对路径'),
    ('<t>token=samplevalue</t>', '凭据'),
    ('<t>保留至 2027-01-02</t>', '期限'),
])
def test_restricted_cells_are_not_exported(root, content, reason):
    path = root / 'cost.xlsx'
    path.write_bytes(workbook(cell=f'<row r="176"><c r="A176" t="inlineStr"><is>{content}</is></c></row>'))
    output = root.parent / 'blocked.awpack'
    with pytest.raises(ValueError, match=reason) as error:
        backup.export(root, output, external=[path.name], grants=[] if reason == '绝对路径' else ['paths'])
    assert path.name not in str(error.value) and not output.exists()
    if reason == '绝对路径':
        assert backup.export(root, output, external=[path.name], grants=['paths'])['status'] == 'preview'


def report_pdf():
    """18 页合成 PDF，含交叉引用表，无压缩、脚本和外部依赖。"""
    kids = ' '.join(f'{i} 0 R' for i in range(3, 21))
    objects = ['<< /Type /Catalog /Pages 2 0 R >>', f'<< /Type /Pages /Kids [{kids}] /Count 18 >>']
    objects += ['<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 850] /Resources << >> >>'] * 18
    pdf = bytearray(b'%PDF-1.4\n')
    offsets = []
    for i, data in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f'{i} 0 obj\n{data}\nendobj\n'.encode())
    start = len(pdf)
    pdf.extend(b'xref\n0 21\n0000000000 65535 f \n')
    for offset in offsets:
        pdf.extend(f'{offset:010d} 00000 n \n'.encode())
    pdf.extend(f'trailer\n<< /Size 21 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode())
    return bytes(pdf)


def test_local_inventory_and_offline_recovery(root, tmp_path):
    samples = {'笔记.md': '版本二'.encode(), '报告.pdf': report_pdf(), '成本.xlsx': workbook(level=6)}
    for name, raw in samples.items():
        (root / name).write_bytes(raw)
    for i, options in enumerate(({}, {'inventory': True}, {'grants': ['published']}, {'external': list(samples)})):
        package = tmp_path / f'{i}.awpack'
        plan = backup.export(root, package, **options)
        scope = plan['coverage']
        selected = set(options.get('external', []))
        assert scope['external_count'] == len(selected) and scope['verification'] == 'none'
        assert set(plan['paths']).intersection(samples) == selected and not package.exists()
        if 'inventory' in options:
            assert scope['inventory'] == 'local_only' and scope['not_selected_count'] == 3
        else:
            assert scope['inventory'] == 'not_requested'
        done = backup.export(root, package, **options, apply=plan['plan'], stopped=True, retain=True)
        assert done['coverage']['verification'] == 'readback'
        files, meta = workspace_archive.read_archive(package)
        assert 'coverage' not in meta and 'inventory' not in meta['report']
        for name in set(samples) - selected:
            assert name not in files and name not in str(meta)
    assert restore.restore(package, root)['coverage']['verification'] == 'archive'
    assert restore.restore(package, root)['status'] == 'blocked'
    root.rename(tmp_path / '原端离线')
    viewed = restore.inspect(package)
    assert viewed['coverage']['inventory'] == 'unknown' and set(viewed['external']) == set(samples)
    assert restore.inspect(tmp_path / '1.awpack')['coverage']['external_count'] == 0
    target = tmp_path / '离线恢复'
    plan = restore.restore(package, target)
    assert plan['status'] == 'preview' and '尚未恢复' in plan['coverage']['summary'] and not target.exists()
    done = restore.restore(package, target, apply=plan['plan'], stopped=True, trust=True)
    assert done['coverage']['verification'] == 'restored_bytes' and done['registry'] == 'not_applied'
    assert all((target / name).read_bytes() == raw for name, raw in samples.items())
    assert (target / store.FLOW / 'WORKFLOW_VERSION').read_bytes() == files[store.FLOW + '/WORKFLOW_VERSION']


def test_policy_backup_and_named_point_do_not_imply_full_project(root, capsys, monkeypatch):
    def forbidden(*args):
        pytest.fail('未获准盘点')
    monkeypatch.setattr(assets.source, 'inventory', forbidden)

    def cli(action, *flags):
        assert workspace.main([action, str(root), *flags]) == 0
        return json.loads(capsys.readouterr().out)

    assert cli('policy')['coverage']['inventory'] == 'not_requested' and not store.storage().exists()
    assert cli('backup')['status'] == 'disabled'
    policy = cli('policy', '--mode', 'on', '--authorize', '--retention', 'keep', '--grant', 'published')
    assert policy['authorized'] and '手工清理' in policy['coverage']['summary']
    point = cli('backup')
    (root / '成本.xlsx').write_bytes(workbook())
    same = cli('backup')
    assert same['status'] == 'unchanged' and '仅所选内容未变' in same['coverage']['summary']
    assert same['coverage']['latest'] == point['path'] and same['coverage']['external_count'] == 0
    history = cli('history')['coverage']
    assert history['verification'] == 'index_digest' and history['latest'] == point['path']
    assert not cli('policy', '--revoke')['authorized']
    assert cli('backup')['status'] == 'unauthorized'
    Path(point['path']).write_bytes(b'bad')
    assert cli('history')['coverage']['latest'] is None


def test_after_save_entrypoints_and_retry(root, capsys, monkeypatch):
    store.configure(root, authorize=True, mode='on', retention='keep')
    item = task_context.create_work_item(root, 'W-demo', '问卷', '调研', '')
    err = capsys.readouterr().err
    assert '本地已保存' in err and '工作流外成果 0 件' in err and '.awpack' in err
    task_context.set_status(root, 'W-demo', 'in_progress')
    result = finalize_context.finalize(root, 'W-demo', '第一批完成')
    assert result['backup']['coverage']['external_count'] == 0
    args = (root, 'W-demo', 'verify-cost', '2026-12-30', '复核表格', 'completed')
    with monkeypatch.context() as scoped:
        def fail(*args):
            raise OSError('不能写入')
        scoped.setattr(workspace_archive, 'write_archive', fail)
        result = activity_closeout.closeout(*args)
        assert result['recorded'] and result['backup']['status'] == 'failed'
        assert '勿重记活动' in result['backup']['coverage']['next']
        assert workspace.main(['backup', str(root)]) == 1
        assert 'workspace.py backup' in capsys.readouterr().err
    before = task_context.read_state(item)
    assert backup.backup(root)['coverage']['verification'] == 'readback'
    assert not activity_closeout.closeout(*args)['recorded']
    assert task_context.read_state(item) == before


def test_xlsx_evidence_consent_and_offline_restore(root, tmp_path):
    item = task_context.create_work_item(root, 'W-demo', '问卷', '调研', '')
    folder = item / 'evidence'
    folder.mkdir(exist_ok=True)
    raw = workbook(level=6)
    source = folder / 'cost.xlsx'
    source.write_bytes(raw)
    path = source.relative_to(root).as_posix()
    index = folder / 'README.md'
    lines = ('| 路径 | 用户授权 | 用途 | 保留至 | 敏感性 | SHA-256 |\n' + '| --- ' * 6 + '|\n'
             f'| cost.xlsx | 合成授权 | 复核 | 长期 | 已脱敏 | {hashlib.sha256(raw).hexdigest()} |\n')
    index.write_text(lines)
    assert path not in assets.collect(root)[0]
    grants = ['evidence:' + path]
    store.configure(root, mode='on', authorize=True, retention='keep', grants=grants)
    point = Path(backup.backup(root)['path'])
    assert workspace_archive.read_archive(point)[0][path] == raw
    source.write_bytes(workbook(level=1))
    assert '摘要不符' in str(assets.collect(root, grants=grants)[1])
    source.write_bytes(raw)
    index.write_text(lines.replace('复核', '归档'))
    assert '须重新授权' in str(backup.backup(root)['report'])
    index.write_text(lines.replace('长期', '2027-01-01'))
    assert path not in assets.collect(root, grants=grants)[0]
    root.rename(tmp_path / '已停写')
    plan = restore.restore(point, root)
    assert not plan['blockers']
    restore.restore(point, root, apply=plan['plan'], stopped=True, trust=True)
    assert source.read_bytes() == raw and index.read_text() == lines


@pytest.mark.parametrize('problem', ['fake', 'broken', 'encrypted', 'size', 'count', 'deep', 'nested',
                                     'malformed', 'entity', 'external', 'declaration', 'annotation'])
def test_unverifiable_workbooks_never_publish(root, monkeypatch, problem):
    import workspace_xlsx
    extra = {'nested': {'xl/embeddings/unknown.bin': b'PK'},
             'malformed': {'xl/workbook.xml': '<workbook>'},
             'entity': {'xl/test.xml': '<!DOCTYPE x [<!ENTITY y "data">]><x>&y;</x>'},
             'external': {'xl/worksheets/_rels/sheet1.xml.rels':
                          '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                          '<Relationship TargetMode="External" Target="file%3A%2F%2F%2FUsers%2Fuser%2Fx"/>'
                          '</Relationships>'},
             'declaration': {'[Content_Types].xml': '<Types/>'},
             'annotation': {'xl/comments1.xml': '<comments><!--password=sample--></comments>'},
             'deep': {'xl/test.xml': '<x>' * 65 + '</x>' * 65}}
    raw = workbook(extra=extra.get(problem))
    if problem == 'fake':
        raw = b'not a workbook'
    elif problem == 'broken':
        raw = raw[:-3]
    elif problem == 'encrypted':
        raw = bytearray(raw)
        raw[raw.index(b'PK\x01\x02') + 8] |= 1
    elif problem in ('size', 'count'):
        monkeypatch.setattr(workspace_xlsx, 'MAX_EXPANDED' if problem == 'size' else 'MAX_PARTS', 2)
    path = root / 'cost.xlsx'
    path.write_bytes(raw)
    destination = root.parent / 'forbidden.awpack'
    with pytest.raises(ValueError, match='工作簿|绝对路径|凭据'):
        backup.export(root, destination, external=[path.name])
    assert path.read_bytes() == raw and not destination.exists()


@pytest.mark.parametrize('name,old,new', [
    ('xl/workbook.xml', 'r:id="rId1"', 'r:id="rId2"'),
    ('xl/workbook.xml', 'r:id="rId1"', ''),
    ('xl/_rels/workbook.xml.rels', '/worksheet"', '/styles"'),
    ('_rels/.rels', '/officeDocument"', '/styles"'),
    ('[Content_Types].xml', '.worksheet+xml', '.styles+xml'),
    ('[Content_Types].xml', '</Types>', '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="other"/></Types>'),
    ('_rels/.rels', ' Id="rId1"', ''),
    ('xl/_rels/workbook.xml.rels', '<Relationship Id=', '<Nested><Relationship Id='),
])
def test_broken_sheet_relationship_is_not_backed_up(root, name, old, new):
    with zipfile.ZipFile(io.BytesIO(workbook())) as package:
        original = package.read(name).decode()
    assert old in original
    changed = original.replace(old, new)
    if '<Nested>' in changed:
        changed = changed.replace('</Relationships>', '</Nested></Relationships>')
    raw = workbook(extra={name: changed})
    path = root / 'cost.xlsx'
    path.write_bytes(raw)
    destination = root.parent / 'broken.awpack'
    with pytest.raises(ValueError, match='工作簿'):
        backup.export(root, destination, external=[path.name], grants=['paths'])
    assert path.read_bytes() == raw and not destination.exists()


def test_old_package_is_readable_but_rechecked_before_activation(root, tmp_path):
    # 模拟旧版已采集的原件。离线校验只说明清单与字节一致，不能替代权限复核。
    files, meta = backup.capture(root, store.policy(root))
    files['cost.xlsx'] = workbook(cell='<row><c><f>HYPERLINK("file:///Users/demo/output")</f></c></row>')
    meta.update(kind='manual', external=['cost.xlsx'], content=backup.contents(files))
    package = tmp_path / 'old.awpack'
    workspace_archive.write_archive(package, files, meta)
    original = package.read_bytes()
    root.rename(tmp_path / '已停写')
    assert restore.inspect(package)['coverage']['inventory'] == 'unknown'
    preview = restore.restore(package, root)
    with pytest.raises(ValueError, match='绝对路径') as failure:
        restore.restore(package, root, apply=preview['plan'], stopped=True, trust=True)
    assert '/Users/demo' not in str(failure.value)
    assert not root.exists() and package.read_bytes() == original


def test_new_item_prints_actual_backup_gaps(root, capsys):
    store.configure(root, authorize=True, mode='on', retention='keep')
    task_context.create_work_item(root, 'W-gap', '调研', '调研', '')
    assert 'AGENTS.md 未授权' in capsys.readouterr().err


def test_unregistered_archive_cannot_take_registered_destination(root, tmp_path, monkeypatch):
    import sqlite3
    home = tmp_path / 'registry'
    home.mkdir()
    monkeypatch.setenv('AGENT_WORKFLOW_REGISTRY_HOME', str(home))
    target = tmp_path / '已登记'
    db = home / 'registry.sqlite3'
    conn = sqlite3.connect(db)
    try:
        conn.execute('CREATE TABLE nodes (id TEXT, locator TEXT, lifecycle TEXT)')
        conn.execute('INSERT INTO nodes VALUES (?, ?, ?)', ('other', str(target), 'active'))
        conn.commit()
    finally:
        conn.close()
    before = db.read_bytes()
    meta = {'workspace': store.identity(root)[0], 'node': None}
    assert restore._destination(target, meta)[0]
    assert not restore._destination(tmp_path / '未登记', meta)[0]
    assert not target.exists() and db.read_bytes() == before
