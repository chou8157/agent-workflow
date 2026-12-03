"""1.3.0 发行验收：只接受显式旧/新包和新的临时根目录，不操作真实安装。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old', type=Path, required=True)
    p.add_argument('--new', type=Path, required=True)
    p.add_argument('--root', type=Path, required=True)
    a = p.parse_args()
    a.root.mkdir(parents=True, exist_ok=False)
    environment = dict(os.environ)
    environment.pop('PYTHONPATH', None)
    results = {'python': sys.version, 'commands': [], 'assertions': {}}

    def run(script, *args, expected=0):
        command = [sys.executable, '-B', str(script)] + [str(x) for x in args]
        r = subprocess.run(command, cwd=a.root, env=environment, capture_output=True, text=True)
        results['commands'].append({'command': command, 'exit_code': r.returncode,
                                    'stdout': r.stdout, 'stderr': r.stderr})
        assert r.returncode == expected, (command, r.returncode, r.stdout, r.stderr)
        return r.stdout

    def package_call(package, *args):
        output = run(package / 'scripts/release_package.py', *args)
        return json.loads(output[output.index('{'):])

    try:
        for package in (a.old, a.new):
            package_call(package, 'verify', package)
        before_old, before_new = hashes(a.old), hashes(a.new)
        fresh = a.root / 'fresh-skills'
        package_call(a.new, 'install', a.new, '--skills-root', fresh)
        package_call(a.new, 'verify', fresh / 'agent-workflow')
        fresh_before = hashes(fresh)
        package_call(a.new, 'install', a.new, '--skills-root', fresh)
        assert hashes(fresh) == fresh_before
        results['assertions']['fresh_install_repeat_unchanged'] = True

        install_root = a.root / 'update-skills'
        package_call(a.old, 'install', a.old, '--skills-root', install_root)
        installed = install_root / 'agent-workflow'
        old_install = hashes(installed)
        scripts = installed / 'scripts'
        project = a.root / 'projects' / 'custom-project'
        run(scripts / 'scaffold_workflow.py', project, '--profile', 'standard')
        run(scripts / 'task_context.py', project, 'create', 'W-release-check', '--title', '发行验收旧任务')
        item = project / '.agent-workflow/30-records/work-items/W-release-check'
        evidence = item / 'progress/fixture.md'
        evidence.write_text('# 临时验收\n已执行旧包初始化和任务创建。\n', encoding='utf-8')
        run(scripts / 'frontier/light_cli.py', 'record', '--project', project, '--item', 'W-release-check',
            '--date', '2026-12-03', '--summary', '完成旧包临时初始化', '--status', 'completed',
            '--evidence', evidence.relative_to(project), '--line-start', 2, '--line-end', 2)
        for target in (project / '.agent-workflow/.capabilities.json', item / '.state.json'):
            data = json.loads(target.read_text()); data['release_custom_extension'] = {'preserve': '中文元数据'}
            target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        with (project / 'AGENTS.md').open('a', encoding='utf-8') as f:
            f.write('\n## 自定义规则\n保留项目自己的入口。\n')
        (project / 'business.txt').write_text('项目业务数据不属于运行包\n', encoding='utf-8')
        run(scripts / 'frontier/node_workflow.py', 'init', '--project', project, '--node-id', 'release-project')
        run(scripts / 'check_workflow.py', project, '--json')
        protected = hashes(project)
        plan = package_call(a.new, 'update-plan', a.new, '--skills-root', install_root)
        update_args = ('update', a.new, '--skills-root', install_root, '--expected-current',
                       plan['expected_current'], '--expected-source', plan['expected_source'], '--writers-stopped')
        result = package_call(a.new, *update_args)
        assert result['status'] == 'updated'
        assert hashes(Path(result['backup'])) == old_install
        installed_new = hashes(installed)
        assert hashes(project) == protected
        assert package_call(a.new, *update_args)['status'] == 'unchanged'
        assert hashes(installed) == installed_new
        assert package_call(a.new, 'verify', installed)['version'] == '1.3.0'
        run(scripts / 'check_workflow.py', project, '--json')
        run(scripts / 'task_context.py', project, 'show', 'W-release-check')
        run(scripts / 'upgrade_workflow.py', project, 'plan', '--json')
        run(scripts / 'frontier/light_cli.py', 'report', '--project', project, '--source-root', project,
            '--scope', 'self', '--start', '2026-12-03', '--end', '2026-12-03', '--output', a.root / 'normal-report.md')
        assert hashes(project) == protected
        results['assertions']['update_repeat_read_only_project_and_metadata_preserved'] = True
        results['project_snapshot'] = protected

        legacy = a.root / 'legacy-project'
        shutil.copytree(project, legacy)
        missing = legacy / '.agent-workflow/30-records/work-items/W-legacy'
        missing.mkdir(); (missing / 'README.md').write_text('# 旧任务\n', encoding='utf-8')
        legacy_before = hashes(legacy)
        old_result = json.loads(run(a.old / 'scripts/check_workflow.py', legacy, '--json'))
        new_result = json.loads(run(a.new / 'scripts/check_workflow.py', legacy, '--json', expected=1))
        assert old_result['ok'] and not new_result['ok']
        assert any(i['code'] == 'missing_work_item_state' for i in new_result['issues'])
        run(a.new / 'scripts/task_context.py', legacy, 'show', 'W-legacy')
        assert hashes(legacy) == legacy_before
        results['assertions']['legacy_diagnostic_0_to_1_readable_zero_writes'] = True

        probe = a.root / 'old_api_probe.py'
        probe.write_text('''import json,sys
from pathlib import Path
root=Path(sys.argv[2]);scripts=Path(sys.argv[1]);sys.path[:0]=[str(scripts),str(scripts/'frontier')]
import scaffold_workflow,light_report,mvp_light,delivery_context
scaffold_workflow.scaffold_project(root, capabilities=['core'])
manifest=json.loads((root/'.agent-workflow/.capabilities.json').read_text())
assert manifest['enabled']==['core']
report=root.parent/(root.name+'-report.md')
light_report.write_report('# 正常报告\\n',report)
assert report.read_text()=='# 正常报告\\n'
data={'status':'full','registry_revision':1,'facts':[],'coverage':{}}
assert isinstance(mvp_light.render_markdown(data),str)
assert isinstance(mvp_light.render_activity_window(data,'2026-12-03','2026-12-03'),str)
delivery_context.write_artifact(root,'报告 v1.2-','weekly','负责人','2026-W49','# 正常正文')
assert (root/'.agent-workflow/30-records/delivery/staging/报告 v1.2-.md').read_text()=='# 正常正文\\n'
print('旧位置参数 API、精确能力集合、正常名称与报告写入均通过')
''', encoding='utf-8')
        for name, package in (('old', a.old), ('new', a.new)):
            run(probe, package / 'scripts', a.root / ('api-' + name))
            for script in ['scaffold_workflow.py', 'check_workflow.py', 'capability_context.py',
                           'task_context.py', 'upgrade_workflow.py', 'unified_upgrade.py', 'delivery_context.py',
                           'finalize_context.py', 'release_package.py', 'frontier/light_cli.py', 'frontier/light_report.py']:
                run(package / 'scripts' / script, '--help')
        results['assertions']['old_normal_api_calls_and_11_cli_help_both_versions'] = True

        rollback_plan = package_call(a.new, 'rollback-plan', '--skills-root', install_root,
                                     '--transaction', result['transaction'])
        rollback_args = ('rollback', '--skills-root', install_root, '--transaction', result['transaction'],
                         '--expected-current', rollback_plan['expected_current'], '--writers-stopped')
        assert package_call(a.new, *rollback_args)['status'] == 'rolled_back'
        assert hashes(installed) == old_install and hashes(project) == protected
        assert package_call(a.new, 'verify', installed)['version'] == '1.2.0'
        run(scripts / 'check_workflow.py', project, '--json')
        assert package_call(a.new, *rollback_args)['status'] == 'unchanged'
        assert hashes(installed) == old_install and hashes(project) == protected
        assert hashes(a.old) == before_old and hashes(a.new) == before_new
        results['assertions']['rollback_repeat_original_package_project_unchanged'] = True
        results['status'] = 'passed'
    finally:
        (a.root / 'evidence.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': results['status'], 'commands': len(results['commands']),
                      'assertions': results['assertions']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
