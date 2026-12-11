# 当前状态

## 项目状态（结构化）

```yaml
project_status: maintenance
current_phase: delivery_governance_bugs_pushed
primary_work_item: W-20261211-delivery-governance-bugs
updated_at: 2026-12-11
```

以上字段用于机器读取；项目目标、阶段判断、风险和下一步仍记录在下文。

## 基本信息

- 最近更新：2026-12-11
- 本轮结果：[交付判定与路径一致性缺陷修复](work-items/W-20261211-delivery-governance-bugs/README.md)已完成 BUG-03/04/08 最终包的三个独立 Agent 真实场景验收；内容漏检退化已修复复验，完整回归 1488 passed / 38 skipped，双解释器定向各 302 passed，临时安装/更新/回退通过；修复 `982a20d` 与记录 `60cb2d2` 已推送开发分支，`60cb2d2` 三环境 CI 成功，未合并、修改真实安装或发布。其余遗留项保持原范围，#5+#6 建议下一独立工作项优先安排。
- 当前目标：开发并稳定 `agent-workflow` Codex skill，用于生成、使用、记录、改进、自检、迁移和恢复多工作项上下文。
- 当前阶段：日常任务协作 Agent 正式验收通过；两项审查问题已修复复验，修订代码全量 1434 passed / 38 skipped、定向 86 passed，真实场景证据已核对。实现 `0b7e368` 与记录 `a515c94` 已推送开发分支，a515c94 三环境 CI 成功，本需求工作项已完成收尾；实际安装保持不变，详见当前工作项。此前 PF-003 已完成本地修复、验证、历史清理和修复 checkpoint `873fe5f`，已推送实验分支；交接基线 `e1adac3` 的三环境 CI 已通过，本地开发与远端交付阶段收尾。1.3.0 已正式发布并安装；[全局工作流登记簿 P1](work-items/W-20261209-global-registry-p1/README.md)已在 `feat-global-registry-p1-20261209` 完成本地开发、验收、用户确认的收尾与 Git checkpoint。原实现提交 `fb0a372` 在清理后对应 `cbc656d`，已随实验分支推送；尚未合并或安装发布，main 仍保留准备快照。
- 方案入口：[第一阶段已定稿方案](../../docs/plans/1.2.0-phase-1-capability-and-initialization-plan.md)、[第二阶段已定稿方案](../../docs/plans/1.2.0-phase-2-check-and-record-plan.md)、[第三阶段已定稿方案](../../docs/plans/1.2.0-phase-3-input-output-protection-plan.md)；问题分类和历史证据见[源文档与阶段索引](../../docs/plans/1.2.0-module-review-and-iteration-proposal.md)。
- 最近升级：本机安装于 2026-12-03 使用已核验正式下载资产更新为 `1.3.0`，保留 `1.2.0` 完整备份。新安装版检查当前项目为 complete / v6，无迁移与文档审阅待办；2026-12-01 的结构升级历史见 `W-20261201-local-upgrade`。
- 版本边界：源码 VERSION、正式发行和真实安装均为 1.3.0；正式发行模板与安装版为 v6，本分支源码模板及自用规则已因 PF-003 进入 v7（未发布）；下载资产、真实安装和项目状态均有独立证据。后续记录提交不改变 v1.3.0 标签或发行来源。

## 已完成

- 2026-12-09 P1 本地开发收尾：完成边界及后续授权见[收尾记录](work-items/W-20261209-global-registry-p1/progress/005-本地开发收尾.md)，不代表功能已进入 main 或正式安装。
- 2026-12-03 正式发布并安装 `1.3.0`：两解释器各 1331 passed / 38 skipped，最终包 51 命令隔离验收；发行 SHA 的候选/main/标签三环境 CI 成功，实际下载及 87 文件完整性通过，见 `W-20261203-release-1-3-0`。

- 2026-12-03 三阶段与 CI 修复已快进合入 main 并推送；同日形成下一正式版本计划，该工作项结束时尚未发布或安装，见 `W-20261203-main-integration`。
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

- BUG-03/04/08 已通过最终包[独立场景验收](work-items/W-20261211-delivery-governance-bugs/progress/003-独立场景验收.md)；候选仍为 1.3.0，正式安装前须准备新版本，不能覆盖同版本不同内容。见[验证记录](work-items/W-20261211-delivery-governance-bugs/validation-log.md)与[代码状态](work-items/W-20261211-delivery-governance-bugs/code-state.md)。本轮修复 `982a20d` 和记录 `60cb2d2` 已推送，`60cb2d2` 三环境 CI 成功，见 [开发分支推送](work-items/W-20261211-delivery-governance-bugs/progress/005-开发分支推送.md)；合并和安装发布后续安排，本次交接文档提交的 CI 在结束前独立核对。以下为此前工作项的交接。

