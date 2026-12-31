# agent-workflow Skill 模块

## 代码位置

- `agent-workflow/SKILL.md`
- `agent-workflow/references/`
- `agent-workflow/assets/templates/`
- `agent-workflow/scripts/`
- `agent-workflow/agents/openai.yaml`
- `experiments/frontier/build_release.py`、`release_update.py`：完整包构建、校验与安装事务。
- `VERSION`：当前产品构建版本；`docs/releasing.md`：维护者发行流程。

## 模块职责

- 为 Codex 提供项目智能体工作流的生成、使用、记录、改进、自检、迁移、共享工作流和多工作项上下文能力。

## 主要入口

- Skill 入口：`agent-workflow/SKILL.md`
- 自检脚本：`agent-workflow/scripts/check_workflow.py`
- 脚手架脚本：`agent-workflow/scripts/scaffold_workflow.py`
- 工作项脚本：`agent-workflow/scripts/task_context.py`
- 工作项状态：每个工作项目录的 `.state.json`
- 2.0.0 实验分支用 `agent-workflow/scripts/resume_context.py` 只读定位。`finalize_context.py` 与 `finalize_transaction.py` 协调单项保存，组合入口为 `experiments/frontier/light_cli.py closeout`。见[试用 A](../30-records/work-items/W-20261222-2-0-0-trial-a/code-state.md)。
- 试用 B 的 `light_cli.py handoff` 和受保护的 `closeout` 用 `experiments/frontier/handoff.py` 核对运行包、父链、引用和写入快照。见[跨端交接](../30-records/work-items/W-20261222-2-0-0-trial-b/code-state.md)。
- 试用 C 通过 `agent-workflow/scripts/workspace.py` 管理日常快照、独立归档和选择性导入。见[模块分工与权限边界](../30-records/work-items/W-20261223-2-0-0-trial-c/code-state.md)。
- `2.0.0-beta.2` 中 `workspace_store.py` 管理本机许可，`workspace_backup.py` 仅在手动导出入口接受外部成果清单，`workspace_coverage.py` 解释各阶段核验范围。新增持续授权前参看[旧端配置对照](../30-records/work-items/W-20261231-beta3-review/progress/001-备份范围与旧端对照.md)。
- B3-01 在 `workspace_files.py` 处理日常文件授权预览、目录绑定和按文件查询历史，`workspace_store.py` 用 `files-v1` 隔离旧写入端。见[用法与回退](../../agent-workflow/references/workspace-mode.md)及[验证记录](../30-records/work-items/W-20261231-beta3-files/progress/001-指定文件开发与验证.md)。
- B3-02 通过 `workspace_inventory.py` 读取单目录候选元数据，`workspace_files.py` 复核清单和序号，`workspace_assets.py` 在打开前复查所选文件。见[目录选择](../30-records/work-items/W-20261231-beta3-directory/progress/001-目录候选与选择.md)及[成本对照](../30-records/work-items/W-20261231-beta3-validation/progress/002-备份成本.md)。
- B4-01 在 `workspace_backup.py` 为本轮日常采集创建筛查记录，`workspace_assets.py` 完整复读后按原件和许可复用。B4-03 由 `task_context.py list --brief` 调用 `resume_context.py` 只读浏览。版本展示由 `build_release.py` 核对。见[开发记录](../30-records/work-items/W-20261231-beta4-development/current-status.md)。
- `scripts/followup.py` 查询项目待办和历史，按需保存本地反馈。`scripts/followup_sources.py` 读取原始看板、候选、待修复项及明确关联的工作项。见[跟进说明](../../agent-workflow/references/followup-mode.md)。
- 升级脚本：`agent-workflow/scripts/upgrade_workflow.py`
- 统一升级入口：`agent-workflow/scripts/unified_upgrade.py`
- 文档基线与三方合并：`agent-workflow/scripts/document_baseline.py`
- 项目升级事务与恢复：`agent-workflow/scripts/project_upgrade_transaction.py`
- 评估记录：`agent-workflow/evaluation-notes.md`

## 关键依赖

- 模板资产：`agent-workflow/assets/templates/`
- 渐进式披露文档：`agent-workflow/references/`
- 安装目标：`/Users/yizhoucp/.codex/skills/agent-workflow`

## 注意事项

- 文档内容必须中文为主。
- 修改本地 skill 后，如需 Codex 重启后生效，必须同步安装版。
- `AGENTS.md` 和 `.agent-workflow/` 是当前项目接手入口，不要与 skill 模板目录混淆。
- 本记录只做轻量索引，不替代源码和文档阅读。

## 阅读记录

- 最近阅读：2026-12-03。
- 来源：1.2.0 统一升级编排、文档保护、项目事务实现、完整回归和独立发行包验证。
- 结论：产品版本由根 VERSION 提供，完整组合包生成发行信息；统一入口编排工具更新和项目升级，文档基线与项目事务保护均按明确项目范围执行，默认不更新本机安装或迁移外部项目。

## 1.3.0 发布边界

三阶段修复已合入主线，1.3.0 已正式发布并于 2026-12-03 使用下载资产更新本机安装，证据见 W-20261203-release-1-3-0。公共 CLI/API、退出码、状态格式与明确升级影响见 `docs/compatibility.md`；完整包组合构建不变，结构保持 v6。发行来源固定为 9b8f0cf，后续记录提交不改变标签或资产。

## 1.4.0-beta.2 预览：PF-003 产物治理与结构 v7

产物规则集中在 `agent-workflow/scripts/artifact_policy.py`，由检查、收口和活动写入复用。模板与当前项目进入 v7；旧项目升级只建议和诊断，不自动删除。beta.2 已发布且下载资产已核验，本机已于 2026-12-14 更新为 beta.2/v7，当前项目同步见 W-20261214-local-beta2-upgrade；实现见 W-20261210-progress-artifact-governance，发布证据见 W-20261211-release-1-4-0-beta-2。

## 1.4.0-beta.2 预览：日常任务协作与全局登记

共用规则在 `agent-workflow/references/collaboration-mode.md`，基础和组合入口均接入；按上下文调用七类能力，不新增阶段状态或项目模板。收尾脚本保留旧指纹，新记录通过写后快照识别重放，全仓文件列表明确为非归属快照。默认关闭的全局登记簿由组合包提供，详见 W-20261210-adaptive-collaboration、W-20261209-global-registry-p1 和 `registry-mode.md`；实际安装已于 2026-12-14 更新为 beta.2。

登记与关系入口位于 `experiments/frontier/global_registry.py` 和 `global_registry_cli.py`。兼容接入经 `light_cli.connect`、`node_workflow.join` 到 `SQLiteRegistry.apply`，子树汇总在 `node_workflow.aggregate` 逐个核对项目绑定。涉及旧关系切换时先查[隔离复现与风险](../30-records/work-items/W-20261215-global-registry-evolution/validation-log.md)。

## 1.4.0-beta.3 预发候选的登记簿迭代

当前源码由用户级策略控制自动登记。`unified_upgrade.py` 负责明确清单的批量预检和升级，`project_upgrade_transaction.py` 负责单项目写入与恢复。`experiments/frontier/registry_migration.py` 单独管理完整旧 SQLite 库的计划、备份、切换与恢复。操作边界见[工作项](../30-records/work-items/W-20261215-global-registry-evolution/current-status.md)。
