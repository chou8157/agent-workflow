"""独立交付包验收：全部写入临时目录，不触碰实际 skills 安装。"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import pytest

from experiments.frontier import build_release as release
from experiments.frontier.release_test_support import set_entry_version


@pytest.fixture
def package(tmp_path):
    destination = tmp_path / "bundle"
    release.build(destination)
    return destination


def _hashes(root):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file()}


def _run(script, cwd, *arguments):
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    environment.pop("PYTHONDONTWRITEBYTECODE", None)
    return subprocess.run([sys.executable, str(script), *map(str, arguments)], cwd=cwd,
                          env=environment, capture_output=True, text=True)


def _assert_ok(result):
    assert result.returncode == 0, result.stdout + result.stderr
    return result


def test_build_repeats_without_changes_and_contains_only_runtime_assets(package):
    before = _hashes(package)
    timestamps = {path.relative_to(package).as_posix(): path.stat().st_mtime_ns
                  for path in package.rglob("*") if path.is_file()}
    result = release.build(package)
    assert result["status"] == "unchanged"
    assert _hashes(package) == before
    assert timestamps == {path.relative_to(package).as_posix(): path.stat().st_mtime_ns
                          for path in package.rglob("*") if path.is_file()}
    manifest = release.verify(package)
    assert manifest["name"] == "agent-workflow" and manifest["version"] == release.read_product_version()
    assert not (package / "references/local-workflow.md").read_text(encoding="utf-8").startswith("---")
    assert all(not any(part in ("__pycache__", "tests", "experiments", "evidence", "fixtures") for part in Path(name).parts)
               for name in manifest["files"])
    assert all(not Path(name).name.startswith("test_") for name in manifest["files"])


def test_install_is_separate_atomic_and_idempotent_from_any_working_directory(package, tmp_path):
    root = tmp_path / "skills"
    stable = root / "agent-workflow-frontier"
    stable.mkdir(parents=True)
    (stable / "SKILL.md").write_text("已有稳定版，必须保留。\n", encoding="utf-8")
    original = _hashes(stable)
    outside = tmp_path / "unrelated"
    outside.mkdir()
    installer = package / "scripts/release_package.py"
    _assert_ok(_run(installer, outside, "install", package, "--skills-root", root))
    destination = root / release.PACKAGE_NAME
    before = _hashes(destination)
    repeated = _assert_ok(_run(destination / "scripts/release_package.py", outside,
                               "install", package, "--skills-root", root))
    assert "unchanged" in repeated.stdout
    assert _hashes(destination) == before
    assert _hashes(stable) == original
    assert not list(root.glob(".*-install-*"))
    _assert_ok(_run(destination / "scripts/release_package.py", outside, "verify", destination))


def test_package_is_self_contained_for_local_and_three_level_workflow(package, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_WORKFLOW_AUTO_REGISTER", "0")
    outside = tmp_path / "arbitrary-cwd"
    outside.mkdir()
    release.install(package, tmp_path / "skills")
    installed = tmp_path / "skills" / release.PACKAGE_NAME
    scripts = installed / "scripts"
    cli = scripts / "frontier/light_cli.py"
    package_before = _hashes(installed)
    for script in (cli, scripts / "scaffold_workflow.py", scripts / "task_context.py",
                   scripts / "finalize_context.py", scripts / "capability_context.py",
                   scripts / "unified_upgrade.py"):
        _assert_ok(_run(script, outside, "--help"))
    nodes = tmp_path / "projects"
    registry = tmp_path / "control/registry.sqlite"
    for node in ("root", "middle", "leaf"):
        project = nodes / node
        _assert_ok(_run(scripts / "scaffold_workflow.py", outside, project))
        _assert_ok(_run(scripts / "task_context.py", outside, project, "create", "W-package", "--title", "独立包验收"))
        evidence = project / ".agent-workflow/30-records/work-items/W-package/validation-log.md"
        evidence.write_text("# 验证记录\n本地接口验证通过。\n", encoding="utf-8")
        _assert_ok(_run(cli, outside, "record", "--project", project, "--item", "W-package",
                        "--date", "2026-10-15", "--summary", "{} 完成本地验收".format(node),
                        "--status", "completed", "--evidence", evidence.relative_to(project),
                        "--line-start", "2", "--line-end", "2"))
        assert not (project / ".frontier-node.json").exists()
    _assert_ok(_run(cli, outside, "connect", "--project", nodes / "root", "--registry", registry))
    _assert_ok(_run(cli, outside, "connect", "--project", nodes / "middle", "--parent", nodes / "root"))
    _assert_ok(_run(cli, outside, "connect", "--project", nodes / "leaf", "--parent", nodes / "middle"))
    sources_before = _hashes(nodes)
    report = _assert_ok(_run(cli, outside, "report", "--project", nodes / "root", "--source-root", nodes,
                            "--start", "2026-10-13", "--end", "2026-10-19"))
    assert all("{} 完成本地验收".format(node) in report.stdout for node in ("root", "middle", "leaf"))
    assert _hashes(nodes) == sources_before
    assert _hashes(installed) == package_before
    release.verify(installed)


def test_phase2_package_check_fix_task_finalize_record_and_scopes(package, tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_WORKFLOW_AUTO_REGISTER", "0")
    outside = tmp_path / "outside"
    outside.mkdir()
    scripts = package / "scripts"
    cli = scripts / "frontier/light_cli.py"
    before_package = _hashes(package)
    nodes = tmp_path / "nodes"
    root, child = nodes / "root", nodes / "child"
    for project in (root, child):
        _assert_ok(_run(scripts / "scaffold_workflow.py", outside, project))
        entry = project / ".agent-workflow/30-records/work-items/README.md"
        entry.unlink()
        original = _hashes(project)
        failed = _run(scripts / "check_workflow.py", outside, project, "--json")
        assert failed.returncode == 1 and json.loads(failed.stdout)["issues"][0]["auto_fixable"]
        fixed = _assert_ok(_run(scripts / "check_workflow.py", outside, project,
                               "--fix-low-risk", "--require-work-items", "--json"))
        assert json.loads(fixed.stdout)["ok"]
        after = _hashes(project)
        assert set(after) - set(original) == {".agent-workflow/30-records/work-items/README.md"}
        assert all(after[k] == v for k, v in original.items())
        _assert_ok(_run(scripts / "task_context.py", outside, project, "create", "W-package", "--title", "第二阶段包验证"))
        _assert_ok(_run(scripts / "task_context.py", outside, project, "set-status", "W-package", "in_progress"))
        item = project / ".agent-workflow/30-records/work-items/W-package"
        evidence = item / "validation-log.md"
        evidence.write_text("# 验证记录\n包内补缺与任务主链已通过。\n", encoding="utf-8")
        _assert_ok(_run(cli, outside, "record", "--project", project, "--item", "W-package",
                        "--date", "2026-12-03", "--summary", "包内验证", "--status", "completed",
                        "--evidence", evidence.relative_to(project), "--line-start", "2", "--line-end", "2"))
    for args in (("init", "-q"), ("config", "user.name", "测试"), ("config", "user.email", "test@example.invalid"),
                 ("config", "commit.gpgsign", "false")):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    (root / ".gitignore").write_text(".agent-workflow/\nAGENTS.md\n", encoding="utf-8")
    subprocess.run(["git", "add", ".gitignore"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "包验证基线"], cwd=root, check=True)
    (root / "中文.md").write_text("本地样例", encoding="utf-8")
    first = json.loads(_assert_ok(_run(scripts / "finalize_context.py", outside, root, "W-package", "--summary", "完成包内验证")).stdout)
    again = json.loads(_assert_ok(_run(scripts / "finalize_context.py", outside, root, "W-package", "--summary", "完成包内验证")).stdout)
    assert first["recorded"] and not again["recorded"]
    assert "中文.md" in Path(first["path"]).read_text(encoding="utf-8")
    report = _assert_ok(_run(cli, outside, "report", "--project", root, "--source-root", nodes, "--scope", "self",
                            "--start", "2026-12-03", "--end", "2026-12-03"))
    assert "关系版本：不适用（仅本项目）" in report.stdout and "包内验证" in report.stdout
    registry = tmp_path / "control/registry.sqlite"
    _assert_ok(_run(cli, outside, "connect", "--project", root, "--registry", registry))
    _assert_ok(_run(cli, outside, "connect", "--project", child, "--parent", root))
    sources_before = _hashes(nodes)
    subtree = _assert_ok(_run(cli, outside, "report", "--project", root, "--source-root", nodes, "--scope", "subtree",
                             "--start", "2026-12-03", "--end", "2026-12-03"))
    assert "计划覆盖：2 个节点" in subtree.stdout and "关系版本：None" not in subtree.stdout
    assert _hashes(nodes) == sources_before
    assert _hashes(package) == before_package
    _assert_ok(_run(scripts / "release_package.py", outside, "verify", package))


@pytest.mark.parametrize("profile,expected", [
    ("minimum", {"core", "work-items", "evidence", "decisions", "audit"}),
    ("standard", {"core", "work-items", "evidence", "decisions", "knowledge", "delivery", "audit"}),
    ("advanced", {"core", "work-items", "evidence", "decisions", "knowledge", "delivery", "audit", "contracts", "shared-workflow"}),
])
def test_phase1_package_configuration_and_local_chain_outside_repository(package, tmp_path, profile, expected, monkeypatch):
    monkeypatch.setenv("AGENT_WORKFLOW_AUTO_REGISTER", "0")
    outside = tmp_path / "outside"
    outside.mkdir()
    scripts = package / "scripts"
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    package_before = _hashes(package)

    def run(script, *args):
        return subprocess.run([sys.executable, "-B", str(scripts / script), *map(str, args)],
                              cwd=outside, env=environment, capture_output=True, text=True)

    project = tmp_path / "project"
    _assert_ok(run("scaffold_workflow.py", project, "--profile", profile, "--capability", "audit"))
    manifest = project / ".agent-workflow/.capabilities.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert set(data["enabled"]) == expected
    data["custom"] = {"中文": [None, True]}
    manifest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    _assert_ok(run("task_context.py", project, "create", "W-package-phase1", "--title", "第一阶段包验收"))
    task = project / ".agent-workflow/30-records/work-items/W-package-phase1"
    validation = task / "validation-log.md"
    validation.write_text("# 包验收样例\n任务已创建。\n", encoding="utf-8")
    _assert_ok(run("frontier/light_cli.py", "record", "--project", project, "--item", "W-package-phase1",
                   "--date", "2026-12-02", "--summary", "独立包任务已创建", "--status", "completed",
                   "--evidence", validation.relative_to(project), "--line-start", "2", "--line-end", "2"))
    before = _hashes(project)
    _assert_ok(run("capability_context.py", project, "enable", "delivery"))
    updated = json.loads(manifest.read_text(encoding="utf-8"))
    assert set(updated["enabled"]) == expected | {"delivery", "evidence", "core"}
    assert updated["profile"] == profile and updated["custom"] == data["custom"]
    assert "version" not in updated
    after = _hashes(project)
    assert all(after[path] == digest for path, digest in before.items() if path != ".agent-workflow/.capabilities.json")
    _assert_ok(run("check_workflow.py", project, "--require-work-items", "--json"))
    legacy = _assert_ok(run("upgrade_workflow.py", project, "plan", "--json"))
    assert not any(action["action"] == "write_capabilities" for action in json.loads(legacy.stdout)["safe_actions"])
    plan = run("unified_upgrade.py", "plan", "--project", project, "--json")
    assert plan.returncode in (0, 2), plan.stdout + plan.stderr
    assert _hashes(project) == after
    assert not (project / ".frontier-node.json").exists()

    for bad in ({"version": 1}, {"version": 2, "enabled": ["core", "work-items"]}):
        manifest.write_text(json.dumps(bad), encoding="utf-8")
        protected = _hashes(project)
        paths = sorted(str(p.relative_to(project)) for p in project.rglob("*"))
        for script, args, code in [
            ("capability_context.py", (project, "list"), 2),
            ("capability_context.py", (project, "enable", "delivery"), 2),
            ("scaffold_workflow.py", (project, "--overwrite"), 2),
            ("check_workflow.py", (project, "--fix-low-risk", "--json"), 1),
            ("upgrade_workflow.py", (project, "plan", "--json"), 1),
        ]:
            result = run(script, *args)
            assert result.returncode == code, result.stdout + result.stderr
            assert "Traceback" not in result.stderr
        assert _hashes(project) == protected
        assert sorted(str(p.relative_to(project)) for p in project.rglob("*")) == paths
    assert _hashes(package) == package_before
    release.verify(package)


@pytest.mark.parametrize('backend', ['file', 'log', 'sqlite'])
def test_phase3_package_delivery_and_report_protection(package, tmp_path, backend, monkeypatch):
    monkeypatch.setenv("AGENT_WORKFLOW_AUTO_REGISTER", "0")
    outside = tmp_path / 'outside'; outside.mkdir()
    scripts = package / 'scripts'
    before_package = _hashes(package)
    project = tmp_path / 'nodes' / 'root'
    _assert_ok(_run(scripts / 'scaffold_workflow.py', outside, project, '--profile', 'standard'))
    _assert_ok(_run(scripts / 'task_context.py', outside, project, 'create', 'W-package-io', '--title', '包内输入输出验收'))
    content = outside / 'content.md'; content.write_text('# 包内交付正文\n', encoding='utf-8')
    delivery = scripts / 'delivery_context.py'
    name = '报告 v1.2-'
    _assert_ok(_run(delivery, outside, project, 'generate', name, 'weekly', '--audience', '负责人',
                    '--period', '2026-W49', '--content-file', content))
    for command in ['approve', 'publish', 'withdraw', 'archive']:
        _assert_ok(_run(delivery, outside, project, command, name))
    before = _hashes(project)
    bad = _run(delivery, outside, project, 'generate', '../escape', 'weekly', '--audience', '负责人',
               '--period', '2026-W49', '--content-file', content)
    assert bad.returncode == 1 and _hashes(project) == before
    # 独立解释器只导入包内 API；无仓库 PYTHONPATH，缺来源新建零写入。
    probe = outside / 'delivery_api.py'
    probe.write_text('''import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import delivery_context as delivery
root = Path(sys.argv[2])
try:
    delivery.write_artifact(root, 'report', 'weekly', '负责人', '2026-W49', '# 正文', [root / 'missing'])
except ValueError:
    assert not root.exists()
else:
    raise AssertionError('缺来源应拒绝')
delivery.write_artifact(root, 'report', 'weekly', '负责人', '2026-W49', '# 正文')
assert (root / '.agent-workflow/30-records/delivery/staging/report.md').read_text() == '# 正文\\n'
''', encoding='utf-8')
    environment = dict(os.environ)
    environment.pop('PYTHONPATH', None)
    _assert_ok(subprocess.run([sys.executable, '-B', str(probe), str(scripts), str(tmp_path / 'api-project')],
                              cwd=outside, env=environment, capture_output=True, text=True))
    registry = tmp_path / 'control' / ('registry.' + backend)
    node = scripts / 'frontier/node_workflow.py'
    _assert_ok(_run(node, outside, 'network-init', '--registry', registry, '--backend', backend))
    _assert_ok(_run(node, outside, 'init', '--project', project, '--node-id', 'root'))
    _assert_ok(_run(node, outside, 'enable', '--project', project, '--registry', registry, '--backend', backend))
    _assert_ok(_run(node, outside, 'join', '--project', project))
    protected = registry / 'head.json' if backend == 'log' else registry
    before_sources = _hashes(project)
    original = protected.read_bytes()
    for entry in ['light-report', 'self', 'subtree']:
        if entry == 'light-report':
            script, args = scripts / 'frontier/light_report.py', []
        else:
            script = scripts / 'frontier/light_cli.py'
            args = ['report', '--scope', entry, '--week', 'this']
        args += ['--project', project, '--source-root', project.parent]
        _assert_ok(_run(script, outside, *args, '--output', tmp_path / (entry + '.md')))
        rejected = _run(script, outside, *args, '--output', protected)
        assert rejected.returncode == 2, rejected.stdout + rejected.stderr
        assert protected.read_bytes() == original
    assert _hashes(project) == before_sources
    assert _hashes(package) == before_package
    _assert_ok(_run(scripts / 'release_package.py', outside, 'verify', package))


@pytest.mark.parametrize("mutation", ["changed", "missing", "extra", "empty-directory", "symlink"])
def test_verify_and_install_refuse_modified_or_incomplete_package(package, tmp_path, mutation):
    target = package / "scripts/frontier/light_cli.py"
    if mutation == "changed":
        target.write_text(target.read_text(encoding="utf-8") + "\n# 内容变化\n", encoding="utf-8")
    elif mutation == "missing":
        target.unlink()
    elif mutation == "extra":
        (package / "unexpected.txt").write_text("多余文件", encoding="utf-8")
    elif mutation == "empty-directory":
        (package / "unexpected-directory").mkdir()
    else:
        external = tmp_path / "external.py"
        external.write_bytes(target.read_bytes())
        target.unlink()
        target.symlink_to(external)
    with pytest.raises(ValueError):
        release.verify(package)
    skills = tmp_path / "not-created"
    with pytest.raises(ValueError):
        release.install(package, skills)
    assert not skills.exists()


def test_install_refuses_existing_different_files_and_symbolic_targets(package, tmp_path):
    root = tmp_path / "skills"
    existing = root / release.PACKAGE_NAME
    existing.mkdir(parents=True)
    (existing / "keep.txt").write_text("用户原文件\n", encoding="utf-8")
    before = _hashes(existing)
    with pytest.raises(ValueError):
        release.install(package, root)
    assert _hashes(existing) == before

    linked = tmp_path / "linked-skills"
    linked.mkdir()
    (linked / release.PACKAGE_NAME).symlink_to(existing, target_is_directory=True)
    with pytest.raises(ValueError, match="符号链接"):
        release.install(package, linked)
    assert _hashes(existing) == before


def test_install_rechecks_temporary_copy_before_publication(package, tmp_path, monkeypatch):
    real_copytree = shutil.copytree

    def corrupted_copy(source, destination, *args, **kwargs):
        result = real_copytree(source, destination, *args, **kwargs)
        if Path(source) == package:
            (Path(destination) / "SKILL.md").write_text("复制后内容发生变化", encoding="utf-8")
        return result

    monkeypatch.setattr(shutil, "copytree", corrupted_copy)
    root = tmp_path / "skills"
    with pytest.raises(ValueError):
        release.install(package, root)
    assert not (root / release.PACKAGE_NAME).exists()
    assert not list(root.glob(".*-install-*"))


def test_two_independent_installers_do_not_overwrite_each_other(package, tmp_path):
    root = tmp_path / "skills"
    command = [sys.executable, str(package / "scripts/release_package.py"), "install", str(package), "--skills-root", str(root)]
    first = subprocess.Popen(command, cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    second = subprocess.Popen(command, cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    first_out, first_err = first.communicate(timeout=30)
    second_out, second_err = second.communicate(timeout=30)
    assert first.returncode == second.returncode == 0, first_err + second_err
    assert "created" in first_out + second_out and "unchanged" in first_out + second_out
    release.verify(root / release.PACKAGE_NAME)


def test_archive_is_repeatable_and_can_be_extracted_independently(package, tmp_path):
    archive = tmp_path / "frontier.tar.gz"
    initial = release.archive(package, archive)
    repeated = release.archive(package, archive)
    assert initial["status"] == "created" and repeated["status"] == "unchanged"
    assert initial["sha256"] == repeated["sha256"]
    extracted = tmp_path / "extracted"
    with tarfile.open(archive, "r:gz") as bundle:
        assert all(member.name == release.PACKAGE_NAME or member.name.startswith(release.PACKAGE_NAME + "/")
                   for member in bundle.getmembers())
        assert all(member.isfile() or member.isdir() for member in bundle.getmembers())
        bundle.extractall(extracted)
    assert release.verify(extracted / release.PACKAGE_NAME) == release.verify(package)
    assert _hashes(extracted / release.PACKAGE_NAME) == _hashes(package)


def test_manifest_cannot_target_a_different_skill(package, tmp_path):
    path = package / release.MANIFEST
    data = json.loads(path.read_text(encoding="utf-8"))
    data["name"] = "agent-workflow-frontier"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="包名"):
        release.install(package, tmp_path / "skills")


def test_source_cli_can_build_and_run_plan_from_unrelated_directory(tmp_path):
    destination = tmp_path / "source-cli-package"
    _assert_ok(_run(Path(release.__file__).resolve(), tmp_path, "build", "--output", destination))
    _assert_ok(_run(Path(release.__file__).resolve(), tmp_path, "verify", destination))
    release.install(destination, tmp_path / "skills")
    result = _assert_ok(_run(Path(release.__file__).resolve(), tmp_path, "update-plan", destination,
                             "--skills-root", tmp_path / "skills"))
    assert "unchanged" in result.stdout


def test_outside_package_default_registration_batch_and_migration(package, tmp_path):
    scripts = package / 'scripts'
    cli = scripts / 'frontier/global_registry_cli.py'
    upgrade = scripts / 'unified_upgrade.py'
    current, legacy = tmp_path / 'current', tmp_path / 'legacy'
    source = tmp_path / 'old.sqlite3'

    def command(*arguments):
        return json.loads(_assert_ok(_run(cli, tmp_path, '--json', *arguments)).stdout)['data']

    _assert_ok(_run(scripts / 'scaffold_workflow.py', tmp_path, current))
    assert command('overview')['total'] == 1
    assert '自动登记默认开启' in (current / 'AGENTS.md').read_text(encoding='utf-8')
    assert '自动初始化中央库' in (package / 'references/capability-mode.md').read_text(encoding='utf-8')
    command('policy', 'off')
    _assert_ok(_run(scripts / 'scaffold_workflow.py', tmp_path, legacy))
    _assert_ok(_run(scripts / 'frontier/light_cli.py', tmp_path, 'connect', '--project', legacy, '--registry', source))
    command('policy', 'on')
    (legacy / '.agent-workflow/WORKFLOW_VERSION').write_text('6\n')
    plan = _run(upgrade, tmp_path, 'batch-plan', '--json', '--project', legacy)
    assert plan.returncode == 2, plan.stderr
    result = _run(upgrade, tmp_path, 'batch-apply', '--json', '--project', legacy,
                  '--plan-fingerprint', json.loads(plan.stdout)['plan_fingerprint'])
    assert result.returncode in (0, 2) and json.loads(result.stdout)['items'][0]['ready']
    assert command('overview')['total'] == 1
    scope = ['--source', source, '--project', legacy]
    preview = command('migrate', 'plan', *scope)
    response = command('migrate', 'apply', *scope, '--plan-fingerprint', preview['plan_fingerprint'], '--writers-stopped')
    assert command('migrate', 'status', '--transaction', response['transaction'])['state'] == 'completed'
    assert command('migrate', 'status')['state'] == 'idle'
    assert command('overview')['total'] == 2
    release.verify(package)


def test_global_registry_package_real_project_copy_and_update_rollback(package, tmp_path, monkeypatch):
    from experiments.frontier import release_update
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(tmp_path / "central"))
    manifest = release.verify(package)
    required = {"scripts/frontier/global_registry.py", "scripts/frontier/global_registry_cli.py", "references/registry-mode.md"}
    assert required <= manifest["files"].keys()
    outside = tmp_path / "outside"; outside.mkdir()
    installation = tmp_path / "skills"
    release.install(package, installation)
    installed = installation / "agent-workflow"
    cli = installed / "scripts/frontier/global_registry_cli.py"
    def command(*args):
        process = _assert_ok(_run(cli, outside, "--json", *args))
        return json.loads(process.stdout)
    command("init")
    # 来源是仓库实际工作流，所有写操作仅作用于临时副本。
    repository = Path(__file__).resolve().parents[2]
    original_manifest = (repository / ".agent-workflow/.capabilities.json").read_bytes()
    anchor = repository / ".frontier-node.json"
    original_identity = anchor.read_bytes() if anchor.exists() else None
    copy = tmp_path / "real-project-copy"
    copy.mkdir()
    shutil.copytree(repository / ".agent-workflow", copy / ".agent-workflow",
                    ignore=shutil.ignore_patterns("__pycache__", ".capabilities.json", "*-local-registry-onboarding"))
    manifest_copy = json.loads(original_manifest)
    manifest_copy["enabled"] = [name for name in manifest_copy["enabled"] if name != "global-registry"]
    (copy / ".agent-workflow/.capabilities.json").write_text(json.dumps(manifest_copy))
    shutil.copy2(repository / "AGENTS.md", copy / "AGENTS.md")
    _assert_ok(_run(installed / "scripts/capability_context.py", outside, copy, "enable", "global-registry"))
    identity = json.loads((copy / ".frontier-node.json").read_text())["node_id"]
    assert command("query", "show", identity)["data"]["item"]["membership"]
    moved = tmp_path / "moved-copy"; copy.rename(moved)
    (moved / "ordinary.md").write_text("副本普通内容变化")
    command("repair", moved)
    backup = command("backup")["data"]["destination"]
    command("unregister", identity, "--reason", "副本验收")
    assert command("query", "list")["data"]["items"] == []
    command("restore", backup)
    assert command("query", "show", identity)["data"]["item"]["path"] == str(moved)
    command("export"); command("doctor")
    assert (repository / ".agent-workflow/.capabilities.json").read_bytes() == original_manifest
    assert (anchor.read_bytes() if anchor.exists() else None) == original_identity
    assert release.verify(installed) == manifest
    # 只在临时源码副本改变版本，驱动真实更新/回滚协议。
    candidate_source = tmp_path / "candidate-source"
    shutil.copytree(repository / "agent-workflow", candidate_source / "agent-workflow", ignore=shutil.ignore_patterns("__pycache__"))
    frontier = candidate_source / "experiments/frontier"; frontier.mkdir(parents=True)
    shutil.copytree(repository / "experiments/frontier/skill", frontier / "skill")
    for name in set(release.RUNTIME_MODULES) | {"build_release", "release_update"}:
        shutil.copy2(repository / "experiments/frontier" / (name + ".py"), frontier / (name + ".py"))
    set_entry_version(candidate_source, release.read_product_version(), "2.0.0")
    (candidate_source / "VERSION").write_text("2.0.0\n")
    shutil.copy2(repository / "CHANGELOG.md", candidate_source / "CHANGELOG.md")
    changelog = candidate_source / "CHANGELOG.md"
    lines = changelog.read_text(encoding="utf-8").splitlines()
    first_section = next(index for index, line in enumerate(lines) if line.startswith("## "))
    lines[first_section] = "## 2.0.0 - 2026-12-11"
    changelog.write_text("\n".join(lines) + "\n", encoding="utf-8")
    candidate = tmp_path / "next-package"; release.build(candidate, repository=candidate_source)
    plan = release_update.update_plan(candidate, installation)
    updated = release_update.update(candidate, installation, plan["expected_current"], plan["expected_source"], writers_stopped=True)
    assert release.verify(installed)["version"] == "2.0.0"
    assert command("query", "show", identity)["data"]["item"]["membership"]
    rollback = release_update.rollback_plan(installation, updated["transaction"])
    release_update.rollback(installation, updated["transaction"], rollback["expected_current"], writers_stopped=True)
    assert release.verify(installed) == manifest
    assert command("query", "show", identity)["data"]["item"]["membership"]


def test_installed_guides_require_separate_permission_read_before_business_data(package):
    # 只锁定组合包内两层入口的指引。宿主是否遵守仍要复查真实调用和返回。
    for name in ('SKILL.md', 'references/local-workflow.md', 'references/use-mode.md'):
        text = (package / name).read_text(encoding='utf-8')
        assert '单独读取' in text and '权限' in text and '并行' in text, name
    guide = (package / 'references/use-mode.md').read_text(encoding='utf-8')
    assert guide.index('单独读取') < guide.index('业务原件')
    assert '上轮' in guide and '撤权' in guide
