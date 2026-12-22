# 2026-12-22 代码状态

实验分支 `feat-2-0-0-experiment` 的阶段 1 本地检查点为 `b533e71`。本轮沿用同一分支，以下为试用 A 本地检查点的实现与回归范围。`VERSION` 仍为 1.4.0，工作流结构仍为 v7。临时组合构建沿用了版本元数据，不能据此判断为公开发行物。

| 操作 | 主要实现 | 回归入口 |
|---|---|---|
| 目录创建、状态与父链 | `scaffold_workflow.py`、`task_context.py` | `tests/test_trial_a_workflow.py`、`tests/test_task_context.py` |
| 只读接手 | `resume_context.py` | `tests/test_resume_context.py` |
| 单工作项收口、冲突与续办 | `finalize_context.py`、`finalize_transaction.py`、`check_workflow.py`、`project_upgrade_transaction.py` | `tests/test_finalize_context.py`、`experiments/frontier/test_legacy_closeout_replay.py` |
| 组合命令、活动与汇总缺口 | `experiments/frontier/` 下的 `light_cli.py`、`activity_closeout.py`、`node_workflow.py` 和 `build_release.py` | 同目录 `test_recoverable_closeout.py`、`test_activity_closeout.py` |
| 证据隔离、日期窗口及报告输出 | `experiments/frontier/` 下的 `node_workflow.py`、`mvp_light.py`、`light_report.py` | 同目录 `test_mvp_light.py`、`test_light_report_output.py` |
| 登记簿备份和恢复 | `experiments/frontier/global_registry.py` | `experiments/frontier/test_registry_backup.py` |

前三行脚本位于 `agent-workflow/scripts/`。运行说明在两份 `SKILL.md`、基础包初始化、使用、协作、记录与收口说明以及组合包网络说明。参见[兼容边界](../../../../docs/compatibility.md)和[试用风险](risk-log.md)。
