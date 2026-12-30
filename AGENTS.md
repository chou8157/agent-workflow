# AGENTS.md

## 项目概览

- 项目名称：`agent-workflow`
- 项目类型：Codex skill 开发项目
- 当前核心产物：`agent-workflow/`
- 项目状态：见 `.agent-workflow/30-records/current-status.md`
- 当前需求/任务：见 `.agent-workflow/30-records/work-items/`

## 必须遵守

- 必须始终用中文回答。
- 必须先阅读本文件，再按任务类型阅读 `.agent-workflow/` 中的相关文档。
- 必须保护用户已有改动，不得擅自回滚或覆盖未确认内容。
- 有歧义时必须先提问确认，不得猜测。
- 面向用户或智能体阅读的文档、脚本帮助和脚本输出必须中文为主。
- 涉及安装同步到 `/Users/yizhoucp/.codex/skills/agent-workflow` 时，必须确认这是工作区外写入。

## 智能体工作流入口

- 工作流总入口：`.agent-workflow/README.md`
- 项目状态：`.agent-workflow/30-records/current-status.md`
- 工作项：`.agent-workflow/30-records/work-items/`
- 任务流程：`.agent-workflow/00-core/workflow.md`
- 项目规范：`.agent-workflow/10-project/conventions.md`
- 项目理解：`.agent-workflow/10-project/`
- 模块索引：`.agent-workflow/15-modules/`
- 任务门禁：`.agent-workflow/20-gates/`
- 记录沉淀：`.agent-workflow/30-records/`

完整包的 `global-registry` 用户级自动登记默认开启，实际状态以本机 `policy show` 为准。登记只保存项目身份、位置、显式关系和管理历史，不会自动建立上下级关系。工作项、活动与交付仍以项目本地记录为准。

## 新 session 接手顺序

1. 读 `AGENTS.md`。
2. 读 `.agent-workflow/README.md`。
3. 读 `.agent-workflow/30-records/current-status.md`，了解项目公共状态。
4. 选择目标工作项后，读其 `README.md`、`current-status.md` 和 `work-item.md`。
5. 若继续开发 skill，读 `.agent-workflow/15-modules/agent-workflow-skill.md` 和 `agent-workflow/SKILL.md`。
6. 若继续调试脚本，读 `.agent-workflow/10-project/conventions.md` 和对应脚本。

## 当前重点

- `1.4.0` 于 2026-12-21 合入 `main` 并正式发布，GitHub Latest 标签 `v1.4.0` 固定于 `c53145f`。沿用 beta.5 运行逻辑和 v7，见 `W-20261221-release-1-4-0`。本机已于 2026-12-23 切换至 `2.0.0-beta.1` 个人试用，见 `W-20261223-local-2-0-0-beta-1-trial`。

- `1.4.0-beta.5` 已于 2026-12-21 从实验分支预发布，标签固定于 `65556e4`，沿用 v7。分支和标签 CI、公开包 93 文件校验及隔离更新回滚均通过，见 `W-20261221-release-1-4-0-beta-5`。
- `1.4.0-beta.4` 已于 2026-12-18 从实验分支预发布，标签固定于 `4ffeba7`，沿用 v7 规则。分支和标签 CI、93 文件公开包校验及隔离更新回滚已通过，见 `W-20261217-release-1-4-0-beta-4`。上一版 beta.3 标签固定于 `52f6e9a`。
- 上一稳定发行是 `1.3.0`，标签 `v1.3.0` 固定于 `9b8f0cf`；`1.4.0-beta.2` 已于 2026-12-11 从实验分支发布，标签固定于 `ea7622b`，采用 v7 规则，见 `W-20261211-release-1-4-0-beta-2`。本机运行包已于 2026-12-14 更新为 beta.2，92 文件校验通过；当前项目同步见 `W-20261214-local-beta2-upgrade`。`v1.4.0-beta.1` 保留追溯；原主线结构 v5 保存在标签 `v5-20261125`。
- 完整运行包由 `agent-workflow/` 与 `experiments/frontier/` 组合构建，不能仅复制基础源码目录替代发行包。
- 本机已于 2026-12-21 更新至 beta.5，beta.4 备份及回滚预检通过。当前项目沿用 v7，无需迁移，见 `W-20261221-local-beta5-upgrade`。上次更新及 beta.3 备份见 `W-20261218-local-beta4-upgrade`。beta.2 的 92 文件备份已核验。旧 `1.3.0` 保存在更新事务 `0dc2ca49099f4c2b84e9bb892b8263b6` 的 `before/` 中，87 文件校验通过。旧 `1.2.0` 备份继续保留。历史安装与仓库 v6 升级见 `W-20261201-local-upgrade`，主线切换历史见 `W-20261125-mainline-promotion`。
- 当前源码由 Git 管理，`main` 跟踪公开仓库 `chou8157/agent-workflow`。发布与版本治理第一期见 `W-20261125-release-governance`；维护说明见 `docs/releasing.md`，发布与实际安装分别安排。

## 禁止事项

- 禁止把推断写成确认事实。
- 禁止伪造测试或验收结果。
- 禁止无确认大幅改写已有入口文件或安装版 skill。
- 禁止静默迁移或删除旧工作流目录。
- 多个进行中工作项而用户未指定目标时，必须先询问，不能猜测。

## 版本与增量更新

<!-- agent-workflow:versioned-upgrade-v6 -->
版本升级和本地活动规则见 `.agent-workflow/00-core/versioning.md`。已有项目先做只读计划，再执行已授权的升级；保留原文档、任务和历史，状态与活动统一使用当前安装的脚本，升级前结束旧写入。实际活动只在本项目记录，日期未知保持未知，跨项目关联按需启用。

- 工作项 `progress/` 只保存可读 Markdown；用户明确要求保留的原始证据使用同级 `evidence/` 和逐文件授权清单，旧项目先生成建议，不自动删除历史资料。
