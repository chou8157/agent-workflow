# 2026-12-22 代码状态

分支 `feat-2-0-0-experiment`，起点 `7be4b45`。阶段 1 本地检查点包含实现、测试和隔离验收记录，提交号见本文件的 Git 历史。仓库版本和工作流结构号未调整。

| 范围 | 主要入口 | 回归位置 |
| --- | --- | --- |
| 收口与错误提示 | `finalize_context.py`、`artifact_policy.py`、与升级共用的 `markdown_boundaries.py` | `tests/test_finalize_context.py` |
| 批准、发布和替代 | `delivery_context.py`、`check_workflow.py` | `tests/test_delivery_context.py` |
| 基线与冲突审阅 | `document_baseline.py`、`scaffold_workflow.py`、`unified_upgrade.py`、`project_upgrade_transaction.py` | `tests/test_document_baseline.py`、`tests/test_upgrade_safety.py` |
| 登记簿恢复点 | `experiments/frontier/` 下的 `registry_backup.py`、`global_registry.py`、`global_registry_cli.py`、`sqlite_store.py`、`registry_migration.py`，由 `build_release.py` 纳入组合包 | 同目录 `test_registry_backup.py`、`test_sqlite_store.py` 和 `tests/test_global_registry_integration.py` 等 |

前三组入口位于 `agent-workflow/scripts/`。使用说明见基础包与组合包的 `references/`。限制见[兼容说明](../../../../docs/compatibility.md)。
