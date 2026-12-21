# 全局登记簿迭代开发交接

2026-12-15 已进入开发。下列内容保留开工前判断。后续接手先查[当前状态](current-status.md)及[开发验证](validation-log.md)。

## 开工前启动提示词

> 接手 `W-20261215-global-registry-evolution`。先读项目入口、工作项和 `development-readiness.md`，复核已确认的需求、实际工作区与升级安全依赖，简要报告能否开工。等我明确说进入开发再写产品代码。保留本机接入资料，所有开发验证使用隔离样本。

## 当前边界

2026-12-15 规划基线 `f48b331`，分支 `feat-global-registry-p1-20261209`。接手时重新核对 Git。以[已确认的方案和验收矩阵](../../../../docs/plans/2026-12-15-global-registry-evolution.md)和[变更记录](changes/001-登记与升级范围确认.md)为准。先前隔离试验只证明[已有行为](validation-log.md)。已安装的 beta.2 仍默认关闭登记簿。

同一工作空间的新会话可读取未提交的规划。切换到其他检出目录前先核实规划是否已交付。公开仓库的候选提交只包含方案、本工作项、相关记录和看板。排除 `.frontier-node.json`、`.agent-workflow/.capabilities.json`、本机接入工作项及其在公共状态与进展日志里的段落。暂存前按差异块检查，避免带入本机路径与身份。Git 提交、推送、安装、发布和真实项目切换各自按用户授权执行。

## 开工顺序

1. 核对 `AGENTS.md`、工作流入口、项目状态、工作项三份入口、项目规范与模块索引。先比对 [beta.2 兼容说明](../../../../docs/compatibility.md) 和计划行为，保留既有 CLI 签名、机器输出及退出码。正式开始实施时使用安装版 `task_context.py` 更新工作项状态。
2. 先覆盖身份和写入入口。把 [#12、#16、#18、#19](../../fix-backlog/README.md) 分别固化为失败回归，检查兼容命令与底层写入是否共享约束。再实现概览和关系管理。第一阶段可独立验证。
3. 对批量升级先验证只读计划。U3 覆盖恢复命令、硬中断后的人工改动及锁内写入前复核。用[风险记录](risk-log.md)界定依赖。验证通过前保留只读预检能力，暂缓开放批量写入。旧库全员就绪后重新生成迁移计划，单独核对切库范围。
4. 验证登记策略、关闭、排除与失败补账。最后进行联合验收。当前没有实际扫描、升级、切换用户项目或改动安装包的授权。

## 建议修改面与验证入口

| 范围 | 重点核对 | 定向验证 |
| --- | --- | --- |
| 登记、关系、迁移 | `experiments/frontier/` 下的 `global_registry.py`、`global_registry_cli.py`、`sqlite_store.py`、`node_workflow.py`、`light_cli.py`、`light_report.py`。计划计算和迁移执行可拆成独立模块。 | 同目录登记、SQLite、节点、轻量 CLI 和报告测试，新增覆盖 A、B、R 和 I 组。 |
| 结构与批量升级 | `agent-workflow/scripts/` 下的 `unified_upgrade.py`、`project_upgrade_transaction.py`、`upgrade_workflow.py`、`document_baseline.py`。复用单项目计划与事务，避免升级回调提前登记。 | `tests/test_unified_upgrade.py`、`tests/test_versioned_upgrade.py` 和新的 U1–U3 批量用例。 |
| 自动登记 | `scaffold_workflow.py`、`capability_context.py`、`task_context.py`、`finalize_context.py` 及 `experiments/frontier/activity_closeout.py`。核实每个成功写入的最外层入口，避免底层文件写入和一次收口重复触发。 | `tests/test_global_registry_integration.py` 及各入口的成功、失败、重复、未授权范围与无中央场景。 |
| 组合包 | `experiments/frontier/build_release.py`、组合包 `skill/` 的入口及 `references/`、基础模板和兼容说明。运行模块按清单构建，核实模板变化是否需要结构升版。 | 项目规范要求的编译、结构检查、`tests/` 和 `experiments/frontier/` 全量回归，仓库外完整包复测。 |

隔离 HOME 和 `AGENT_WORKFLOW_REGISTRY_HOME`，使用合成数据。主验收样本含两个独立项目和一个旧库，旧库有一个无 Git 父项目、十个分散子项目。至少一次模拟一个子项目升级失败，验证旧汇总仍可用。恢复后检查中央 13 项、10 条包含边、父级 11 项、两条原有活动各一次。断开一条边后仍有 13 个登记项目。逐组记录结果和未覆盖项。
