"""只读筛查普通 XLSX 的 XML 部件。只看内存中的原件，绝不解包到磁盘或打开链接。"""
from __future__ import annotations

from io import BytesIO
import posixpath
import re
import stat
import struct
from urllib.parse import unquote
from xml.parsers import expat
import zipfile
import zlib

from workspace_archive import MAX_FILE_BYTES, validate_path

MAX_PARTS = 1024
MAX_DEPTH = 64
MAX_EXPANDED = MAX_FILE_BYTES
_TYPES = 'http://schemas.openxmlformats.org/package/2006/content-types|'
_RELS = 'http://schemas.openxmlformats.org/package/2006/relationships|'
_SHEET = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main|'
_OFFICE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
_BOOK = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml'
_PAGE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml'
_REQUIRED = {'[Content_Types].xml': _TYPES + 'Types', '_rels/.rels': _RELS + 'Relationships',
             'xl/workbook.xml': _SHEET + 'workbook', 'xl/_rels/workbook.xml.rels': _RELS + 'Relationships'}
_ESCAPE = re.compile(r'_x([0-9a-fA-F]{4})_')


class UncheckedWorkbook(ValueError):
    """仅传递固定原因，不带出源文件名、正文或解析器异常。"""


def _unsupported(*args):
    raise UncheckedWorkbook('工作簿含不支持的部件、声明或嵌套内容')


def _parts(package, count):
    entries = package.infolist()
    if len(entries) != count:
        raise UncheckedWorkbook('工作簿成员清单不一致')
    if len(entries) > MAX_PARTS or sum(e.file_size for e in entries) > MAX_EXPANDED:
        raise UncheckedWorkbook('工作簿成员数或展开体积超限')
    names = set()
    for entry in entries:
        try:
            name = validate_path(entry.filename)
        except ValueError:
            raise UncheckedWorkbook('工作簿部件路径无效') from None
        if entry.flag_bits & 1:
            raise UncheckedWorkbook('工作簿已加密')
        if (entry.orig_filename != name or name.casefold() in names or entry.comment
                or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)
                or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or not name.endswith(('.xml', '.rels'))):
            _unsupported()
        names.add(name.casefold())
    if not _REQUIRED.keys() <= set(package.namelist()):
        raise UncheckedWorkbook('工作簿缺少必要部件')
    return entries


