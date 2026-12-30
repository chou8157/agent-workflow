# 使用与升级

## 实验预览版

`2.0.0-beta.2` 供隔离验证，尚未发布。日常安装继续使用原版本。请在独立 HOME 和技能目录内运行以下安装、更新和回退命令，并将 `AGENT_WORKFLOW_REGISTRY_HOME` 指向专用临时目录。不要让两个版本同时写一份资料。

已加载本技能的会话切回后，可以直接说“继续下一阶段”。智能体应先核实当前阶段、已保存证据和最新授权，另查业务更正。若客户端未调用本技能，请显式指定。查询“还有哪些待办”或“之前的反馈处理了吗”可按[本地跟进说明](../agent-workflow/references/followup-mode.md)查看。只在用户明确要求时登记脱敏反馈。

1. 用完整包建一个无 Git 的测试项目，保存一次核对结果。新会话按[接手说明](../experiments/frontier/skill/references/handoff-mode.md)回读原文和待办。接手前结束原端写入，交出完整内容摘要，重试沿用原操作标识。
2. 用[工作空间命令](../agent-workflow/references/workspace-mode.md)预览归档，检查缺口并逐项核对带出权限。恢复至空闲路径，验证原依据、首次续写与汇总结果。工作空间自动备份默认关闭。登记簿自动备份默认开启，两者各自管理。
3. 试用结束先停止写入，保留新增内容，分别核对程序、项目和登记簿。需要切回旧版时使用配套的数据副本。旧客户端可能直接写入新状态并绕过保护。详见[兼容说明](compatibility.md)。

接手时可直接说明“请对照原始要求核实影响结论的口径。若上次的假设未获确认，保留原始记录，分别列出结果和待确认项。”例如编号 `005` 与 `5` 是否合并，须看原始规则，不能仅凭前一个会话写的验收项决定。

如果跨端保存后没收到回执，请先核对写入权限和原端停写事实，重新运行 `handoff` 并核对变化。首次保存成功会改变快照，直接重发旧命令可能被拒绝。确认只有本次预期变动后，用新快照、原操作编号及原输入重试。`recorded=false` 且返回原活动表示此前已保存。若有其他变化，先核对来源。原端程序的完整内容摘要需独立交接，归档文件的摘要仅用于核对该文件。

## 安装前准备

使用完整发行压缩包，解压后应包含 `SKILL.md`、`scripts/`、`assets/` 和 `release-manifest.json`。新版还包含 `VERSION`、`release-info.json` 与 `release-notes.md`。

选择正式版或明确需要试用的预览版。源码 main 是集成主线，不代表每个提交都已正式发布。当前更新工具接收本地已解压包，不自动查询、下载远端最新版。

以下命令中，`PACKAGE` 是解压后的 `agent-workflow` 目录，`SKILLS_ROOT` 是你的技能安装根目录，`PROJECT` 是需要检查的项目。使用真实绝对路径，并对路径加引号。

```bash
python3 -B "$PACKAGE/scripts/release_package.py" verify "$PACKAGE"
```

校验会检查清单和文件内容。新版还会检查包版本、发行信息和模板结构的一致性。哈希校验不能替代下载来源的确认。

## 首次安装

```bash
python3 -B "$PACKAGE/scripts/release_package.py" install "$PACKAGE" --skills-root "$SKILLS_ROOT"
```

安装后在新会话中使用 `$agent-workflow`。已有不同内容的同名安装应按下面的更新流程处理。

## 更新已安装的技能

先获取更新计划：

```bash
python3 -B "$PACKAGE/scripts/release_package.py" update-plan "$PACKAGE" --skills-root "$SKILLS_ROOT"
```

核对版本、目标目录和备份位置，将输出的 `expected_current` 与 `expected_source` 分别保存为下面的 `EXPECTED_CURRENT`、`EXPECTED_SOURCE`。确认使用旧技能写入项目的会话已经停止，再执行：

```bash
python3 -B "$PACKAGE/scripts/release_package.py" update "$PACKAGE" \
  --skills-root "$SKILLS_ROOT" --expected-current "$EXPECTED_CURRENT" \
  --expected-source "$EXPECTED_SOURCE" --writers-stopped
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/release_package.py" verify "$SKILLS_ROOT/agent-workflow"
```

计划生成后内容有变化，应重新生成计划。相同版本不同内容、损坏的包和普通更新中的降级会被拒绝。`--writers-stopped` 表示调用方已确认停止写入，不是程序自动检测全部会话。

更新只切换技能程序。已有项目、任务和关联关系保留，后续使用新会话加载更新后的技能。

## 检查或升级项目

### 从 1.3.0 或 1.4 预览版更新至 1.4.0

