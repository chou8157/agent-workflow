# 试用 B 代码状态

2026-12-22 在实验分支 `feat-2-0-0-experiment` 开发，起点为 `8e8314b`。沿用 v7，不修改项目模板或版本号。临时完整包沿用 1.4.0 元数据，仅用于内部验证。

| 责任 | 路径 |
|---|---|
| 交接前核对 | `experiments/frontier/handoff.py`、`light_cli.py`，复用 `agent-workflow/scripts/resume_context.py` 的引用范围与 `node_workflow.py` 的摘要规则 |
| 受保护写入 | `experiments/frontier/activity_closeout.py`、`agent-workflow/scripts/finalize_context.py`、`finalize_transaction.py` |
| 完整包与接入说明 | `experiments/frontier/build_release.py`、`skill/SKILL.md`、`skill/references/handoff-mode.md`，基础包 `references/use-mode.md` 和 `finalize-mode.md`，以及 `docs/compatibility.md` |
| 回归 | `experiments/frontier/test_handoff.py`、`test_handoff_journey.py`、`test_recoverable_closeout.py` 和 `tests/test_resume_context.py` |

新入口仅在显式交接时核对整包与项目。快照包含项目物理路径、内容版本、公共入口、工作项和父项的资料摘要、当前项验证日志和中断标记、近期证据检查结果。普通定位维持只列引用。受保护写入要求交出方包摘要、停写声明、写入权限和当前快照，锁内复核。临时 v2 回执绑定包内容和工作项物理路径，原单端 v1 回执和活动格式保持兼容。权限声明不写入长期状态。

专项复验补充见[故障与修复](progress/002-独立盲接与故障复验.md)。`agent-workflow/scripts/task_context.py` 支持父链共享锁。`experiments/frontier/node_workflow.py` 仅在一次工作项读取内复用相同证据校验。锁与授权互不替代。