def _check_part(name, data, members, check, found, sheets, relations):
    """流式检查文本、属性、批注、公式和关系，同时拼回富文本分段。"""
    parser = expat.ParserCreate(namespace_separator='|')
    parser.buffer_text = True
    parser.StartDoctypeDeclHandler = parser.ProcessingInstructionHandler = _unsupported
    parser.ExternalEntityRefHandler = _unsupported
    stack, text, rich = [], [], []
    rich_parent = None
    declarations = set()

    def screen(value):
        if value:
            check(value)
            if '_x' in value:
                check(_ESCAPE.sub(lambda m: chr(int(m[1], 16)), value))

    def flush():
        if text:
            value = ''.join(text)
            text.clear()
            screen(value)
            if rich_parent and stack[-1] == 't':
                rich.append(value)

    def start(tag, attrs):
        nonlocal rich_parent
        flush()
        if len(stack) >= MAX_DEPTH:
            raise UncheckedWorkbook('工作簿 XML 嵌套超限')
        if not stack:
            required = _REQUIRED.get(name)
            if required and tag != required:
                _unsupported()
            if name.startswith('xl/worksheets/') and tag == _SHEET + 'worksheet':
                found.add(name)
        local = tag.rsplit('|', 1)[-1]
        if name == 'xl/workbook.xml' and tag == _SHEET + 'sheet':
            ref = attrs.get(_OFFICE + '|id')
            if not ref or ref in sheets or stack != ['workbook', 'sheets']:
                raise UncheckedWorkbook('工作簿工作表引用无效')
            sheets.add(ref)
        stack.append(local)
        if name in ('_rels/.rels', 'xl/_rels/workbook.xml.rels') and len(stack) > 1:
            ref = attrs.get('Id')
            if (len(stack) != 2 or tag != _RELS + 'Relationship' or not ref or ref in declarations
                    or not attrs.get('Target') or not attrs.get('Type')):
                raise UncheckedWorkbook('工作簿关系声明无效或重复')
            declarations.add(ref)
        if name == '[Content_Types].xml' and len(stack) > 1:
            field = {_TYPES + 'Override': 'PartName', _TYPES + 'Default': 'Extension'}.get(tag)
            part_name = attrs.get(field, '').casefold()
            if len(stack) != 2 or not part_name or part_name in declarations or not attrs.get('ContentType'):
                raise UncheckedWorkbook('工作簿类型声明无效或重复')
            declarations.add(part_name)
        if local in ('is', 'si', 'text') and rich_parent is None:
            rich_parent = len(stack)
        for key, value in attrs.items():
            # 只豁免确实指向包内成员的两个结构字段。外部引用仍按正文筛查。
            if name == '[Content_Types].xml' and tag == _TYPES + 'Override' and key == 'PartName':
                if not value.startswith('/') or value[1:] not in members:
                    raise UncheckedWorkbook('工作簿部件清单不一致')
                if value == '/xl/workbook.xml' and attrs.get('ContentType') == _BOOK:
                    found.add('workbook')
                if attrs.get('ContentType') == _PAGE:
                    found.add('sheet:' + value[1:])
                continue
            if name.endswith('.rels') and tag == _RELS + 'Relationship' and key == 'Target':
                target = unquote(value, errors='strict')
                if attrs.get('TargetMode', 'Internal') == 'Internal':
                    base = posixpath.dirname(posixpath.dirname(name))
                    part = posixpath.normpath(posixpath.join(base, target)).lstrip('/')
                    if (part not in members or target.startswith('//') or
                            (target.startswith('/') and target != '/' + part)):
                        raise UncheckedWorkbook('工作簿内部引用无效')
                    if (name == '_rels/.rels' and part == 'xl/workbook.xml'
                            and attrs.get('Type') == _OFFICE + '/officeDocument'):
                        if 'root' in found:
                            raise UncheckedWorkbook('工作簿根关系重复')
                        found.add('root')
                    if name == 'xl/_rels/workbook.xml.rels' and attrs.get('Type') == _OFFICE + '/worksheet':
                        relations[attrs['Id']] = part
                    continue
                screen(target)
            screen(key.rsplit('|', 1)[-1] + '=' + value)

    def end(tag):
        nonlocal rich_parent
        flush()
        if rich_parent == len(stack):
            screen(''.join(rich))
            rich.clear()
            rich_parent = None
        stack.pop()

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler, parser.CommentHandler = text.append, screen
    parser.StartNamespaceDeclHandler = lambda prefix, uri: screen(uri)
    parser.Parse(data, True)


def check_workbook(raw, check):
    # 限制中心目录后才让 ZipFile 构造对象。拒绝拼接包、ZIP64 和不透明的归档注释。
    if raw.startswith(b'\xd0\xcf\x11\xe0'):
        raise UncheckedWorkbook('工作簿已加密或采用不支持的旧格式')
    if not raw.startswith(b'PK\x03\x04') or raw[-22:-18] != b'PK\x05\x06':
        raise UncheckedWorkbook('工作簿格式不支持或已损坏')
    count, size, offset, comment = struct.unpack_from('<HIIH', raw, len(raw) - 12)
    if count > MAX_PARTS or size > 1024 * 1024:
        raise UncheckedWorkbook('工作簿成员数或目录体积超限')
    if comment or offset + size != len(raw) - 22:
        raise UncheckedWorkbook('工作簿目录无效')
    try:
        with zipfile.ZipFile(BytesIO(raw)) as package:
            entries = _parts(package, count)
            members = set(package.namelist())
            found, sheets, relations = set(), set(), {}
            for entry in entries:
                check(entry.filename)
                _check_part(entry.filename, package.read(entry), members, check, found, sheets, relations)
            # ZIP 成员顺序不固定。逐张核对工作簿引用、关系、内容类型和工作表根元素。
            targets = {relations.get(ref) for ref in sheets}
            if (not {'root', 'workbook'} <= found or not sheets or len(targets) != len(sheets)
                    or any(not part or part not in found or 'sheet:' + part not in found for part in targets)):
                raise UncheckedWorkbook('工作簿声明或工作表引用不完整')
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, zlib.error, expat.ExpatError,
            UnicodeError, LookupError, EOFError, struct.error):
        raise UncheckedWorkbook('工作簿损坏或编码不支持') from None
