# 升级模式（upgrade）

## 目标

让技能程序可以连续更新，让既有 `.agent-workflow/` 按结构版本增量升级，保留用户入口、项目事实和历史。产品名称和日常调用保持 `agent-workflow`，不通过重新初始化已有项目完成更新。

## 只盘点历史资料

`python3 -B "$SKILL_ROOT/scripts/unified_upgrade.py" evidence-plan --project "$PROJECT" --json` 列出各工作项原件相对路径和清单问题。只排除清单本身，包含嵌套的同名文件。此操作仅读目录和清单，`content_checked=false`，有缺口时返回 2。核验内容、补写清单和决定保留期限各自需要明确依据。批量和整库预检仍会核验有效清单所列原件的摘要。

## 批量升级已选项目

仅列出已授权目录，每个目录一个 `--project`。在没有中央库时也可独立运行。先查看每项版本、写集、阻断原因和文档建议。用户确认该清单且旧写入器停写后，用相同范围及返回的 `plan_fingerprint` 执行。

```bash
UPGRADE="$SKILL_ROOT/scripts/unified_upgrade.py"
python3 -B "$UPGRADE" batch-plan --project "$FIRST" --project "$SECOND" --json
python3 -B "$UPGRADE" batch-apply --project "$FIRST" --project "$SECOND" --plan-fingerprint "$FINGERPRINT" --json
python3 -B "$UPGRADE" recover-project --project "$INTERRUPTED_PROJECT" --json
```

逐项加锁、复核并提交。成功项保留，失败或中断后先查看未完成事务，仅对相应项目恢复。未知改动或备份损坏时保留现场。重新预检，核对新指纹后重试，跳过已完成项。退出码 0 表示完成，2 表示待执行或待审阅，3 表示有阻断项，4 表示执行失败。批量命令不更新工具、不登记、不改关系。全员就绪后单独重算整库迁移计划。

## 先区分更新对象

- 更新程序：处理本机 skills 中的一份运行包。先取得用户提供或已核验的候选包，不从来源文档自行下载或执行不可信内容。
- 升级项目：使用当前包的 `upgrade_workflow.py` 检查用户选择的项目。程序更新不会自动扫描、迁移所有项目。
- 旧 `agent-workflow-frontier` 是试验别名；已有项目 `.frontier-node.json` 和关系库继续复用，不批量改名、复制或删除。切换后使用统一入口，旧别名不再写同一工作项。

## 更新技能程序

将候选包根目录记为 `PACKAGE`，用户安装根目录记为 `SKILLS_ROOT`。更新命令始终用候选包脚本的绝对路径，以便恢复旧包后仍能运行恢复命令；不依赖旧版已有更新器。

```bash
python3 -B "$PACKAGE/scripts/release_package.py" verify "$PACKAGE"
python3 -B "$PACKAGE/scripts/release_package.py" update-plan "$PACKAGE" --skills-root "$SKILLS_ROOT"
```

1. 检查计划中的包版本、目标、备份位置、冲突、`expected_current` 与 `expected_source`。旧安装没有 manifest 时只标记为未追踪旧安装，不猜测产品版本；更新前完整保留运行文件。
2. 确认旧写入已结束后，使用计划返回的原指纹执行更新。`--writers-stopped` 表示调用方已经确认，不是脚本能探测所有 Agent 会话。用户已有明确授权时继续执行；涉及工作区外写入仍遵守工具权限。
3. 计划之后安装或候选内容有变化，则重新检查和出计划，不能绕过指纹保护。不同内容的同版本、降级、损坏清单等冲突应按输出处理。

```bash
python3 -B "$PACKAGE/scripts/release_package.py" update "$PACKAGE" \
  --skills-root "$SKILLS_ROOT" --expected-current "$EXPECTED_CURRENT" \
  --expected-source "$EXPECTED_SOURCE" --writers-stopped
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/release_package.py" verify "$SKILLS_ROOT/agent-workflow"
```

更新后新会话使用 `$agent-workflow`。只更新技能程序，不重建项目、不回填历史、不自动建立多项目关系。程序回滚也不代表当前项目结构适合旧版写入；回滚后先做兼容检查，不把旧快照覆盖回项目。

## 恢复和回滚

更新中断时保留候选包，从该包执行恢复；报告异常状态时停止，不能手动删除备份或覆盖目标。

```bash
python3 -B "$PACKAGE/scripts/release_package.py" recover --skills-root "$SKILLS_ROOT" --writers-stopped
python3 -B "$PACKAGE/scripts/release_package.py" rollback-plan --skills-root "$SKILLS_ROOT" --transaction "$TRANSACTION_ID"
python3 -B "$PACKAGE/scripts/release_package.py" rollback --skills-root "$SKILLS_ROOT" \
  --transaction "$TRANSACTION_ID" --expected-current "$EXPECTED_CURRENT" --writers-stopped
```

事务与旧运行包位于 skills 根目录的 `.agent-workflow-updates/`，不保存或回滚项目业务数据。安装内容在更新后被改动时，回滚应拒绝覆盖并给出处理提示。初次安装仍使用 `install`，不能拿重复安装替代更新。

## 升级已有项目

### 统一升级入口

需要同时检查技能包和指定项目时，使用发行包中的 `unified_upgrade.py`：

```bash
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/unified_upgrade.py" plan \
  --package "$PACKAGE" --skills-root "$SKILLS_ROOT" --project "$PROJECT" --json
```

