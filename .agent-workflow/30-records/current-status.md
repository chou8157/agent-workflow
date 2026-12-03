# 当前状态

## 项目状态（结构化）

```yaml
project_status: maintenance
current_phase: main_integrated_release_planned
primary_work_item: W-20261203-main-integration
updated_at: 2026-12-03
```

以上字段用于机器读取；项目目标、阶段判断、风险和下一步仍记录在下文。

## 基本信息

- 最近更新：2026-12-03
- 当前目标：开发并稳定 `agent-workflow` Codex skill，用于生成、使用、记录、改进、自检、迁移和恢复多工作项上下文。
- 当前阶段：三阶段与 CI 修复已从原开发分支快进合入 main，4b0373e → 516e7b8，共 12 笔提交，已推送并读回。main 独立 CI 47075994155 的三环境全部通过；证据见 [主线整合工作项](work-items/W-20261203-main-integration/README.md)。版本复核已撤回直接采用 1.2.1 的建议；先判断公共契约兼容性，再确认版本，尚未改版本或发布。
- 方案入口：[第一阶段已定稿方案](../../docs/plans/1.2.0-phase-1-capability-and-initialization-plan.md)、[第二阶段已定稿方案](../../docs/plans/1.2.0-phase-2-check-and-record-plan.md)、[第三阶段已定稿方案](../../docs/plans/1.2.0-phase-3-input-output-protection-plan.md)；问题分类和历史证据见[源文档与阶段索引](../../docs/plans/1.2.0-module-review-and-iteration-proposal.md)。
- 最近升级：本机安装于 2026-12-01 经授权更新为 `1.2.0`，当前仓库自用工作流同步升为 v6，详见已完成的 `W-20261201-local-upgrade`；本轮不变更安装。
- 版本边界：源码 VERSION、正式发行与本机安装仍为 `1.2.0`；发行包模板和当前仓库结构均为 v6。本次合入代码与规划，不进行版本发布或安装更新。

## 已完成

- 2026-12-03 三阶段与 CI 修复已快进合入 main 并推送；同日形成 下一正式版本计划，尚未发布或安装，见 `W-20261203-main-integration`。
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

1. 核对主线合入及本次资料提交最终 HEAD 的远端 CI，不沿用开发分支旧提交绿灯。
2. 先按 [版本规范评估](../../docs/plans/release-version-assessment.md) 确认公共契约与版本级别，再按 [发布计划](../../docs/plans/next-stable-release-plan.md) 开始版本、CHANGELOG 和候选验收。
3. 候选通过后再安排正式标签/Release；下载发行物核验与实际本机安装分别执行。

## 当前阻塞

- 本轮 CI 路径与 runner 阻塞已解决：`7dda479` / `47054138958` 的三环境全部成功。38 项服务环境测试、外部真实项目及 R06-01/R06-02 等后移边界仍保留；Ubuntu 的 8 项 Darwin 专属跳过由 macOS 环境覆盖。

## 新会话开发接手

- 工作目录：`/Users/yizhoucp/Documents/agent-workflow`；当前在 main。三阶段累计开发分支 `fix-phase1-capability-init-20261202` 已合入并保留。下一轮发布准备按 [下一正式版本发布计划](../../docs/plans/next-stable-release-plan.md) 从最新 main 新建单层发布准备分支，待用户确认后实施。
- 阅读顺序：`AGENTS.md` → `.agent-workflow/README.md` → 本文件 → `W-20261203-main-integration` 的入口、当前状态和需求 → 下一正式版本发布计划。三阶段方案和原验收作为历史依据，按需展开，不重复审批已确认取舍。
- 历史 Git 归档快照（2026-12-03，第一阶段推送时）：实现与验收分别保存为 `f7f15c0`、`43aeabc`；`86d795a` 承接本地 main 的 `4b0373e`；`557b602` 完成剩余资料归档并已推送。原 27 份资料全部受 Git 管理。远程 main 读回仍为 `e80b793`；归档提交的 CI 未通过，详见[代码状态](work-items/W-20261202-phase1-capability-init/code-state.md)和[远端证据](work-items/W-20261202-phase1-capability-init/progress/remote-ci-evidence.json)。
- 工作项核对：原工作项及其验收证据保持；本次以 `W-20261203-main-integration` 承接跨阶段整合和发布规划。旧 CI 失败与当时“尚未推送/合并”记录保留为历史事实，当前状态以本工作项为准。
- 开工仍须读项目规范、模块索引、[质量门禁中的三阶段开发约束](../20-gates/quality-gates.md#本次三阶段开发约束)、安全门禁及对应源码。质量门禁保留已定稿范围，明确兼容、写入顺序、独立复现和每阶段已知限制更新。测试需说明证明什么、未证明什么；规划期探针是缺陷证据，不是修复后验收。`/private/tmp` 探针不作为接手前提，后续正式测试从方案场景构建。
- 边界：本轮已获授权执行合并、推送 main、CI 核查和发布规划归档；产品版本仍为 1.2.0。修改版本、创建发布准备分支、标签/Release 与实际安装尚未执行，按计划分别推进。

## 当前风险摘要

- 三个外部案例尚未迁移或试跑；这不是当前版本发布阻塞，而是后续兼容性验证范围。
- 本地源码分为基础工作流和多项目模块，必须组合构建发行包；安装内容变化需重新核对，不能只比较版本号。
- 38 项服务环境、PostgreSQL 和 Neo4j 专用测试本轮跳过；跨机器并发、真实硬件断电不在本轮验收范围。
- 修复提交 `7dda479` 的三环境 CI 已通过；后续资料提交会再次触发 CI，必须核对对应 HEAD。38 项专用服务环境仍未验，未采集行 / 分支覆盖率，不能承诺所有外部项目或生产行为。开源许可证策略仍待后续治理。产品版本、模板结构与项目记录结构分别管理。

## 工作项摘要

- 最近完成：`W-20261203-main-integration`，main 合并推送及三环境 CI 已完成，发布计划与版本规范复核已归档；1.2.1 初步建议撤回，正式版本未定。
- 最近完成：`W-20261203-phase3-io-protection`，交付与报告输入输出保护、本地验收、checkpoint 及开发分支推送；169119e 的远端三环境通过，未发布或安装。
- 最近完成：`W-20261203-ci-portability`，系统临时目录与 macOS 执行环境修复，修复提交三环境 CI 成功，见 [远端验收](work-items/W-20261203-ci-portability/progress/003-remote-acceptance.md)。
- 最近完成：`W-20261203-phase2-check-record`，第二阶段本地实施、验收与两笔 checkpoint，见[checkpoint 记录](work-items/W-20261203-phase2-check-record/progress/004-git-checkpoint.md)。
- 最近完成：`W-20261202-phase1-capability-init`，第一阶段能力配置与初始化兼容修复；旧提交 CI 失败为历史事实，本次累积修复提交三环境已通过，仍未发布。
- 最近完成：`W-20261201-local-upgrade`，本机安装与当前仓库工作流升级。
- 最近完成：`W-20261125-release-governance`，第一批发布治理与本地候选验证。
- 最近完成：`W-20261126-upgrade-experience`，统一升级体验与保护，并完成 `1.2.0` 正式发布。
- 最近完成：`W-20261125-mainline-promotion`，实验版主线采用、v5 备份与安装核对。
- 最近完成：`W-20260715-multi-work-items`。
- 最近完成：`W-20260715-workflow-upgrade`。
- 跨任务状态：第一、二、三阶段与 CI 修复已合入并推送 main；新的正式版本仅完成发布与版本判定规划，当前安装与已发布版本仍为 1.2.0。
