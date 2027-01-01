"""逐项核对 RC 联合验收清单、完整回归与包外实测材料。"""
import argparse
from collections import Counter, defaultdict
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from experiments.frontier import validation_gate, validation_run

CATALOG = validation_gate.DEFAULT_INPUT.with_name('rc_matrix.tsv')
# 独立清点，避免删除整行、整组或把双端实测改为自动后仍通过。
ENVIRONMENTS = {'自': '自动', '包': '包外', '客': '客户端', '双': '双端', '旧': '历史包', '试': '试用'}
PLAN = ('客自', '客包自客', '客客客客', '包包', '客客试', '双双双', '自自包包包双自', '包包自', '自包', '包包自',
        '自包包', '包包自包', '包自包', '自包', '包包试', '包旧旧旧', '包包自包包', '客客客', '客客双', '客客包自')
REQUIRED = {f'V{group:02}.{index:02}': ENVIRONMENTS[env] for group, plan in enumerate(PLAN, 1)
            for index, env in enumerate(plan, 1)}


def collect():
    """独立重采集，不能从待审报告推导应有的参数集合。"""
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', AGENT_WORKFLOW_AUTO_REGISTER='0')
    env.pop('PYTEST_ADDOPTS', None)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'collection.json'
        command = [sys.executable, '-B', '-m', 'pytest', *validation_run.SUITE, '--collect-only', '-q',
                   '-p', 'no:cacheprovider', '-p', 'experiments.frontier.validation_run',
                   '--validation-report', str(path)]
        result = subprocess.run(command, cwd=validation_run.ROOT, env=env, capture_output=True, encoding='utf-8')
        if result.returncode:
            raise ValueError('独立采集失败，退出码 ' + str(result.returncode) + '\n' + (result.stdout + result.stderr)[-1500:])
        data = json.loads(path.read_bytes())
    nodes = data['collected']
    if (data['scope'] != validation_run.SUITE or data['excluded'] or not data['source_unchanged']
            or not nodes or len(nodes) != len(set(nodes))):
        raise ValueError('独立采集范围异常、源码变化或有重复节点')
    return nodes


def expand(nodes, path=CATALOG):
    functions = defaultdict(list)
    for node in nodes:
        functions[node.partition('[')[0]].append(node)
    cases = {}
    with path.open(encoding='utf-8', newline='') as stream:
        rows = csv.DictReader(stream, delimiter='\t')
        if rows.fieldnames != ['id', 'environment', 'action', 'expected', 'tests']:
            raise ValueError('验收清单列不匹配')
        for row in rows:
            key, env = row['id'], row['environment']
            if (None in row or not all(v and v.strip() for v in row.values()) or key in cases
                    or key not in REQUIRED or REQUIRED[key] != env):
                raise ValueError('场景重复、环境不符或字段不完整：' + str(key))
            refs = [] if row['tests'] == '-' else row['tests'].split()
            if (not refs and env == '自动') or len(refs) != len(set(refs)):
                raise ValueError(key + ' 自动映射缺失或重复')
            for ref in refs:
                if ref not in functions:
                    raise ValueError(key + ' 未采集到完整测试函数：' + ref)
            row['tests'] = [n for ref in refs for n in functions[ref]]
            cases[key] = row
    missing = REQUIRED.keys() - cases.keys()
    if missing:
        raise ValueError('验收清单缺项：' + ', '.join(sorted(missing)))
    return cases


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError('实测记录有重复字段')
    return record


def check_observation(path, case, run_id, package):
    if path.is_symlink() or not path.is_file():
        return '缺少普通文件实测记录'
    try:
        record = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_fields)
    except (ValueError, OSError):
        return '实测记录不可读'
    bound = dict(id=case['id'], environment=case['environment'], run_id=run_id, package_sha256=package)
    if not isinstance(record, dict) or any(record.get(k) != v for k, v in bound.items()):
        return '场景、环境、运行或包摘要不符'
    fields = ['setup', 'input', 'output', 'changes', 'review']
    if case['environment'] == '客户端':
        fields.append('session')
    if case['environment'] == '双端':
        fields.extend(['codex_session', 'dsh_session'])
    if case['environment'] == '历史包':
        fields.extend(['1.4.0', '1.4.0-beta.5', '2.0.0-beta.1'])
    for field in fields:
        if not isinstance(record.get(field), str) or not record[field].strip():
            return '缺少实测字段 ' + field
    if case['environment'] == '双端' and record['codex_session'].strip() == record['dsh_session'].strip():
        return '双端会话引用重复'
    if record.get('result') != 'passed':
        return '实测未通过'
    return None


def audit(cases, nodes, run, directory, package, require_services=False):
    errors = []
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('实测记录目录不存在或为链接')
    if not re.fullmatch('[0-9a-f]{64}', package):
        raise ValueError('需独立提供候选包 SHA-256')
    expected, actual = set(nodes), set(run['collected'])
    for label, diff in [('漏采', expected - actual), ('额外采集', actual - expected)]:
        errors.extend(label + ' ' + node for node in sorted(diff))
    for node in run['skips']:
        if require_services or validation_run.node_group(node) != 'service':
            errors.append('不允许跳过 ' + node)
    for key, case in cases.items():
        for node in case['tests']:
            if run['results'].get(node) != 'passed':
                errors.append(key + ' 映射未通过 ' + node)
        if case['environment'] not in ('自动', '试用'):
            error = check_observation(directory / (key + '.json'), case, run['run_id'], package)
            if error:
                errors.append(key + ' ' + error)
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description='核对 V01–V20 验收映射或检查本轮材料')
    modes = parser.add_subparsers(dest='mode', required=True)
    modes.add_parser('catalog', help='独立采集并展开清单，不判准入')
    check = modes.add_parser('check', help='核对完整报告、登记簿门槛及逐项实测记录')
    check.add_argument('--report', required=True, help='双目录运行报告')
    check.add_argument('--report-sha256', required=True, help='可信运行日志中的报告摘要')
    check.add_argument('--gate', required=True, type=Path, help='登记簿门槛输入')
    check.add_argument('--observations', required=True, type=Path, help='逐项脱敏实测记录目录')
    check.add_argument('--package-sha256', required=True, help='独立验包后的候选归档摘要')
    check.add_argument('--require-services', action='store_true', help='服务专项也不得跳过')
    args = parser.parse_args(argv)
    result = {'mode': args.mode, 'errors': []}
    try:
        nodes = collect()
        cases = expand(nodes)
        result.update(collected=len(nodes), cases=len(cases), environments=Counter(c['environment'] for c in cases.values()),
                      mapped=len({n for c in cases.values() for n in c['tests']}),
                      trial=[k for k, c in cases.items() if c['environment'] == '试用'],
                      manual_only=[k for k, c in cases.items() if not c['tests']])
        if args.mode == 'catalog':
            result['matrix'] = cases
        else:
            run = validation_run.read_report(args.report, args.report_sha256)
            result.update(run_id=run['run_id'], package_sha256=args.package_sha256, groups=run['group_summary'])
            result['errors'] = audit(cases, nodes, run, args.observations, args.package_sha256, args.require_services)
            gate = validation_gate.evaluate_input(validation_gate.load_gate_input(args.gate), evidence_dir=args.gate.parent,
                                                  report_path=args.report, report_sha256=args.report_sha256)
            if not gate['ready']:
                result['errors'].extend(gate['reasons'])
    except (OSError, ValueError) as exc:
        result['errors'].append(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if result['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