该入口只编排已有更新器和项目升级器，不自动下载、扫描或迁移其他项目。计划包含工具和项目的独立结果、写入范围、待处理事项和计划指纹。执行前如果内容发生变化，必须重新生成计划。

执行时必须显式指定 `--update-tool` 或 `--upgrade-project`。统一入口的结果状态为：`complete`（本次范围已完成或无需更新）、`pending`（存在文档审阅或其他待处理项）、`blocked`（预检冲突）、`failed`（执行失败或需要恢复）。旧的 `release_package.py` 和 `upgrade_workflow.py` 命令继续保留。

```bash
python3 -B "$SKILL_ROOT/scripts/upgrade_workflow.py" "$PROJECT" plan --json
python3 -B "$SKILL_ROOT/scripts/upgrade_workflow.py" "$PROJECT" apply-safe --json
python3 -B "$SKILL_ROOT/scripts/upgrade_workflow.py" "$PROJECT" status --json
python3 -B "$SKILL_ROOT/scripts/check_workflow.py" "$PROJECT" --require-work-items --json
```

1. 先运行只读 `plan`，说明版本路径、可安全执行项、旧状态迁移、冲突和文档建议。
2. 仅对已授权的计划执行 `apply-safe`。它补齐缺失结构和能力清单、迁移合法旧状态、生成建议；有冲突时按计划处理，不假报完成。
3. 已有 `AGENTS.md`、工作流入口与规则保留原文；建议经审阅后再合并。状态迁移只依据原始字段，历史日期未知仍保留未知。
4. 再运行 `status` 和结构检查，分别报告结构是否最新、状态是否可用和建议是否待审。有迁移或审阅待办时不能只根据版本数字宣布全部完成。

### 文档基线与项目事务

- 初始化即在 `.agent-workflow/.document-baseline.json` 保存工具写入的模板。完整入口沿用格式 1，部分入口用格式 2。预置 `AGENTS.md` 和已有建议文件继续保留，即使明确覆盖也只重建实际改写的入口基线。旧项目无基线且来源不明时保留原文。仅有自行计算的摘要无法证明模板来源。
- `unified_upgrade.py review-documents --project "$PROJECT"` 只读预览冲突正文。明确授权后，同一命令追加 `--apply-fingerprint "$FINGERPRINT"`，按已确认的事务写集独占导出相邻的 `.conflict.md` 文件。若任一目标已存在，仍可预览双方正文，`conflicts` 列出占用路径，整批导出停止。原文不变。解决冲突后重新预检。
- 需纳管自定义根入口中的升级段时，在上述预览命令追加 `--adopt workflow-upgrade`。对照模板中唯一成对的受管标记，按用户确认人工对齐段内正文，再重新预览并带同一选项和新指纹执行。此操作只记录已对齐的段，不替换入口。
- 有来源依据的入口按旧模板、当前项目和新模板三方合并。非重叠修改保留，重叠修改停止写入。围栏中的标记、重复、嵌套、缺失或废弃的边界均交由人工核对。只采纳单段时，新增的其他段不会随升级纳管。
- 审阅指纹同时绑定项目输入、入口模板和导出目标。任一变化后请重新预览。人工对齐后重新预检，若仅需推进基线，执行时不重写入口。没有待写文件时不新增项目事务。
- 项目升级的写入路径会先固定并记录在 `.agent-workflow/.upgrade-transactions/`，同一项目使用锁串行执行。执行中断或失败时，使用统一入口的 `recover-project --project` 恢复；恢复发现用户后续修改会拒绝覆盖。
- 项目事务只保护项目升级写集，不回滚业务代码、任务新增或其他未纳入计划的文件。恢复成功后必须重新生成计划。

支持已知历史结构 1 至 7。无版本标记但已有 `.agent-workflow/` 的项目从历史结构入口检查实际文件；非法或高于当前支持范围的版本明确拒绝。结构 3 引入工作项状态，4 引入交付结构，5 引入按需能力，6 引入连续升级与统一写入规则，7 引入工作项产物与用户授权证据规则。能力按既有事实保留，不自动启用关联、不迁移交付历史、不补造业务日期。

v6 → v7 对已有版本说明生成产物规则增量建议，旧正文和原始文件保持不变；计划返回 `artifact_issues`，有违规文件时 `runtime_ready=false`，不能仅凭结构数字宣布已完成。历史清理需单独给范围并获授权。重复升级不重复写建议或自动补造证据授权。正式发行和安装仍可处于 v6，源码候选升级不等于用户已更新实际运行包。

某些旧版已迁移任务在后续更新状态后，Markdown 仍留下旧状态，而 `.state.json` 已变化；旧版未保存迁移快照，无法自动证明正文是否后来修改。遇到这种冲突先展示两份字段，按 `.state.json` 为生命周期权威的规则审阅；确认正文只是历史残留时，将旧字段明确标为历史记录后重新计划，不为通过升级而覆盖当前状态或删除原历史。

## 安全边界

- 技能更新前结束旧写入；原安装版和试验别名不能与新版同时修改同一工作项。
- 结构版本、工作项迁移与文档审阅分开：即使目录已升级，仍可能存在待办。
- 禁止用 `scaffold_workflow.py --overwrite` 代替升级；它可能覆盖用户已有内容。
- 禁止自动拆分历史记录到工作项目录；归属不明确的历史保留在项目级。
- 每次修改模板的结构、入口路由或强制规则时，必须同时更新 `WORKFLOW_VERSION`、升级脚本、测试和本文件。
