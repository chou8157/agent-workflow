"""项目测试仅使用临时用户目录和登记簿。"""

import pytest


@pytest.fixture(autouse=True)
def isolated_registry(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("workflow-home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AGENT_WORKFLOW_REGISTRY_HOME", str(home / "registry"))
    monkeypatch.delenv("AGENT_WORKFLOW_AUTO_REGISTER", raising=False)
