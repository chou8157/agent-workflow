#!/usr/bin/env python3
"""工作空间备份和迁移命令。预览默认只读，不自动登记，不执行归档中的指令。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.dont_write_bytecode = True

from workspace_archive import ArchiveLimit
import workspace_backup
import workspace_coverage as coverage
import workspace_restore
import workspace_store


def parser():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = cli.add_subparsers(dest='command', required=True, title='操作')
    for name, help_text in [('global', '查看或切换全局开关，不授予备份权限'), ('policy', '查看或设置单空间策略'),
                            ('candidates', '只列指定目录内现有的直接子文件，不读成果正文'),
                            ('backup', '检查获准的日常备份，失败后可单独重试'), ('history', '核对日常快照'),
                            ('export', '预览或生成独立归档'), ('inspect', '离线核验和只读查阅归档'),
                            ('restore', '在新路径恢复完整工作流'), ('import', '向相同身份的工作空间补入完整项')]:
        sub = commands.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)
        if name == 'global':
            sub.add_argument('mode', choices=('on', 'off'), nargs='?')
            continue
        if name in ('policy', 'candidates', 'history', 'backup', 'export'):
            sub.add_argument('root', type=Path, help='工作空间根目录')
        if name in ('candidates', 'policy'):
            sub.add_argument('--directory', required=name == 'candidates', help='获准列出直接成员的根相对目录')
            sub.add_argument('--type', dest='types', choices=('md', 'xlsx'), action='append',
                             required=name == 'candidates', help='本次允许列出的类型，可重复')
        if name == 'history':
            sub.add_argument('--file', help='仅核对指定相对路径在日常包内的版本')
        if name in ('export', 'inspect', 'restore', 'import'):
            sub.add_argument('path', type=Path, help='独立归档文件')
        if name in ('restore', 'import'):
            sub.add_argument('target', type=Path, help='目标工作空间根目录')
            sub.add_argument('--trust', action='store_true', help='已独立核实来源与本次恢复权限')
        if name == 'inspect':
            sub.add_argument('--read', help='查看选定的包内 Markdown 相对路径')
        if name in ('export', 'import', 'restore'):
            sub.add_argument('--apply', help='执行已核对的预览指纹')
            sub.add_argument('--stopped', action='store_true', help='已核实相关写入端停写')
        if name in ('export', 'import'):
            sub.add_argument('--item', action='append', dest='items', help='显式选择工作项，可重复')
            sub.add_argument('--retain', action='store_true', help='已获准按清单保留独立归档或目标保护点')
        if name == 'export':
            sub.add_argument('--external', action='append', default=[], help='获准选入的根相对文件，可重复')
            sub.add_argument('--inventory', action='store_true', help='已获准盘点根内其他成果与本地 Git 信息')
        if name in ('export', 'import', 'policy'):
            sub.add_argument('--grant', action='append', default=[], dest='grants', help='获准的附加范围，可重复。限期原件仅核验用 verify-expiring:清单行摘要:根相对路径，须另获许可')
        if name == 'policy':
            sub.add_argument('--selection', help='candidates 返回的清单指纹，须复用相同目录和类型')
            sub.add_argument('--pick', dest='picks', action='append', help='已获准预检的候选序号，可重复，全部用 all')
            sub.add_argument('--file', action='append', dest='files', default=[], help='预览持续保护指定文件的后续版本，可重复，须列全')
            sub.add_argument('--file-paths', action='append', default=[], help='另允许指定成果正文含绝对路径，须配合 --grant paths')
            sub.add_argument('--apply', help='确认持续保护预览，须同时使用 --authorize')
            sub.add_argument('--remove-file', action='append', dest='remove_files', default=[], help='单独撤销指定文件的后续复制许可，可重复')
            sub.add_argument('--mode', choices=('on', 'off', 'inherit'), help='独立开、关或继承全局')
            sub.add_argument('--authorize', action='store_true', help='已获准在本机私有目录备份核心和选定附加范围')
            sub.add_argument('--revoke', action='store_true', help='停止后续复制，保留已有归档')
            sub.add_argument('--retention', choices=('rotate', 'keep'), help='按 3+2 轮换或手工清理')
    return cli


def execute(argv):
    args = vars(parser().parse_args(argv))
    command = args.pop('command')
    if command == 'global':
        return dict(enabled=workspace_store.global_policy(**args),
                    notice='全局开关仅影响继承者。请用 policy 确认单空间许可，未自动盘点或复制成果。')
    if command == 'candidates':
        from workspace_files import candidates
        return candidates(**args)
    if command == 'policy':
        batch = {k: args.pop(k) for k in ('directory', 'types', 'selection', 'picks')}
        if any(v is not None for v in batch.values()):
            args['batch'] = batch
        if args['apply'] is None and not any(v for k, v in args.items() if k != 'root'):
            config = workspace_store.policy(args['root'])
        else:
            config = workspace_store.configure(**args)
        if config.get('status') == 'preview':
            return config
        result = dict(config, coverage=coverage.settings(config))
        if args['remove_files'] or args['revoke']:
            result['notice'] = '已停止相应范围的后续复制。已有副本仍按原许可保留，可用 history --file 核对。'
        return result
    if command == 'history':
        name = args.pop('file')
        entries = workspace_backup.history(**args)
        if name is not None:
            from workspace_files import versions
            found = versions(entries, name)
            return dict(found, coverage=coverage.history(entries, found))
        return dict(entries=entries, coverage=coverage.history(entries))
    if command == 'import' and not args['items']:
        args['items'] = []
    action = {'export': workspace_backup.export, 'inspect': workspace_restore.inspect,
              'restore': workspace_restore.restore, 'import': workspace_restore.incremental,
              'backup': workspace_backup.backup}[command]
    if command == 'export':
        args['output'] = args.pop('path')
    return action(**args)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        repeatable = {'--grant', '--item', '--external', '--remove-file', '--file-paths', '--type', '--pick'}
        if argv[:1] == ['policy']:
            repeatable.add('--file')
        single = [s.split('=')[0] for s in argv if s.startswith('--') and s.split('=')[0] not in repeatable]
        if len(single) != len(set(single)):
            raise ValueError('同一选项重复，请明确唯一操作范围')
        result = execute(argv)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ArchiveLimit, workspace_backup.RetentionUnverified) as exc:
        result = dict(status='error', reason=exc.code, message=str(exc))
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        message = str(exc) if type(exc) == ValueError else '文件、路径、权限或清单无效，请重新核对'
        result = dict(status='error', message=message)
    if argv[:1] == ['backup']:
        result['coverage'] = coverage.skipped('failed')
    print(json.dumps(result, ensure_ascii=False), file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