- W-20261210-adaptive-collaboration 已[通过 Agent 正式验收](work-items/W-20261210-adaptive-collaboration/progress/004-正式验收.md)：独立审查问题已闭环，全量回归与修订包外运行通过，协作场景证据保持有效。本地 checkpoint、分支推送及三环境 CI 已完成，工作项 completed，见[推送与收尾](work-items/W-20261210-adaptive-collaboration/progress/006-推送与收尾.md)。本次会话可以结束，合并、安装和发布后续单独安排。以下 P1/PF-003 条目保留为既有成果交接。

1. P1 本地工作项已完成；其历史 checkpoint `fb0a372` 在清理分支对应 `cbc656d`，后续从该实现 及其后的[代码状态](work-items/W-20261209-global-registry-p1/code-state.md)继续，保护已有改动，不重新开发或把早期草稿作为当前成果。
2. 实验分支已推送，e1adac3 的远端三环境检查通过，见 [最终交接](work-items/W-20261210-progress-artifact-governance/progress/004-会话收尾与接手.md)。下次先核对实际 HEAD 与后续记录提交的 CI；合并 main、安装同步、发布和真实项目原件迁移仍分别授权。
3. 当前项目无需重新初始化或迁移；外部项目升级先只读计划。已后移功能、服务环境验证及许可证治理继续保留，不自动开展。
4. 1.3.0 遗留问题继续按[公共看板](fix-backlog/README.md)申领，不混入 P1。
5. [PF-003 产物治理](work-items/W-20261210-progress-artifact-governance/README.md)已完成本地修复、验证与 checkpoint `873fe5f`，已推送开发分支，后续安装及主线整合分别授权；旧 SHA 对应关系见该项代码状态。

## 本项目发布治理

- 本项目的[发布流程](../10-project/release-process.md)已接入工作流入口，具体发行要求继续引用 `docs/releasing.md`；按实际状态恢复，不要求重复创建分支或从头执行。
- 后续实际使用按工作项留事实，并更新[发布经验索引](release-experience.md)；目前仅有历史案例起点，新增流程尚无后续真实发布的使用效果证据。
- 本次为项目文档维护，不开启新版本发布或通用能力开发。未来执行使用当前请求与对应工作项的授权，旧发布清单不自动延续到新版本。

## 讨论中的候选能力

- 当前讨论形成五条可能的能力主线：项目状态迁移、并行工作、多节点编排、可视化展示、全局登记与根节点；用户想法、初步建议和现状观察见[候选能力想法记录](capability-ideas.md)。
- 全局登记方向已完成选型、P1 实现及 V01–V12 本地验收：采用“扫描发现 + SQLite 单一权威”，默认不启用、不在线双写；P1 提供 JSON 导出，旧后端停写迁移后移。详见[最终方案](../../docs/research/2026-12-08-global-workflow-registry-route-selection.md)和[P1 验证记录](work-items/W-20261209-global-registry-p1/validation-log.md)，当前成果仅在实验分支。
- 外部参考：AOCI-CODE 已完成只读调研并记录（机制、规模、安全威胁模型、验证设计），当前建议立场为“浅集成、按需启用、不深度绑定”，**不是决策、未立项**；现状是已初始化一个项目的代码结构、尚未实测效果。详见[调研记录](../../docs/research/2026-12-08-aoci-code-reference.md)。
- 除已单独立项的全局登记 P1 外，其余内容仍只作为讨论记录，未形成正式需求、版本安排或实施授权。

## 当前阻塞

- P1 与治理修复的本地开发、分支推送及 e1adac3 三环境 CI 已完成，无本阶段未解决的验收失败；真实使用效果、安装与主线整合另行安排，不能由候选 CI 代替。
- 历史发布的服务环境、外部真实项目及 R06-01/R06-02 等后移边界继续保留，不视为 P1 已验证范围。

## 新会话开发接手

- 工作目录：`/Users/yizhoucp/Documents/agent-workflow`。原准备基线为 `main`、HEAD `686f788`、源码版本 `1.3.0`、Python `3.8.3`；准备资料已在 `3e8f33d` 推送 main，后续从补齐审查记录的 main 建立实验分支。接手先核对实际分支与 `code-state.md`，保护已有改动。
- 阅读顺序：`AGENTS.md` → `.agent-workflow/README.md` → 本文件 → P1 的 `README.md` / `current-status.md` / `work-item.md` → `development-readiness.md` → [最终方案](../../docs/research/2026-12-08-global-workflow-registry-route-selection.md)及对应门禁。
- 已冻结边界：旧 frontier 独立网络不进入 P1 迁移；只有统一事务升级自动补登记，直接 `apply-safe` 后续显式 `reconcile`。无待澄清的开发前置项。
- 修改前基线仅保留为历史；当前 P1 正式本地验收及未验证项统一见工作项 `validation-log.md`，不把路线原型或准备基点 CI 当作当前功能证据。
- 开工仍须读项目规范、模块索引、质量门禁、安全门禁及对应源码；测试需说明证明什么、未证明什么。历史发布记录和 `/private/tmp` 探针均不是 P1 接手前提。
- 授权边界：准备资料提交/推送 main、独立分支建立、P1 本地实施、收尾与本地 checkpoint，以及 PF-003 修复、当前分支历史治理和本地 checkpoint 已获授权；实验分支推送已获后续授权并执行，功能合并 main、版本准备、发布、真实项目原件迁移和工作区外安装同步仍分别授权。

