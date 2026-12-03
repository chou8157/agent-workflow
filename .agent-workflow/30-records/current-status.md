# 当前状态

## 项目状态（结构化）

```yaml
project_status: maintenance
current_phase: ci_portability_local_accepted
primary_work_item: W-20261203-ci-portability
updated_at: 2026-12-03
```

以上字段用于机器读取；项目目标、阶段判断、风险和下一步仍记录在下文。

## 基本信息

- 最近更新：2026-12-03
- 当前目标：开发并稳定 `agent-workflow` Codex skill，用于生成、使用、记录、改进、自检、迁移和恢复多工作项上下文。
- 当前阶段：第一阶段已完成本地验收与 Git 交付；第二阶段本地验收和 checkpoint 已完成（实现 `6f0b4d7`、资料 `845165d`），尚未推送。独立 CI 兼容修复已本地验收：基础 433 passed，两套完整集合各 1042 passed、38 skipped；待 Git 交付与远端核验。工作项 `W-20261203-ci-portability`，第三阶段未开始。
- 方案入口：[第一阶段已定稿方案](../../docs/plans/1.2.0-phase-1-capability-and-initialization-plan.md)、[第二阶段已定稿方案](../../docs/plans/1.2.0-phase-2-check-and-record-plan.md)、[第三阶段已定稿方案](../../docs/plans/1.2.0-phase-3-input-output-protection-plan.md)；问题分类和历史证据见[源文档与阶段索引](../../docs/plans/1.2.0-module-review-and-iteration-proposal.md)。
- 最近升级：本机安装于 2026-12-01 经授权更新为 `1.2.0`，当前仓库自用工作流同步升为 v6，详见已完成的 `W-20261201-local-upgrade`；本轮不变更安装。
- 版本边界：产品版本为 `1.2.0`；发行包模板和当前仓库结构均为 v6。本次只升级当前仓库，外部项目保持原状。

## 已完成

- 2026-12-01 使用本地 `v1.2.0` 标签构建完整包，SHA-256 与正式资产一致；本机安装更新与 87 文件校验通过，项目升级事务完成，三份定制入口增量合并并记录审阅模板基线。统一状态 `complete`、工作流检查通过，原有 9 个工作项及历史不变，见 `W-20261201-local-upgrade`。
- 2026-11-27 正式发布 `1.2.0`：`v1.2.0` 对应 `00b34b6`，GitHub Release 标记 Latest；实际下载的 87 文件发行包通过完整性、版本、结构、来源提交和 SHA-256 校验。
- 2026-11-25 完成第一批版本集中、发行信息与一致性检查、公开文档和 CI 配置；完整回归 657 项通过、38 项专用环境跳过。候选与真实 beta 副本更新/回滚通过，详见 `W-20261125-release-governance`。
- 2026-11-26 完成 `1.2.0` 统一升级编排第一阶段：新增只读状态、统一计划、计划指纹和明确范围执行；完整回归 663 项通过、38 项专用环境跳过，详见 `W-20261126-upgrade-experience`。
- 2026-11-26 完成项目升级保护第二阶段：新增文档基线、三方合并、固定写集、事务日志、项目锁和失败恢复；完整回归 668 项通过、38 项专用环境跳过。源码版本已切换为本地 `1.2.0` 候选，未更新本机安装。
- 2026-11-25 完成原主线 v5 备份：标签 `v5-20261125` 对应 `31989c7`，本机压缩包 184 个受 Git 管理的文件均与原提交一致。
- 重新构建实验发行包，确认与原发行包及本机安装版逐文件一致；安装版为 `1.1.0-beta.1`，无需更新。
- 前次主线切换回归 `641 passed, 38 skipped`，实验工作流检查通过；不作为本轮新增功能的验收结果。
- 完成需求澄清和领域建模，记录在 `CONTEXT.md`。
- 已形成 36 条设计决策，记录在 `docs/adr/0001...0036`。
- 创建 `agent-workflow/` skill 初版，包含 `SKILL.md`、`references/`、`assets/templates/`、`scripts/` 和 `agents/openai.yaml`。
- 使用 TDD 完成 `check_workflow.py` 和 `scaffold_workflow.py` 的核心行为测试。
- 完成达尔文式干跑评估、小优化和本地前向测试，记录在 `agent-workflow/evaluation-notes.md`。
- 已安装到 `/Users/yizhoucp/.codex/skills/agent-workflow`。
- 已修复英文内容过多的问题，当前面向阅读的文档和脚本输出已中文为主。
- 已为当前项目创建 `AGENTS.md` 和 `.agent-workflow/`，用于新 session 接手。
- 已将源码目录统一为 `/Users/yizhoucp/Documents/agent-workflow`，初始化 Git，并将 `main` 推送到公开仓库 `chou8157/agent-workflow`。
- 已补充仓库 `README.md` 和 `.gitignore`，缓存文件不纳入版本控制。

## 下一步

