"""收口和升级共用的 Markdown 行边界。只在能确定归属的正文行识别标记。"""
import io
import re


def source_lines(text):
    # 仅按 CR、LF 和 CRLF 分行，保留原始偏移。Unicode 分隔符属于正文。
    return io.StringIO(text, newline='').readlines()


def visible_lines(lines):
    """返回正文行号及文本。跳过代码示例和多行注释，边界不明时停止自动处理。"""
    fence = html_end = None
    for index, raw in enumerate(lines):
        line = raw.rstrip('\r\n')
        if index == 0:
            line = line.lstrip('\ufeff')
        if html_end:
            if html_end in line.lower():
                html_end = None
            continue
        if fence:
            if re.fullmatch(r' {0,3}' + fence[0] + '{' + str(len(fence)) + r',}[ \t]*', line):
                fence = None
            continue
        opening = re.match(r' {0,3}(`{3,}(?!`)(?=[^`]*$)|~{3,})', line)
        if opening:
            fence = opening[1]
            continue
        if re.match(r' {4}| {0,3}\t', line):
            continue
        tag = re.match(r' {0,3}<(pre|code|textarea|script|style|details)(?=[\s>]|$)', line, re.I)
        if tag:
            closing = '</' + tag[1].lower() + '>'
            if closing not in line.lower():
                html_end = closing
        elif line.lstrip().startswith('<!--') and '-->' not in line:
            html_end = '-->'
        else:
            yield index, line
    if fence or html_end:
        raise ValueError('示例或注释未闭合，请人工核对受管标记')