## 当前风险摘要

- P1 本地实现与验收已完成；e1adac3 已通过 Ubuntu 22.04/Python 3.8、Ubuntu 24.04/Python 3.12 和 macOS 15/Python 3.12 的远端回归与候选包校验。真实断电、网络文件系统、跨设备和多 worktree 仍不在 P1 承诺范围内。
- 三个外部案例尚未迁移或试跑；这不是当前版本发布阻塞，而是后续兼容性验证范围。
- 本地源码分为基础工作流和多项目模块，必须组合构建发行包；安装内容变化需重新核对，不能只比较版本号。
- 38 项服务环境、PostgreSQL 和 Neo4j 专用测试本轮跳过；跨机器并发、真实硬件断电不在本轮验收范围。
- 修复提交 `7dda479` 的三环境 CI 已通过；后续资料提交会再次触发 CI，必须核对对应 HEAD。38 项专用服务环境仍未验，未采集行 / 分支覆盖率，不能承诺所有外部项目或生产行为。开源许可证策略仍待后续治理。产品版本、模板结构与项目记录结构分别管理。

## 工作项摘要

- 最近完成：[交付判定与路径一致性缺陷修复](work-items/W-20261211-delivery-governance-bugs/README.md)，BUG-03/04/08 最终包独立验收通过，已回写公共看板；修复 `982a20d` 与记录 `60cb2d2` 已推送开发分支，`60cb2d2` 三环境 CI 成功，正式安装未更新。
- 最近完成：[日常任务协作能力与收尾可靠性](work-items/W-20261210-adaptive-collaboration/README.md)，实现、验收与 checkpoint 已完成，`0b7e368` / `a515c94` 已推送且 a515c94 三环境 CI 成功；工作项 completed，收尾记录随本轮交付，未合并或安装发布。
- 最近完成：`W-20261210-progress-artifact-governance`；157 个产物清理、v7 门禁及当前分支历史重写完成，修复 checkpoint 为 `873fe5f`，已随开发分支推送；main、其他分支/标签及安装保持。
- 最近完成：`W-20261209-global-registry-p1`，用户确认本地开发与验收收尾并已完成本地 checkpoint；原实现 `fb0a372` 在清理后对应 `cbc656d`，已随实验分支推送；未合并 main 或安装发布。
- 最近完成：`W-20261208-global-registry-route-validation`，扫描、JSON、SQLite 三路线真实实验、组合验证、微基准和最终选型；未接入稳定版或安装版。
- 最近完成：`W-20261203-release-1-3-0`，1.3.0 正式发行、下载核验、实际安装、当前项目复核及 Git 记录归档。
- 最近完成：`W-20261203-main-integration`，main 合并推送及三环境 CI 已完成，发布计划与初始版本评估已归档。
- 最近完成：`W-20261203-phase3-io-protection`，交付与报告输入输出保护、本地验收、checkpoint 及开发分支推送；169119e 的远端三环境通过；当时尚未发布或安装，现已纳入 1.3.0。
- 最近完成：`W-20261203-ci-portability`，系统临时目录与 macOS 执行环境修复，修复提交三环境 CI 成功，见 [远端验收](work-items/W-20261203-ci-portability/progress/003-remote-acceptance.md)。
- 最近完成：`W-20261203-phase2-check-record`，第二阶段本地实施、验收与两笔 checkpoint，见[checkpoint 记录](work-items/W-20261203-phase2-check-record/progress/004-git-checkpoint.md)。
- 最近完成：`W-20261202-phase1-capability-init`，第一阶段能力配置与初始化兼容修复；旧提交 CI 失败为历史事实，本次累积修复提交三环境已通过；当时未发布，现已纳入 1.3.0。
- 最近完成：`W-20261201-local-upgrade`，本机安装与当前仓库工作流升级。
- 最近完成：`W-20261125-release-governance`，第一批发布治理与本地候选验证。
- 最近完成：`W-20261126-upgrade-experience`，统一升级体验与保护，并完成 `1.2.0` 正式发布。
- 最近完成：`W-20261125-mainline-promotion`，实验版主线采用、v5 备份与安装核对。
- 最近完成：`W-20260715-multi-work-items`。
- 最近完成：`W-20260715-workflow-upgrade`。
- 跨任务状态：第一、二、三阶段与 CI 修复已合入 main 并纳入正式 1.3.0；真实安装已在下载核验后切换，当前项目检查完成。