1. 完成独立 CI 工作项的最小修复与本地验收：系统临时目录、macos-15 固定执行器标签；继续原开发分支。
2. 归档修复并按明确授权推送，以精确提交的三组矩阵、候选包构建与校验结果验收；当前不宣称远端通过。
3. 第二阶段 Git/CI 情况核对后安排第三阶段，仍按 3A 交付保护（O24/O03）→验收→3B 报告保护（O17）。第三阶段、合入 main、安装和发布分别安排。

## 当前阻塞

- 远端 CI 未通过：最终提交 `8ff643c` 对应 run `47032988319` 的两组 Ubuntu 回归失败，已通过 Chrome 登录取得日志，唯一失败用例定位到既有试跑脚本的 /private/tmp 依赖（本地故障注入复现，尚未远端重跑）。macOS 在启动前报告 runner 配置不受支持。第二阶段已修复 O04；38 项本地跳过、真实项目及 R06-01/R06-02 等边界仍保留。

## 新会话开发接手

- 工作目录：`/Users/yizhoucp/Documents/agent-workflow`。后续第二、三阶段继续使用 `fix-phase1-capability-init-20261202`，按阶段提交和验收；四份方案和工作流资料随该分支纳入 Git。
- 阅读顺序：`AGENTS.md` → `.agent-workflow/README.md` → 本文件 → 第一阶段完整方案；先看第二、三阶段摘要了解关联边界，到相应阶段再展开。源文档折叠区是历史评审，当前实施范围以三份定稿方案为准，不重新逐项审批已确认取舍。
- Git 归档快照（2026-12-03）：实现与验收分别保存为 `f7f15c0`、`43aeabc`；`86d795a` 承接本地 main 的 `4b0373e`；`557b602` 完成剩余资料归档并已推送。原 27 份资料全部受 Git 管理。远程 main 读回仍为 `e80b793`；归档提交的 CI 未通过，详见[代码状态](work-items/W-20261202-phase1-capability-init/code-state.md)和[远端证据](work-items/W-20261202-phase1-capability-init/progress/remote-ci-evidence.json)。
- 工作项核对：原有 12 个已完成工作项保留（包括第一、二阶段）；当前接手 `W-20261203-ci-portability`，先读其当前状态、需求、诊断与验证记录。第一、二阶段验收和原 CI 日志保持历史原文。
- 开工仍须读项目规范、模块索引、[质量门禁中的三阶段开发约束](../20-gates/quality-gates.md#本次三阶段开发约束)、安全门禁及对应源码。质量门禁保留已定稿范围，明确兼容、写入顺序、独立复现和每阶段已知限制更新。测试需说明证明什么、未证明什么；规划期探针是缺陷证据，不是修复后验收。`/private/tmp` 探针不作为接手前提，后续正式测试从方案场景构建。
- 边界：保留既有架构、默认能力、正常流程和用户资料；范围扩大或影响主要能力时暂停对应子项。当前已授权独立修复 CI 平台兼容、提交并推送当前开发分支、完成远端三环境验证。未授权合入或推送 main、安装、发布或第三阶段开发。

## 当前风险摘要

- 三个外部案例尚未迁移或试跑；这不是当前版本发布阻塞，而是后续兼容性验证范围。
- 本地源码分为基础工作流和多项目模块，必须组合构建发行包；安装内容变化需重新核对，不能只比较版本号。
- 38 项服务环境、PostgreSQL 和 Neo4j 专用测试本轮跳过；跨机器并发、真实硬件断电不在本轮验收范围。
- 远端矩阵已核验为未通过，本轮最新核查绑定第一阶段最终 HEAD `8ff643c`，后续提交推送会再次触发 CI，不能沿用先前结果宣称通过；开源许可证策略仍待后续治理。产品版本、发行包模板结构版本与各项目现有记录结构分别管理。

## 工作项摘要

- 当前工作项：`W-20261203-ci-portability`，系统临时目录与 macOS 执行环境的独立修复，远端验收待执行。
- 最近完成：`W-20261203-phase2-check-record`，第二阶段本地实施、验收与两笔 checkpoint，见[checkpoint 记录](work-items/W-20261203-phase2-check-record/progress/004-git-checkpoint.md)。
- 最近完成：`W-20261202-phase1-capability-init`，第一阶段能力配置与初始化兼容修复（本地验收，未发布；远端 CI 未通过）。
- 最近完成：`W-20261201-local-upgrade`，本机安装与当前仓库工作流升级。
- 最近完成：`W-20261125-release-governance`，第一批发布治理与本地候选验证。
- 最近完成：`W-20261126-upgrade-experience`，统一升级体验与保护，并完成 `1.2.0` 正式发布。
- 最近完成：`W-20261125-mainline-promotion`，实验版主线采用、v5 备份与安装核对。
- 最近完成：`W-20260715-multi-work-items`。
- 最近完成：`W-20260715-workflow-upgrade`。
- 跨任务阻塞：第二阶段本地验收完成；远端 CI 的既有试跑路径与 runner 问题仍待单独处理。