从 [Releases](https://github.com/chou8157/agent-workflow/releases) 选择正式发行的 `agent-workflow-1.4.0.tar.gz` 和同名 `.sha256` 文件。核对摘要并在隔离目录验证。停止旧写入器，保留完整安装备份，按上文更新程序。

已有 v6 项目请先在副本中运行 `unified_upgrade.py plan` 并核对 `artifact_issues`。程序更新后即使未迁移，旧工作项 `progress/` 内的日志或其他非 Markdown 原件也可能阻断收口和活动写入。保留现场并逐项确认处理方式。获准留存的原件按[记录规则](../agent-workflow/references/record-mode.md)放入同级 `evidence/`，核对授权、期限和摘要后再复检。不要通过删除旧资料或修改版本标记跳过检查。

本版沿用 v7，默认在符合条件的项目写入成功后尝试登记。需要关闭自动登记时，请在首次项目写入前执行以下命令。临时禁用单次自动登记也可设置 `AGENT_WORKFLOW_AUTO_REGISTER=0`。

```bash
REGISTRY="$SKILLS_ROOT/agent-workflow/scripts/frontier/global_registry_cli.py"
python3 -B "$REGISTRY" policy show
python3 -B "$REGISTRY" policy off
```

已使用 beta.3 至 beta.5 且已完成切换的项目，更新程序后无需重做整库迁移。若有未完成的迁移，先保持停写，按原事务核对状态。

只检查中央登记簿时运行 `python3 -B "$REGISTRY" doctor`。`stale_backup` 表示最新可用备份早于当前修订。需要查看关联范围且有拒读节点时，用 `query subtree 节点编号 --registry-only` 预查，每页原样传入续页标识并保留该选项。普通查询会检查项目身份。

周报中的 `--deny` 只对本次报告生效。退出码 2 时先核对输出，报告可能已生成并列出未覆盖节点。已登记工作集可在获准读取的根目录 `.agent-workflow/frontier/nodes.md` 维护“节点 ID、中文名称、别名”表，汇总会优先采用中央自定义名称，保留稳定编号，且不会改写中央清单。

要恢复自动登记可执行 `policy on`。项目 ID 随项目保留，中央路径和排除策略由本机管理。旧项目仍可单独预检，结构升级不会自动切换独立关系库。按[批量升级说明](../agent-workflow/references/upgrade-mode.md)确认写入范围，失败后重新预检。文档待审阅和结构是否就绪分别判断。

迁移独立 SQLite 关系库前先停止旧写入器，核对全库范围、项目就绪状态和备份。按[登记簿说明](../experiments/frontier/skill/references/registry-mode.md)重新生成并确认切换计划。维护期可续办或在校验通过后回退。开放后无法自动回退，回滚程序不会撤销数据迁移，旧程序无法接管新身份文件。

### 从 1.2.0 更新到 1.3.0

先按上文更新完整运行包，再对指定项目执行只读检查和升级计划。工作流结构仍为 v6；健康 v6 项目不需要重新初始化，也不因产品版本变化自动迁移历史。

- 默认检查现在诊断已启用 work-items 中缺 `.state.json` 的旧任务：旧记录可读，检查退出码为 1。先运行 `task_context.py PROJECT migration-check`，核对可迁移字段和未知日期，再按计划处理。
- `--fix-low-risk` 只为同版本、有效清单补已启用能力的缺失结构。缺版本、旧版本或无清单时使用升级计划；不要手工补版本号绕过检查。
- 危险交付名称、链接、文件身份冲突及报告覆盖来源/关系资料会被拒绝。选择合法、独立的输出路径，不靠改名掩盖身份冲突。
- 自动化应读取退出码及 JSON 的 issues/status。报告返回 2 可能是带缺口的 partial 报告，不能据此认定没有生成文件；具体边界见 [兼容说明](compatibility.md)。
- 保留安装更新事务和旧包；需要回滚时按下文恢复运行包，项目任务、活动和关系资料不会一起回退。

### 按项目生成计划

需要同时检查技能包和指定项目时，可以使用统一入口。它只处理明确传入的范围：

```bash
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/unified_upgrade.py" plan \
  --package "$PACKAGE" --skills-root "$SKILLS_ROOT" --project "$PROJECT" --json
```

计划会返回工具和项目的独立结果、计划指纹以及待处理事项。计划生成后如果候选包、安装内容或项目内容发生变化，旧计划指纹会失效。

执行时必须明确选择范围。下面的示例只升级项目，不更新本机技能：

```bash
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/unified_upgrade.py" apply \
  --project "$PROJECT" --upgrade-project --plan-fingerprint "$PLAN_FINGERPRINT" --json
```

工具更新仍要求先停止旧/新技能写入项目的 Agent，并显式传入 `--writers-stopped`。同时指定 `--update-tool` 和 `--upgrade-project` 时，结果仍按工具和项目分别报告；工具更新成功不代表项目升级也已完成。

```bash
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/upgrade_workflow.py" "$PROJECT" plan --json
```

检查计划中的补缺、状态迁移、文档建议和冲突。确定执行范围后：

```bash
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/upgrade_workflow.py" "$PROJECT" apply-safe --json
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/upgrade_workflow.py" "$PROJECT" status --json
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/check_workflow.py" "$PROJECT" --require-work-items --json
```

`apply-safe` 保留已有文档，并生成需要审阅的建议；它不会自动合并建议。处理后再次检查，只有 `up_to_date` 为真且相关检查通过，才能报告整个项目升级完成。结构版本变化或命令成功退出不代表文档已经处理完毕。

统一入口会在首次确认模板来源后保存文档基线。后续入口文档按三方内容判断，用户修改与新模板没有重叠时自动合并；存在重叠时保留冲突标记并等待审阅。没有可确认基线的旧文档不会被自动覆盖。

项目升级的写入范围会先记录为事务。若执行中断，可在确认没有其他写入者后运行：

```bash
python3 -B "$SKILLS_ROOT/agent-workflow/scripts/unified_upgrade.py" recover-project \
  --project "$PROJECT" --json
```

恢复完成后重新生成计划；如果项目在中断后被人工修改，恢复会停止并保留现场。

预览版转为同一目标的正式版，如果结构与规则不变，已有项目无需跟着改版本文字或重新初始化。需要迁移时按项目分别处理。

## 更新中断与回滚

试用 `2.0.0-beta.2` 时，始终用本轮已核验的完整候选包运行更新、恢复和回滚命令。请保留该解压目录和本轮事务编号。重新安装相同版本后，用新事务编号重新预检。不同解压权限也可能改变安装指纹。

若安装清单缺失，请停止切换。旧 beta.5 更新器可能把损坏的安装当作未追踪目录，导致个人文件仅留在事务备份里。先保留安装目录和事务备份，在副本中对照可信的原始包核对并单独保全个人文件。不要让旧更新器强行降级，也不要直接改动原始备份。

保留候选包，使用其脚本恢复未完成的安装事务：

```bash
python3 -B "$PACKAGE/scripts/release_package.py" recover --skills-root "$SKILLS_ROOT" --writers-stopped
```

如需退回某次安装更新前的运行包，使用更新结果中的事务编号：

```bash
python3 -B "$PACKAGE/scripts/release_package.py" rollback-plan \
  --skills-root "$SKILLS_ROOT" --transaction "$TRANSACTION_ID"
python3 -B "$PACKAGE/scripts/release_package.py" rollback \
  --skills-root "$SKILLS_ROOT" --transaction "$TRANSACTION_ID" \
  --expected-current "$EXPECTED_CURRENT" --writers-stopped
```

回滚的 `EXPECTED_CURRENT` 必须来自本次 `rollback-plan`。事务与旧包保存在技能根目录的 `.agent-workflow-updates/`；后续人工修改会阻止自动覆盖。

运行包回滚不会回滚项目任务或关系库。恢复旧运行包后，需先确认它仍支持项目当前结构。项目文件的恢复另行处理，不能用旧运行包备份覆盖项目数据。

## 全局登记簿（1.4.0）

自动登记策略默认开启。详细命令与恢复限制见包内 `references/registry-mode.md`。中央位置默认为 `~/.agent-workflow/global-registry/`，`--registry-home` 优先于环境变量 `AGENT_WORKFLOW_REGISTRY_HOME`。测试同时隔离 HOME。

```bash
python3 -B "$PACKAGE/scripts/frontier/global_registry_cli.py" --json init
python3 -B "$PACKAGE/scripts/scaffold_workflow.py" "$NEW_PROJECT" --capability global-registry
python3 -B "$PACKAGE/scripts/capability_context.py" "$PROJECT" enable global-registry
python3 -B "$PACKAGE/scripts/frontier/global_registry_cli.py" --json scan "$ROOT" --max-depth 5 --max-nodes 1000
python3 -B "$PACKAGE/scripts/frontier/global_registry_cli.py" --json reconcile "$PROJECT"
python3 -B "$PACKAGE/scripts/frontier/global_registry_cli.py" --json query list
```

符合条件的本地写入会尝试登记当前项目。中央故障时保留本地成果并提示待补。查询和扫描不会自动采纳项目。直接 `apply-safe` 后可显式执行 `reconcile`。已有独立网络不自动迁移或双写。

移动后使用 repair；副本冲突不会自动合并。注销使用 unregister，保留墓碑与关系历史；reconcile 不复活墓碑。备份/导出/恢复使用独立全局 CLI，恢复前停止写入。真实安装同步、版本发布和项目原件迁移仍按各自流程确认。

## 结构 v7 与日常任务协作

结构 v7 将工作项产物规则集中到检查、收口和活动写入：`progress/` 只保存可读 Markdown，用户明确要求保留的原始文件放入带逐文件授权清单的 `evidence/`。发现未授权、越界、过期或哈希变化时，工具报告错误并保留现场，不自动清理历史。

日常任务协作使用 `references/collaboration-mode.md` 的统一路由。它按本次目标和已有授权选择需求对齐、开发准备、实现、验证、验收、Git checkpoint 或收尾；这些是可组合能力，不会新增固定项目阶段。`finalize` 的新记录使用写后工作区快照识别重放，同一工作区的新内容会生成新记录，不覆盖旧事实。
