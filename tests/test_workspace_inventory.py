"""阶段 4 V12。手工构造 Git 对象和索引，全程不依赖 Git、用户仓库或网络。"""
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'agent-workflow' / 'scripts'))
from workspace_inventory import inventory, safe_external


@pytest.fixture
def root(tmp_path, monkeypatch):
    path = tmp_path / '不得披露的授权根'
    path.mkdir()

    def forbidden(*args, **kwargs):
        pytest.fail('盘点不应启动外部程序或联网')

    for module, names in ((subprocess, ('Popen', 'run', 'check_output')),
                          (os, ('system', 'popen')), (socket, ('socket', 'getaddrinfo'))):
        for name in names:
            monkeypatch.setattr(module, name, forbidden)
    monkeypatch.setenv('PATH', '')
    return path


def write(path, data='不得带出正文'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


def manifest(root):
    report = inventory(root)
    text = json.dumps(report, ensure_ascii=False, allow_nan=False)
    assert json.loads(text) == report
    assert str(root) not in text and '不得' not in text
    assert report['total_bytes'] == sum(row['size'] for row in report['files'])
    for row in report['files']:
        assert row['impact'] and row['suggestion']
        assert safe_external(root, row['path']) == root / row['path']
    return report


def test_no_git_large_attachment_and_report_are_only_candidates(root, monkeypatch):
    report = write(root / '报告/最终 版本.xlsx', b'1234')
    write(root / '来源.csv', b'abc')
    large = root / '附件.zip'
    with large.open('wb') as stream:
        stream.truncate(512 << 20)
    before = report.stat()
    original = os.open

    def only_directories(path, flags, *args, **kwargs):
        assert flags & os.O_DIRECTORY, '无 Git 文件只需取得体积，不应打开内容'
        return original(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, 'open', only_directories)
    result = manifest(root)
    assert result == inventory(root)
    files = {row['path']: row for row in result['files']}
    assert set(result['local_only']) == set(files) == {'报告/最终 版本.xlsx', '来源.csv', '附件.zip'}
    assert result['total_bytes'] == (512 << 20) + 7
    assert files['附件.zip']['large'] and '容量' in files['附件.zip']['suggestion']
    assert '复做' in files['来源.csv']['impact']
    assert '报告' in files['报告/最终 版本.xlsx']['kind']
    assert report.stat().st_ctime_ns == before.st_ctime_ns
    assert result['git']['head'] is result['git']['remote'] is None


@pytest.mark.parametrize('marker', [None, 'file', 'link'])
def test_authorized_subdirectory_ignores_parent_git_and_environment(root, monkeypatch, marker):
    git = root.parent / '.git'
    write(git / 'HEAD', 'b' * 40)
    write(git / 'config', '[remote "origin"]\nurl = https://outside.example/team/repo')
    write(root.parent / '兄弟目录/不得访问.txt')
    if marker == 'file':
        write(root / '.git', 'gitdir: ../.git')
    elif marker == 'link':
        (root / '.git').symlink_to(git)
    monkeypatch.setenv('GIT_DIR', str(git))
    write(root / '当前.txt')
    original_open, original_list = os.open, os.listdir

    def check(path):
        if not isinstance(path, int) and Path(path).is_absolute():
            assert Path(path) == root or root in Path(path).parents

    def guarded_open(path, *args, **kwargs):
        check(path)
        return original_open(path, *args, **kwargs)

    def guarded_list(path):
        check(path)
        return original_list(path)

    monkeypatch.setattr(os, 'open', guarded_open)
    monkeypatch.setattr(os, 'listdir', guarded_list)
    result = manifest(root)
    assert result['git']['head'] is result['git']['remote'] is None
    assert '未向上' in result['git']['gaps'][0]
    assert result['local_only'] == ['当前.txt']


def test_rejects_noncanonical_paths_without_disclosing_values(root):
    write(root / 'a/b.md')
    write(root.parent / '其他.txt')
    for name in (None, 12, '', '/', '.', '..', '../其他.txt', str(root / 'a/b.md'),
                 'a/../a/b.md', 'a/./b.md', './a/b.md', 'a//b.md', 'a/b.md/', 'a',
                 'a\\b.md', 'a/b.md\0', 'C:/a/b.md', 'a/不存在', 'a/%2e%2e/b.md'):
        with pytest.raises((OSError, ValueError)) as exc:
            safe_external(root, name)
        assert str(root) not in str(exc.value)


def test_managed_sensitive_and_transient_items_hidden_from_both_apis(root):
    paths = ['.agent-workflow/report.md', '.frontier-node.json', 'AGENTS.md',
             'AGENTS.md.agent-workflow-suggestion', '.env.local', '.ssh/config', 'a/密码本.md',
             'id_ed25519.pub', 'data/kubeconfig', 'a/server.KEY', 'a/cert.pem', 'service-account.p12',
             'oAuth-token.csv', 'secret.txt', '凭据.csv', '受限访谈原稿/人名.docx', 'Private/访谈.txt',
             'api_key.json', 'credentials.json', 'aws_access_key', '密码.txt', 'sensitive.txt',
             '报告\n冒名.md', 'a/冒名\u202emd.txt', 'alice@example.org.txt', 'token=abc',
             'node_modules/a/index.js', 'tmp/info.txt', 'result.lock', 'logs/daily.txt', 'cache/a.py',
             'credentials/prod.yaml', 'example.bak', 'backups/a.zip', 'locks/project', 'id_rsa']
    for name in paths:
        write(root / name)
        with pytest.raises((OSError, ValueError)):
            safe_external(root, name)
    write(root / '普通.txt')
    result = manifest(root)
    assert result['local_only'] == ['普通.txt']
    assert result['excluded'] and '凭据.csv' not in str(result)


def test_nested_spaces_are_pruned_before_listing(root, monkeypatch):
    for number, marker in enumerate(('.agent-workflow', '.agent-workflow-shared', '.frontier-node.json',
                                     '.git', 'AGENTS.md', 'stack-workflow', 'agent_docs')):
        folder = root / ('不得访问' + str(number))
        write(folder / '深处/文件.md')
        if number == 0:
            (folder / marker).symlink_to('不存在')
        else:
            write(folder / marker)
        with pytest.raises((OSError, ValueError)):
            safe_external(root, folder.name + '/深处/文件.md')
    original = os.listdir

    def only_root(path):
        info = os.fstat(path) if isinstance(path, int) else os.stat(path)
        assert os.path.samestat(info, root.stat())
        return original(path)

    monkeypatch.setattr(os, 'listdir', only_root)
    assert manifest(root)['files'] == []


def test_links_hardlinks_fifo_and_linked_root(root):
    outside = write(root.parent / '外部/不得访问.md')
    (root / '不得访问1').symlink_to(outside)
    (root / '不得访问2').symlink_to(outside.parent)
    (root / '不得访问3').symlink_to(root)
    os.link(outside, root / '不得访问4')
    os.mkfifo(root / '不得访问5')
    for name in ('不得访问1', '不得访问2/不得访问.md', '不得访问3/普通.md', '不得访问4', '不得访问5'):
        with pytest.raises((OSError, ValueError)):
            safe_external(root, name)
    assert manifest(root)['files'] == []
    write(root / '普通.md')
    alias = root.parent / '别名'
    alias.symlink_to(root)
    for action in (inventory, lambda p: safe_external(p, '普通.md')):
        with pytest.raises((OSError, ValueError)):
            action(alias)


def repository(root, original, staged, digest=hashlib.sha1, version=2):
    """构造单层子目录、松散对象和实际字节布局的索引，无须 Git 可执行文件。"""
    git = root / '.git'

    def store(kind, data):
        raw = kind + b' ' + str(len(data)).encode() + b'\0' + data
        oid = digest(raw).hexdigest()
        write(git / 'objects' / oid[:2] / oid[2:], zlib.compress(raw))
        return bytes.fromhex(oid)

    def tree(entries):
        children = {}
        for name, value in entries.items():
            first, slash, rest = name.partition('/')
            if slash:
                children.setdefault(first, {})[rest] = value
            else:
                children[first] = value
        rows = []
        for name, content in sorted(children.items()):
            if isinstance(content, dict):
                mode, oid = b'40000', tree(content)
            else:
                mode, oid = b'100644', store(b'blob', content)
            rows.append(mode + b' ' + name.encode() + b'\0' + oid)
        return store(b'tree', b''.join(rows))

    head = store(b'commit', b'tree ' + tree(original).hex().encode() + b'\n\nmessage\n').hex()
    write(git / 'HEAD', 'ref: refs/heads/main\n')
    write(git / 'refs/heads/main', head + '\n')
    raw = struct.pack('>4sII', b'DIRC', version, len(staged))
    for name, content in sorted(staged.items()):
        path = name.encode()
        entry = struct.pack('>10I', 0, 0, 0, 0, 0, 0, 0o100644, 0, 0, len(content))
        entry += store(b'blob', content) + struct.pack('>H', len(path)) + path + b'\0'
        raw += entry + b'\0' * (-len(entry) % 8)
    raw += b'TREE\0\0\0\x04test'
    write(git / 'index', raw + digest(raw).digest())
    return head


@pytest.mark.parametrize('digest,version', [(hashlib.sha1, 2), (hashlib.sha256, 3)])
def test_git_staged_unstaged_deleted_and_independent_paths(root, digest, version):
    before = {'src/main.py': b'aaa', 'same.py': b'old', 'stage.txt': b'old', 'deleted.txt': b'O',
              'deleting.txt': b'O', 'both.txt': b'first', '不得披露.secret': b'P'}
    staged = dict(before, **{'stage.txt': b'new', 'new.txt': b'N', 'both.txt': b'second'})
    del staged['deleting.txt']
    head = repository(root, before, staged, digest, version)
    for name, data in staged.items():
        if name != 'deleted.txt':
            write(root / name, data)
    write(root / 'both.txt', b'first')
    write(root / 'src/main.py', b'bbb')  # 同长，不能只按体积判断
    write(root / '本地报告.docx')
    write(root / '.git/config', '[remote "origin"]\nurl = https://alice:不得泄露@git.example/team/project.git?x=不得泄露#fragment')
    result = manifest(root)
    git = result['git']
    assert git['head'] == head and git['remote'] == 'https://git.example/team/project.git'
    assert not git['gaps'] and '待核实' in git['unpushed']
    assert result['local_only'] == ['本地报告.docx']
    actual = {e['path']: e['status'] for e in git['changes']}
    assert set(actual) == {'stage.txt', 'both.txt', 'src/main.py', 'new.txt', 'deleted.txt', 'deleting.txt'}
    assert '已暂存修改' == actual['stage.txt'] and '已暂存新增' == actual['new.txt']
    assert '已暂存删除' in actual['deleting.txt'] and '本地缺失' in actual['deleted.txt']
    assert actual['src/main.py'] == '本地内容差异'
    assert '已暂存修改' in actual['both.txt'] and '本地内容差异' in actual['both.txt']
    rows = {e['path']: e for e in result['files']}
    assert '核实远端' in rows['same.py']['suggestion']
    assert '另行携带' in rows['stage.txt']['suggestion']
    assert '另行携带' in rows['本地报告.docx']['suggestion']
    assert result == inventory(root)


@pytest.mark.parametrize('url,expected', [
    ('https://alice:pa%40ss@git.example:443/org/repo.git?key=abc#fff', 'https://git.example:443/org/repo.git'),
    ('git@host.example:team/repo.git', 'host.example:team/repo.git'),
    ('ssh://custom@host.example:22/team/repo.git', 'ssh://host.example:22/team/repo.git'),
    ('git://example.org/a/b.git', 'git://example.org/a/b.git'),
    ('file:///Users/不得泄露/repo.git', None), ('/home/alice/repo.git', None),
    ('../other.git', None), ('ext::evil %S', None), ('file:some/local.git', None),
    ('https://git.example/ghp_1234567890abcdef/repo.git', None),
    ('https://git.example/org/repo;access_token=abc', None),
    ('https://git.example/a%2Fb/repo.git', None), ('ssh://host/../../Users/alice', None),
    ('https://git.example/team/secret-repo.git', None),
])
def test_origin_safe_or_omitted(root, url, expected):
    git = root / '.git'
    write(git / 'config', '[include]\n path = /不得读取\n[core]\n fsmonitor = evil\n'
          '[remote "origin"]\n pushurl = https://不得泄露@private\n url = "' + url + '"\n')
    write(git / 'HEAD', 'f' * 40 + '\n')
    result = manifest(root)['git']
    assert result['remote'] == expected and result['head'] == 'f' * 40


def test_packed_refs_and_unavailable_tree_do_not_claim_clean_or_pushed(root):
    files = {'local.txt': b'original'}
    repository(root, files, files)
    write(root / 'local.txt', 'modified')
    git = root / '.git'
    write(git / 'HEAD', 'ref: refs/heads/feature/topic\n')
    write(git / 'packed-refs', 'a' * 40 + ' refs/heads/feature/topic\n')
    result = manifest(root)['git']
    assert result['head'] == 'a' * 40 and '待核实' in result['unpushed']
    assert '暂存改动待核实' in str(result['gaps'])
    assert result['changes'] == [{'path': 'local.txt', 'status': '本地内容差异'}]


def test_git_paths_never_bypass_workspace_or_links(root):
    entries = {'普通.md': b'abc', 'other/不得列出.csv': b'a', 'alias/不得列出.md': b'b',
               'cache/不得出现': b'c', '.agent-workflow/不得出现': b'd', '不得访问.key': b'e'}
    repository(root, entries, entries)
    write(root / 'other/.agent-workflow/x.md')
    write(root / 'other/不得列出.csv')
    (root / 'alias').symlink_to(root.parent)
    write(root / '普通.md', b'abc')
    result = manifest(root)
    assert [row['path'] for row in result['files']] == ['普通.md']
    assert not result['git']['changes']


def test_malformed_git_and_links_never_expose_config_or_follow_refs(root):
    git = root / '.git'
    outside = root.parent / '外部'
    write(outside / 'heads/main', 'a' * 40)
    config = write(outside / 'config', '[remote "origin"]\n url = https://example.com/repo')
    write(git / 'HEAD', 'ref: refs/heads/main')
    (git / 'refs').symlink_to(outside)
    (git / 'config').symlink_to(config)
    write(git / 'index', b'DIRCbad index')
    write(root / '本地.docx')
    result = manifest(root)
    assert result['git']['head'] is result['git']['remote'] is None
    assert '索引不可用' in str(result['git']['gaps']) and result['local_only'] == ['本地.docx']
    write(git / 'HEAD', 'ref: refs/heads/../../../外部/heads/main')
    assert manifest(root)['git']['head'] is None


def test_directory_switch_during_walk_invalidates_report(root, monkeypatch):
    folder = root / '成果'
    write(folder / '文件.txt')
    outside = write(root.parent / '外部/文件.txt')
    original = os.listdir

    def switch(path):
        names = original(path)
        if '文件.txt' in names:
            folder.rename(root / '旧目录')
            folder.symlink_to(outside.parent)
        return names

    monkeypatch.setattr(os, 'listdir', switch)
    with pytest.raises((ValueError, OSError)) as exc:
        inventory(root)
    assert str(root) not in str(exc.value)


def test_path_through_link_before_root_is_unsafe(root):
    write(root / '子目录/文件.txt')
    alias = root.parent / '别名'
    alias.symlink_to(root)
    with pytest.raises((ValueError, OSError)):
        safe_external(alias / '子目录', '文件.txt')
    with pytest.raises((ValueError, OSError)):
        inventory(alias / '子目录')


def test_tracked_large_file_pending_without_read_or_claim_of_modification(root, monkeypatch):
    data = {'data.csv': b'content'}
    repository(root, data, data)
    with (root / 'data.csv').open('wb') as stream:
        stream.truncate(64 << 20)
    original = os.open

    def deny_content(path, *args, **kwargs):
        assert Path(path).name != 'data.csv'
        return original(path, *args, **kwargs)

    monkeypatch.setattr(os, 'open', deny_content)
    result = manifest(root)
    assert result['total_bytes'] == 64 << 20
    assert not result['git']['changes'] and not result['local_only']
    assert result['git']['pending'][0]['path'] == 'data.csv'
    assert '待核实' in result['files'][0]['status']


@pytest.mark.parametrize('damage', ['checksum', 'version', 'truncated', 'split'])
def test_unusable_index_still_compares_to_head_without_claiming_staging(root, damage):
    original = {'main.py': b'first'}
    repository(root, original, original)
    write(root / 'main.py', b'local')
    path = root / '.git/index'
    raw = path.read_bytes()[:-20]
    if damage == 'checksum':
        path.write_bytes(raw + bytes(20))
    else:
        if damage == 'version':
            raw = raw[:4] + struct.pack('>I', 4) + raw[8:]
        elif damage == 'split':
            raw += b'link' + bytes(4)
        else:
            raw = raw[:14]
        path.write_bytes(raw + hashlib.sha1(raw).digest())
    result = manifest(root)
    assert '索引不可用' in str(result['git']['gaps'])
    assert result['git']['changes'] == [{'path': 'main.py', 'status': '本地内容差异'}]
    assert not result['local_only']
