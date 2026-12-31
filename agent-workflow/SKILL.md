---
name: agent-workflow
description: 创建、使用、记录、优化、自检和迁移项目智能体工作流。适用于项目接手、需求对齐、开发准备、进入开发、测试验证、验收、git checkpoint、任务收尾，以及初始化、升级、记录、多项目关联和全局登记；按上下文选择所需能力。
metadata:
  version: "2.0.0-beta.2"
---

# 智能体工作流

使用本 skill 为项目创建和维护一套可控的 智能体工作流。核心产物是分层的 `.agent-workflow/` 目录；`AGENTS.md` 是项目根目录入口，必须完整但不要承载长篇项目百科。项目公共知识只保留一份；需求、任务和缺陷使用工作项目录隔离各自上下文。

## 第一步

每轮先单独读取本轮权限要求，等结果返回、核清范围后再读获准资料。禁止合读或并行预取。旧会话继续时同样适用。

只读查看状态和接手已有工作可直接读 `references/use-mode.md`，保留项目强制规则，未确认目标不执行。其他请求先阅读 `references/operating-model.md`，确认模式路由和安全边界；然后只阅读当前模式对应的 reference 文件。不要默认加载所有 reference，避免上下文膨胀。

记录或接手时，关键口径须追溯到用户原话或原始规则。工作项自述不能证明用户确认。未明确的编号合并等假设若影响结果，分列差异并标待确认，不写成验收要求。

## 模式路由

把用户的自然语言意图映射到内部模式：

- 查项目待办、历史去向、登记或追踪用户主动反馈时读 `references/followup-mode.md`。默认只读当前项目。
- 工作空间备份、独立归档、换机、恢复和选择性导入读 `references/workspace-mode.md`。区分本机备份、带出和复用权限。登记簿恢复另行核对。
- **任务协作**：需求对齐、前期准备、进入开发、测试验证、验收、Git checkpoint、进行收尾，先按 `references/collaboration-mode.md` 判断本次目标、已有授权和适用能力，再复用下列模式。关键词出现在问句、否定或引用中不自动成为执行授权；已有授权内的必要工作连续推进。

- **全局登记**。发现、登记、补账、迁址、注销、关系管理及整库迁移按组合包的 `references/registry-mode.md` 执行。用户级自动登记默认开启，只处理当前合格项目。扫描与跨项目操作按明确授权执行。

- **init**：用户要求首次初始化工作流、创建 AGENTS.md 或生成 `.agent-workflow/`。读取 `references/init-mode.md` 和 `references/document-structure.md`；接手已有工作流用 `use` 恢复，不重新初始化。
- **init shared**：用户提到“多项目”“上下游”“共享链路”“跨仓库工作流”。读取 `references/shared-workflow.md`。
- **use**：用户要求按项目工作流开始开发、恢复上下文或查看当前状态。读取 `references/use-mode.md`。
- **record**：用户说“记录一下”“归档”“沉淀”“更新进展”。读取 `references/record-mode.md`。
- **improve**：用户说“以后都这样”“优化规则”“改工作流”“更新习惯”。读取 `references/improve-mode.md`。
- **check**：用户要求“自检”“检查工作流”“看结构是否完整”。读取 `references/check-mode.md`。
- **migrate**：用户要求迁移旧 `agent_docs/`、`stack-workflow/` 或其他工作流文档。读取 `references/migrate-mode.md` 和 `references/document-structure.md`。
- **upgrade**：用户要求更新 skill、把已生成工作流按版本升级、查看兼容性或恢复更新。读取 `references/upgrade-mode.md`，区分技能程序更新与项目增量升级，不重新初始化已有项目。
- **delivery**：用户要求生成周报、阶段报告、交付、验收或发布说明。读取 `references/delivery-mode.md`。
- **capability**：用户要求按项目规模初始化、启用能力、精简目录或渐进升级。读取 `references/capability-mode.md`。
- **finalize**：本轮实际执行了开发、测试、状态变更或交付操作并准备结束时，默认执行工作流收口。读取 `references/finalize-mode.md`。纯讨论、阅读、规划和未产生项目事实的任务不触发。
- **memory**：用户要求沉淀、索引或恢复项目长期知识。读取 `references/memory-mode.md`，不得把草稿和交付中间物写入 Memory。

如果模式不明确，先问一个简短澄清问题，再写文件。

## 核心规则

