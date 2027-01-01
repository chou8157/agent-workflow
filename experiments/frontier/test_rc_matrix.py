"""合成反例只校验门槛，不产生候选验收证明。"""
import json

import pytest

from experiments.frontier import rc_matrix as rc


@pytest.fixture(scope='module')
def nodes():
    return rc.collect()


def test_catalog_expands_all_parameters(nodes):
    cases = rc.expand(nodes)
    assert {key[:3] for key in cases} == {f'V{n:02}' for n in range(1, 21)}
    assert {k for k, c in cases.items() if c['environment'] == '试用'} == {'V05.03', 'V15.03'}
    prefix = 'experiments/frontier/test_recoverable_closeout.py::test_process_interruption_and_retry['
    expected = {prefix + step + ']' for step in ('receipt', 'progress', 'status', 'validation', 'state', 'response')}
    assert expected <= set(cases['V07.03']['tests'])
    assert all(rc.validation_run.node_group(n) == 'regular' for c in cases.values() for n in c['tests'])


@pytest.mark.parametrize('change', ['missing', 'duplicate', 'lower', 'unknown', 'partial', 'empty'])
def test_catalog_rejects_incomplete_mapping(nodes, tmp_path, change):
    rows = rc.CATALOG.read_text(encoding='utf-8').splitlines()
    if change == 'missing':
        rows.pop()
    elif change == 'duplicate':
        rows.append(rows[1])
    elif change == 'lower':
        rows[1] = rows[1].replace('客户端', '自动')
    else:
        row = rows[2].split('\t')
        row[-1] = {'unknown': 'test_typo', 'partial': row[-1].split()[0] + '[one]', 'empty': '-'}[change]
        rows[2] = '\t'.join(row)
    path = tmp_path / 'bad.tsv'
    path.write_text('\n'.join(rows), encoding='utf-8')
    with pytest.raises(ValueError):
        rc.expand(nodes, path)


PACKAGE = 'a' * 64


def observation(case):
    return dict(id=case['id'], environment=case['environment'], run_id='probe', package_sha256=PACKAGE,
                setup='合成夹具', input='输入样本', output='脱敏样本', changes='无变化', review='核对样本',
                result='passed', codex_session='C', dsh_session='D', session='A',
                **{'1.4.0': '甲', '1.4.0-beta.5': '乙', '2.0.0-beta.1': '丙'})


@pytest.mark.parametrize('key,field,value', [
    ('V06.01', 'environment', '模拟'), ('V06.01', 'dsh_session', ' C '), ('V06.01', 'output', '  '),
    ('V03.03', 'id', 'V03.04'), ('V03.03', 'session', None), ('V18.03', 'run_id', 'old'),
    ('V16.02', '1.4.0-beta.5', ''), ('V16.03', 'result', 'partial'), ('V07.04', 'package_sha256', 'b' * 64),
])
def test_observation_binding(nodes, tmp_path, key, field, value):
    case = rc.expand(nodes)[key]
    path = tmp_path / (key + '.json')
    record = observation(case)
    path.write_text(json.dumps(record), encoding='utf-8')
    assert rc.check_observation(path, case, 'probe', PACKAGE) is None
    record[field] = value
    path.write_text(json.dumps(record), encoding='utf-8')
    assert rc.check_observation(path, case, 'probe', PACKAGE)


def test_combined_evidence_requires_every_observation(nodes, tmp_path):
    cases = rc.expand(nodes)
    run = dict(run_id='probe', collected=nodes, results=dict.fromkeys(nodes, 'passed'), skips={})
    errors = rc.audit(cases, nodes, run, tmp_path, PACKAGE)
    required = {k for k, c in cases.items() if c['environment'] not in ('自动', '试用')}
    assert {e.split()[0] for e in errors} == required
    for key in required:
        (tmp_path / (key + '.json')).write_text(json.dumps(observation(cases[key])), encoding='utf-8')
    assert rc.audit(cases, nodes, run, tmp_path, PACKAGE) == []
    path = tmp_path / 'V03.03.json'
    path.rename(tmp_path / 'other.json')
    path.symlink_to(tmp_path / 'other.json')
    assert rc.audit(cases, nodes, run, tmp_path, PACKAGE) == ['V03.03 缺少普通文件实测记录']


def test_missing_parameter_and_unmapped_skip_are_blocking(nodes, tmp_path):
    case = rc.expand(nodes)['V01.02']
    missing, failed = case['tests'][:2]
    service = next(n for n in nodes if rc.validation_run.node_group(n) == 'service')
    other = next(n for n in nodes if rc.validation_run.node_group(n) == 'research')
    run = dict(collected=nodes, results=dict.fromkeys(nodes, 'passed'), skips={service: '专项'})
    run['results'][service] = 'skipped'
    cases = {case['id']: case}
    assert not rc.audit(cases, nodes, run, tmp_path, PACKAGE)
    assert rc.audit(cases, nodes, run, tmp_path, PACKAGE, True) == ['不允许跳过 ' + service]
    run['collected'] = [n for n in nodes if n != missing] + ['extra']
    del run['results'][missing]
    run['results'][failed] = 'failed'
    run['skips'][other] = '未经允许'
    run['results'][other] = 'skipped'
    errors = rc.audit(cases, nodes, run, tmp_path, PACKAGE)
    assert set(errors) == {'漏采 ' + missing, '额外采集 extra', '不允许跳过 ' + other,
                           'V01.02 映射未通过 ' + missing, 'V01.02 映射未通过 ' + failed}


def test_duplicate_results_cannot_hide_a_failure(tmp_path):
    case = dict(id='V02.02', environment='包外')
    path = tmp_path / 'V02.02.json'
    path.write_text('{"result":"failed",' + json.dumps(observation(case))[1:], encoding='utf-8')
    assert rc.check_observation(path, case, 'probe', PACKAGE) == '实测记录不可读'
