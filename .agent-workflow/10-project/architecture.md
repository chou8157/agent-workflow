# 架构理解

## 当前架构概述

`agent-workflow` 由文档路由、模板和确定性 Python 脚本共同组成。`SKILL.md` 保持精简，详细流程在 `references/`，模板在 `assets/templates/`；基础脚本负责结构、任务、收口和升级，`experiments/frontier/` 提供结构化活动、多项目读取、全局登记簿及发行治理。完整运行包组合两部分，不能用基础目录替代。（状态：已确认；来源：当前入口与组合包构建）

## 核心模块

| 模块 | 位置 | 作用 | 状态 | 来源 |
|---|---|---|---|---|
| Skill 入口 | `agent-workflow/SKILL.md` | 定义触发场景、模式路由、核心规则和脚本入口 | 已确认 | 文件结构 |
| 模式文档 | `agent-workflow/references/` | 拆分 init/use/record/improve/check/migrate/shared 等流程 | 已确认 | 文件结构 |
| 模板资产 | `agent-workflow/assets/templates/` | 提供 `AGENTS.md`、`.agent-workflow/` 和 `.agent-workflow-shared/` 模板 | 已确认 | 文件结构 |
| 自检脚本 | `agent-workflow/scripts/check_workflow.py` | 检查项目工作流结构，并可补齐低风险缺失项 | 已确认 | 脚本和测试 |
| 脚手架脚本 | `agent-workflow/scripts/scaffold_workflow.py` | 从模板生成单项目或共享工作流目录 | 已确认 | 脚本和测试 |
| 工作项脚本 | `agent-workflow/scripts/task_context.py` | 创建、列出、查看和更新工作项生命周期状态 | 已确认 | 脚本和测试 |
| 基础收口 | `agent-workflow/scripts/finalize_context.py` | 记录明确摘要与测试，读取 Git 路径并兼容旧收口指纹；不管理分支/worktree | 已确认 | 当前脚本与第二阶段回归 |
| 活动与报告 | `experiments/frontier/light_cli.py`、`activity_closeout.py`、`light_report.py` | 本地证据活动记录，按 self/subtree 读取事实并渲染报告；self 无需关系库 | 已确认 | 当前 CLI 与回归 |
| 全局登记簿 | `experiments/frontier/global_registry.py`、`global_registry_cli.py`、`experiments/frontier/skill/references/registry-mode.md` | 默认关闭的用户级项目身份、路径和显式关系登记；支持扫描、补账、迁址、注销、查询、备份和恢复 | beta.2 预览 | P1 实现与组合包说明 |
| 升级脚本 | `agent-workflow/scripts/upgrade_workflow.py` | 检查结构版本，补齐安全结构并生成入口文档建议 | 已确认 | 脚本和测试 |
| 统一升级与发行 | `unified_upgrade.py`、`project_upgrade_transaction.py`、`experiments/frontier/build_release.py`、`release_update.py` | 按明确范围编排升级、文档保护、构建与包校验、安装更新/回滚 | 已确认 | 当前源码与独立包回归 |
| 评估记录 | `agent-workflow/evaluation-notes.md` | 记录达尔文式评估、小优化、验证和残留风险 | 已确认 | 文件内容 |

## 数据流 / 调用流

1. 用户通过自然语言或 `$agent-workflow` 触发 skill。
2. `SKILL.md` 判断模式，并指引读取对应 `references/*.md`。
3. 初始化或自检时，优先调用 `scripts/scaffold_workflow.py` 或 `scripts/check_workflow.py`。
4. 初始化按 profile/明确能力复制模板；检查与补缺共用路径规则，仅新增有效清单中同版本的缺失结构，状态文件复用权威任务读取。版本/旧任务迁移另走对应预检。
5. 涉及开发需求时，智能体先选择 `30-records/work-items/<ID>/`，按收口流程沉淀真实进展；活动通过安装版 `light_cli.py record` 写入证据，报告只读取派生。
6. 只有跨任务的事实才更新项目根 `30-records/`。
7. 启用全局登记簿后，项目本地工作项和活动仍是权威事实；中央登记簿只保存身份、路径和显式关系，不替代本地记录。

## 已知架构债务

- 基础收口已在单写者、稳定工作区前提下用写后快照处理重复提交；Git 状态仍不能证明工作归属，R06-02 归属判断与并发事务恢复继续保留限制。（状态：已确认；来源：W-20261210-adaptive-collaboration 与当前 finalize）
- 已有 Git 路径读取，未实现自动创建/切换/清理分支或 worktree 的管理。（状态：已确认；来源：当前脚本入口）
- 已有产品/结构版本、发行清单校验及统一更新入口，但不等于无人值守同步安装；安装和发布分别授权。（状态：已确认；来源：统一升级、发行说明）
- beta.2 封板提交的 Ubuntu 22.04/Python 3.8、Ubuntu 24.04/Python 3.12、macOS 15/Python 3.12 CI 已通过；不能据此宣称所有真实项目或专用服务环境已验收。（状态：已确认；来源：W-20261211-release-1-4-0-beta-2）

以上为 2026-12-11 的架构说明，安装状态于 2026-12-14 更新；历史 evaluation-notes 保留其当时的评估语境。

## 版本控制与发布边界

- 源码根目录为 `/Users/yizhoucp/Documents/agent-workflow`，默认主线为 `main`；`1.4.0-beta.2` 从 `feat-global-registry-p1-20261209` 的 `ea7622b` 发布，后续维护记录留在该分支，未改变 `main` 或其他分支；本机安装已按 2026-12-14 的独立授权更新。（状态：已确认；来源：当前 Git 状态与发布工作项）
- 公开远端为 `git@github.com:chou8157/agent-workflow.git`。（状态：已确认；来源：Git remote）
- `/Users/yizhoucp/.codex/skills/agent-workflow` 是运行安装版，不是开发源目录；修改源码后必须经确认再同步安装版。（状态：已确认；来源：项目规范）
- 当前稳定发行仍为 `1.3.0/v6`；真实安装于 2026-12-14 更新为 `1.4.0-beta.2/v7`，当前项目文档同步完成，见 W-20261214-local-beta2-upgrade。安装使用完整下载组合包，不能只复制基础目录。（状态：已确认；来源：发布工作项与构建器）