- 默认优先处理单项目 `.agent-workflow/`；共享工作流是显式触发的次级能力。
- 必须保留已有 `AGENTS.md`。如果需要大幅改写，先给计划或 diff，等待用户确认。
- 禁止静默迁移或删除旧工作流目录。
- 项目关键事实必须标注来源和状态：`已确认`、`待确认` 或 `推断`。
- `validation-log.md` 只能记录真实执行过的测试、命令或人工验收。
- 临时文件也受当前授权限制。只读或仅准写指定路径时，验证用内存和标准输出，不向范围外的系统临时目录写入。工作项 `progress/` 只保留可读 Markdown 结论。用户明确要求保存原始证据时，按 `references/record-mode.md` 的独立 `evidence/` 授权清单规则执行。
- `current-status.md` 必须保持简短，历史进入 `progress-log.md`。
- 新初始化项目默认创建 `30-records/work-items/`。每个实际开发需求必须归属到一个工作项；公共规则、架构和跨任务记录不得复制到工作项中。
- 未指定目标时可接手唯一进行项或汇总父项下唯一执行子项。多个独立目标或分工不明时先询问。
- Git 分支和 worktree 是可选的代码状态适配能力，未明确启用时不得创建、切换或删除 Git 工作区。
- 实际开发、测试、状态变更或交付完成后默认执行 `finalize` 收口；纯讨论、阅读、规划和未产生项目事实的任务不触发。收口只写入可验证事实，不自动改写项目级判断或 Memory。

## 内置资源

- 模板位于 `assets/templates/`。
- 单项目模板位于 `assets/templates/.agent-workflow/`，入口模板为 `assets/templates/AGENTS.md`。
- 共享工作流模板位于 `assets/templates/.agent-workflow-shared/`。

## 内置脚本

需要稳定生成或检查目录结构时，优先使用脚本：

```bash
python3 path/to/agent-workflow/scripts/scaffold_workflow.py /path/to/project
python3 path/to/agent-workflow/scripts/check_workflow.py /path/to/project
python3 path/to/agent-workflow/scripts/check_workflow.py /path/to/project --fix-low-risk
python3 path/to/agent-workflow/scripts/task_context.py /path/to/project create W-example --title "示例需求"
python3 path/to/agent-workflow/scripts/upgrade_workflow.py /path/to/project plan
python3 path/to/agent-workflow/scripts/upgrade_workflow.py /path/to/project apply-safe
```

`scaffold_workflow.py` 用于首次初始化，CLI 在 profile 上追加额外能力。已有项目新增能力使用 `capability_context.py enable`，缺结构先检查/升级，不重复初始化。首次接入已有 `AGENTS.md` 且缺少工作流入口时，保留原文并生成 `AGENTS.md.agent-workflow-suggestion` 供确认。

`check_workflow.py` 按已启用能力检查结构，并复用任务权威状态读取。`--fix-low-risk` 仅为同版本、有效清单补缺，不修改已有正文或启用能力；缺版本/旧结构先生成升级计划。缺项目状态仅补“事实待核对”的中性骨架，已启用任务缺状态只提醒迁移预检。详见检查模式。

`task_context.py` 用于创建、列出、查看和更新工作项生命周期状态。生命周期状态唯一保存在工作项目录的 `.state.json`；旧工作项先用 `migration-check` 做只读检查。它不执行 Git 操作，也不替代记录模式中的真实事实判断。

`upgrade_workflow.py` 根据结构版本和实际文件生成升级计划，区分结构、工作项迁移、冲突与待审文档。`apply-safe` 只补缺并迁移合法旧状态，保留未知日期；已有入口文档生成建议供审阅。统一入口还会记录文档基线并执行三方合并判断，项目写入通过事务日志和项目锁保护；中断后使用 `unified_upgrade.py recover-project` 恢复。完整发行包的 `release_package.py` 另提供技能程序更新、备份、恢复和回滚，详见升级模式。

`unified_upgrade.py` 用于同时查看已指定的技能包和项目范围，生成绑定当前内容的统一计划，并在明确传入 `--update-tool` 或 `--upgrade-project` 后执行对应步骤。它不会自动下载、扫描或迁移其他项目；工具更新和项目升级始终分别返回结果。

`delivery_context.py` 用于生成和发布独立外部交付物。草稿写入 staging，发布前检查内部路径、内部工作项 ID、未确认判断和敏感字段；published 版本不可原地覆盖。

`capability_context.py` 管理能力模块、依赖、profile 和只读升级建议。默认初始化使用 `minimum`，启用能力前由用户确认，检查和升级不会要求未启用模块存在。

组合包中的 `global_registry_cli.py` 管理用户级登记簿和本机策略。工作项、活动或交付事实保留在项目本地。`artifact_policy.py` 为检查、收口和活动写入提供 v7 产物门禁。

收口时按 `references/finalize-mode.md` 执行：更新目标工作项的状态、进展和真实验证记录；项目级状态、长期 Memory 和外部交付物不因普通开发自动改写。

## 输出要求

向用户汇报时保持简洁，并说明：

- 创建或修改了什么。
- 有哪些内容故意没有修改。
- 哪些文件需要用户确认。
- 如何验证了工作流。
