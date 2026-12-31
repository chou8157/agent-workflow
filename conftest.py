"""项目测试仅使用临时用户目录和登记簿。"""

import pytest


def pytest_addoption(parser):
    parser.addoption("--service-tests", action="store_true", help="允许测试使用已配置的本机隔离服务")


@pytest.fixture(scope="session")
def service_tests_enabled(pytestconfig):
    # 仅认本次命令行，避免用户级 PYTEST_ADDOPTS 或配置文件意外开启。
    return pytestconfig.getoption("--service-tests") and "--service-tests" in pytestconfig.invocation_params.args


@pytest.fixture(autouse=True)
def isolated_registry(tmp_path_factory, monkeypatch, service_tests_enabled):
    home = tmp_path_factory.mktemp("workflow-home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(home / "registry"))
    monkeypatch.delenv("AGENT_WORKFLOW_AUTO_REGISTER", raising=False)
    if not service_tests_enabled:
        for key in ("FRONTIER_SERVICE_SANDBOX", "FRONTIER_PG_DSN", "FRONTIER_NEO4J_URI",
                    "FRONTIER_NEO4J_USER", "FRONTIER_NEO4J_PASSWORD", "FRONTIER_NEO4J_DATABASE"):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture
def require_service(service_tests_enabled):
    def check(backend):
        if not service_tests_enabled:
            pytest.skip(backend + " 真实服务专项未开启，需显式指定 --service-tests")
        from experiments.frontier.service_stores import configured
        if not configured(backend):
            pytest.skip(backend + " 专用环境未配置，not_run/environment")

    return check
