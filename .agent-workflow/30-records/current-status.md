# 当前状态

## 项目状态（结构化）

```yaml
project_status: maintenance
current_phase: iteration_2_0_0_rc_revalidation_pending
primary_work_item: W-20261223-local-2-0-0-beta-1-trial
updated_at: 2027-01-01
```

## 当前结论

- 2027-01-01 [RC 验收体系复核](work-items/W-20270101-rc-validation-matrix/validation-log.md)完成。20 组拆为 67 项，435 个映射节点通过。51 项需同包实测，2 项留待试用。下一步冻结候选后重新准入。

- 2027-01-01 [#14 旧组合重试修复](work-items/W-20270101-fix-14-replay/validation-log.md)本地复验通过。原凭据重试计一条，身份不明先停止，独立复做可单列。下一步核对验收清单和证据，冻结候选后重新准入。

- 2027-01-01 [RC 准入联合验收](work-items/W-20270101-rc-admission/validation-log.md)完成。`7e8a888` 17 组通过、2 组部分通过、1 组未通过。#31、#32 和登记簿自动门槛通过。V07 旧组合遇无关 Git 变化仍会多计，重开 [#14](fix-backlog/BUG-14-closeout-activity-replay.md)，暂缓进入 RC。

- 2027-01-01 [beta.8 集中修复](work-items/W-20270101-beta8-fixes/validation-log.md)完成。#31、#32 已本地验证。两版 Python 各通过 941 项工作空间及交付测试。本地检查点已复核，下一步为新候选准入验收。

- 2027-01-01 [RC 前收敛评审](../../docs/plans/2.0.0-rc-convergence-review.md)完成。两个主反例在 beta.4 至 beta.7 均可复现。建议 beta.8 集中修复 #31 和 #32，复核重试与旧版兼容后再判断 RC 准入。未改变产品或发行规则。

- 2026-12-31 [第三轮 RC 前联合验收](work-items/W-20261231-rc-joint-round3/validation-log.md)完成。候选 `5c2de28` 有 12 组通过、4 组部分通过、4 组未通过。发现限期原件变动与发布必填字段缺失两项问题，建议暂缓 RC。

- 2026-12-31 [beta.7 集中修复](work-items/W-20261231-beta7-fixes/validation-log.md)完成。#29 限期副本和 #30 交付前序正文均已本地验证。常规与兼容 2,587 项、研究工具 75 项通过，38 项真实服务按开关跳过。RC 仍待新候选复验。

- 2026-12-31 [第二轮 RC 前联合验收](work-items/W-20261231-rc-joint-round2/validation-log.md)完成。候选 `bed020f` 的原七项反例通过，V01–V20 中 12 组通过、5 组部分通过、3 组未通过。发现限期正文副本和交付替代续办问题，建议暂缓 RC。

- 2026-12-31 [beta.6 验收分组与服务隔离](work-items/W-20261231-beta6-development/validation-log.md)完成。常规及兼容 2,564 项、研究工具 75 项通过。38 项真实服务测试默认跳过，逐项保留原因。原有节点与组合包内容均保留。RC 待重新验收。
- 2026-12-31 [beta.6 边界评审](../../docs/plans/2.0.0-beta.6-review.md)完成。基线 `6ce6c0a`。建议保留完整采集，分开展示常规、研究和服务专项。隔离裁剪会改变旧配置的离线退出，详见[验证](work-items/W-20261231-beta6-review/validation-log.md)。产品与门禁未调整。
- 2026-12-31 [beta.5 集中修复](work-items/W-20261231-beta5-fixes/validation-log.md)完成。#22 至 #28 已本地复验，新增 53 个用例，联合回归 2,661 项全部通过。两端撤权后均未读清单。登记簿写入开销增加。本轮保存本地检查点，RC 仍待重新验收。
- 2026-12-31 [RC 前联合验收](work-items/W-20261231-rc-joint/validation-log.md)未通过，候选 `755dcef` 暂缓进入 RC。PostgreSQL 和 Neo4j 补齐后联合回归 2,608 项全过。独立验证新增[七项问题](fix-backlog/README.md)，#22 至 #26 建议优先修复。
- 2026-12-31 [beta.4 五项开发](work-items/W-20261231-beta4-development/current-status.md)已完成。已选 Markdown 保留两次完整读取，未变化时只筛查一次。新增 `list --brief`、收尾核对和入口版本校验，精简接手导航。[本地验证](work-items/W-20261231-beta4-development/validation-log.md)中联合回归 2,570 项通过，38 项服务测试跳过。真实客户端效果待核对。
- 2026-12-31 [beta.4 轻量化与使用体验评审](../../docs/plans/2.0.0-beta.4-review.md)已完成。[隔离原型](work-items/W-20261231-beta4-review/progress/001-重复筛查成本与反例.md)在 31 MiB 合成文本中保留两次读取，减少一次筛查，无变化检查中位耗时从 19.96 秒降到 9.91 秒。原型未进入产品。
- 2026-12-31 [B3-02 目录批量选择](work-items/W-20261231-beta3-directory/current-status.md)和 [B3-03 本地隔离验收](work-items/W-20261231-beta3-validation/validation-log.md)已完成。只保护已确认的现有文件。联合回归 2,536 项通过，38 项服务测试跳过。两版表格可离线恢复并续作。31 MiB 文本无变化检查约 37 秒，详见[成本对照](work-items/W-20261231-beta3-validation/progress/002-备份成本.md)。
- 2026-12-31 [beta.3 第一批 B3-01](work-items/W-20261231-beta3-files/current-status.md)完成指定文件持续保护、部分撤权和按文件查历史。两版表格及同包笔记、报告均已在原目录离线后恢复。[隔离验证](work-items/W-20261231-beta3-files/validation-log.md)通过，38 项服务测试未运行。未切换日常安装。
- 2026-12-31 [beta.3 评审稿](../../docs/plans/2.0.0-beta.3-review.md)及[基线对照](work-items/W-20261231-beta3-review/progress/001-备份范围与旧端对照.md)记录了原有日常包的成果缺口、手动包分版本恢复和旧端配置风险。
- 2026-12-30 [beta.2 综合验收](work-items/W-20261230-beta2-readiness/validation-log.md)在本地隔离范围内通过，检查点 `890ecec`。2,461 项通过、38 项服务测试跳过，8 个场景及两组新旧会话对照通过。按[最新试用安排](decision-log.md#rc-trial-200)，beta.2 至 beta.4 作为内部里程碑，Codex 和 DSH 日常使用继续保留 beta.1。
- 2026-12-30 [beta.2 第三批](work-items/W-20261230-beta2-followup/validation-log.md)完成项目待办、历史查询与本地反馈跟进的专项验证。23 条缺陷中 13 条已发布，10 条已验证待发布。沿用 v7，日常安装仍为 beta.1。
- 2026-12-30 [beta.2 第二批](work-items/W-20261230-beta2-resume/validation-log.md)复现旧会话重复阶段与未保存跳步。修订接续指引后，DSH 与 Codex 的只读五阶段样本通过。日常安装仍为 beta.1。
- 2026-12-30 [beta.2 方案评审](../../docs/plans/2.0.0-beta.2-review.md)已形成分批建议。[个人试用反馈与复核](work-items/W-20261230-2-0-0-beta-2-review/progress/001-试用反馈与复核.md)区分了基础备份范围与压缩误判。beta.1 继续试用。[beta.2 第一批](work-items/W-20261230-beta2-backup/validation-log.md)已完成备份范围说明和普通 XLSX 误判修复的隔离验证，未发布或安装。
- 2026-12-23 [本机个人试用](work-items/W-20261223-local-2-0-0-beta-1-trial/current-status.md)已开始。`2.0.0-beta.1` 来自 `eca05e6`，安装及回滚预检通过。此前[预发前复审](work-items/W-20261223-2-0-0-readiness/validation-log.md)全量 2,426 项通过。正式版仍为 `1.4.0`。
- 2026-12-23 [阶段 5 联合验收](work-items/W-20261223-2-0-0-joint/current-status.md)完成本机隔离验证。[修复记录](work-items/W-20261223-2-0-0-joint/progress/001-联合验收与修复.md)和[验收结果](work-items/W-20261223-2-0-0-joint/validation-log.md)已保存。实验预览号 `2.0.0-beta.1`，v7，2,402 项通过，零跳过。旧版仍能直接写入，不能混写。日常安装、实体异机和长期使用另行验证。
- 2026-12-23 [阶段 4 试用 C](work-items/W-20261223-2-0-0-trial-c/current-status.md)完成[独立场景补验及修复](work-items/W-20261223-2-0-0-trial-c/progress/002-独立场景补验与修复.md)。[最终全量 2,341 项通过](work-items/W-20261223-2-0-0-trial-c/validation-log.md)，零跳过。自动备份默认关闭，该轮结束时真实异机、长期使用与联合验收尚未进行。
- 2026-12-22 [阶段 3 试用 B](work-items/W-20261222-2-0-0-trial-b/current-status.md)完成。`fd82bf9` 后完成[实际模型双向交接](work-items/W-20261222-2-0-0-trial-b/progress/003-实际模型双向交接.md)。Codex 和本次 DSH 配置达到手动接入 L2。[全量回归](work-items/W-20261222-2-0-0-trial-b/validation-log.md)通过 1,970 项，零跳过。下一阶段为工作空间备份与迁移恢复。
- 2026-12-22 [阶段 2 试用 A](work-items/W-20261222-2-0-0-trial-a/current-status.md)完成单端内部验证。[独立使用复验](work-items/W-20261222-2-0-0-trial-a/progress/003-独立实用验收与修复.md)全量测试 1,930 项通过，零跳过。检查点 `8e8314b` 后，Agent 已用隔离副本[复核换会话接手、中断恢复和程序更新回滚](work-items/W-20261222-2-0-0-trial-a/validation-log.md#检查点后隔离试用)。日常安装未切换。
- 2026-12-22 [阶段 1 专项审查和隔离验收](work-items/W-20261222-2-0-0-write-safety/progress/003-专项代码审查与验收.md)完成。[全量回归](work-items/W-20261222-2-0-0-write-safety/validation-log.md#专项审查复验-2026-12-22)通过 1,768 项、环境跳过 38 项。本地检查点 `b533e71`，阶段 1 开发工作项已结束。
- 2026-12-22 已保存 [2.0.0 迭代方案](../../docs/plans/2.0.0-iteration-plan.md)（[HTML 阅读版](../../docs/plans/2.0.0-iteration-plan.html)）。[阶段 0 评审](work-items/W-20261222-2-0-0-planning/current-status.md)已完成。`2.0.0` 为规划代号，[阶段 1](work-items/W-20261222-2-0-0-write-safety/current-status.md)已获准开发与隔离验证。各阶段共用 `feat-2-0-0-experiment`，见[实验开发与预发布策略](decision-log.md#2026-12-22---200-实验开发与预发布策略)。
- 2026-12-21 [1.4.0 正式版](work-items/W-20261221-release-1-4-0/current-status.md)已合入 `main` 并设为 GitHub Latest。标签固定于 `c53145f`，结构 v7。三轮 CI、公开资产核对、1.3.0 和 beta.5 隔离更新回滚均通过。运行逻辑与 beta.5 一致，[问题后移](work-items/W-20261221-release-1-4-0/pending-fixes.md)。

- `1.4.0-beta.5` 已于 2026-12-21 [预发布并通过公开下载核验](work-items/W-20261221-release-1-4-0-beta-5/progress/002-预发布与下载核验.md)。标签指向 `65556e4`，结构 v7。分支与标签三环境 CI、93 个清单文件校验和隔离升级回滚均通过。本机安装与备份已核验。
- `1.4.0-beta.4` 已于 2026-12-18 [预发布并通过公开下载核验](work-items/W-20261217-release-1-4-0-beta-4/progress/002-预发布与下载核验.md)。标签指向 `4ffeba7`，分支与标签三环境 CI 均通过。完整包 93 个清单文件，结构 v7，隔离更新与回滚通过。
- `1.4.0-beta.3` 已在 2026-12-16 [预发布并通过下载核验](work-items/W-20261215-global-registry-evolution/progress/005-beta3预发布与下载核验.md)。标签对应 `52f6e9a`，结构 v7，完整包 93 文件，分支及标签 CI 三环境通过。[本机安装与本项目同步](work-items/W-20261216-local-beta3-upgrade/README.md)已完成，保留 beta.2 备份。
- 原稳定版 `1.3.0/v6` 保留原标签。实验分支 `feat-global-registry-p1-20261209` 保留在 `652fe4b`。

## 本机接入历史快照

以下仅描述 2026-12-14 初始化当日的范围，不代表今天的登记数量、实际策略或关系。

- 本机共用登记簿已于 2026-12-14 初始化，仅当前 agent-workflow 项目显式启用并登记，中央查询与完整性检查通过；其他项目未接入、未建立关系。详见[登记簿接入工作项](work-items/W-20261214-local-registry-onboarding/README.md)。本次为本机配置，不改变 beta.2 封板。

## 下一步与授权边界

[beta.1 日常试用](work-items/W-20261223-local-2-0-0-beta-1-trial/current-status.md)仍独立进行。[上轮验收](work-items/W-20261231-rc-joint/current-status.md)的七项问题已由 [beta.5](work-items/W-20261231-beta5-fixes/current-status.md)修复。本地检查点 `6ce6c0a` 保留联合验收和修复两组记录。本地检查点包括 [beta.6 评审](work-items/W-20261231-beta6-review/current-status.md)和[开发验证](work-items/W-20261231-beta6-development/validation-log.md)。第二轮已按 `bed020f` 复验。新增两项已由 [beta.7](work-items/W-20261231-beta7-fixes/current-status.md) 修复。本地 Git 检查点包含第二轮验收和 beta.7 修复，排除独立试用记录。第三轮已按 `5c2de28` 验收。[收敛评审](work-items/W-20270101-rc-convergence-review/current-status.md)后，beta.8 已集中修复 [#31](fix-backlog/BUG-31-retention-copy-after-change.md) 与 [#32](fix-backlog/BUG-32-delivery-required-metadata.md)，本地检查点纳入第三轮验收、收敛评审和 beta.8，保留独立试用改动。新候选已复验。#14 已单独修复，V05、V15 在试用补验。beta.3 的本地检查点 `12e0191` 记录了固定清单功能和[隔离验收](work-items/W-20261231-beta3-validation/validation-log.md)。源码版本保留 `2.0.0-beta.2`。

beta.4 本地检查点 `755dcef` 涵盖[评审](work-items/W-20261231-beta4-review/current-status.md)、五项开发及[验证记录](work-items/W-20261231-beta4-development/validation-log.md)，保留 beta.1 的独立试用改动。按[分阶段安排](decision-log.md#rc-trial-200)，联合验收通过后再安排 RC 集中试用。目录未来新增文件自动选入、真实资料复制、推送、安装和发行分别核实授权。

## 本次版本的能力来源

以下按首次交付版本追溯。各开发阶段的“未发布”描述只代表当时事实。

[测试验证体系升级](work-items/W-20261218-validation-system-upgrade/current-status.md)与 [beta.4 试用问题修复](work-items/W-20261217-global-registry-hardening/current-status.md)已随 beta.5 预发布，见 [beta.5 预发布工作项](work-items/W-20261221-release-1-4-0-beta-5/current-status.md)。

| 工作项 | 纳入内容与证据 |
| --- | --- |
| [beta.5 试用修复与验证](work-items/W-20261221-release-1-4-0-beta-5/validation-log.md) | 历史归档、名称、检查范围、备份时效、分页、周报及用户视角回归 |
| [全局登记簿加固](work-items/W-20261217-global-registry-hardening/progress/008-最终技术验收.md) | beta.4 的六项修复与两项提示补修，含隔离业务对照 |
| [登记簿演进](work-items/W-20261215-global-registry-evolution/README.md) | beta.3 的概览、关系、默认自动登记、批量升级和旧 SQLite 库整库切换，含 #12、#16、#18、#19 |
| [升级安全](work-items/W-20261215-upgrade-safety/validation-log.md) | beta.3 的单项升级恢复、保护用户内容和临写复核，含 #5、#6、#7b |
| [全局工作流登记簿 P1](work-items/W-20261209-global-registry-p1/README.md) | 默认关闭的身份、扫描、登记、补账、迁址、关系、注销、备份恢复与导出；V01–V12 本地验收 |
| [PF-003 产物治理](work-items/W-20261210-progress-artifact-governance/README.md) | v7 规则、检查/收口/活动写入共用门禁、历史产物治理 |
| [日常任务协作](work-items/W-20261210-adaptive-collaboration/README.md) | 七类能力路由、限定前提下的收尾去重、独立审查与会话验收 |
| [交付治理修复](work-items/W-20261211-delivery-governance-bugs/README.md) | BUG-03/04/08：判定一致性、先批准后发布、项目根别名一致性 |
| [beta.2 发布](work-items/W-20261211-release-1-4-0-beta-2/README.md) | 完整文档封板、回归、组合包、标签、Release 与实际下载核验 |

## 使用与验证边界

- 自 beta.3 起，含 1.4.0 正式组合包，用户级自动登记默认开启，受本机策略与项目条件控制。只读操作不触发登记。中央管理身份、位置与显式关系，任务和活动保留在项目本地。登记不会自动创建上下级关系。
- 程序更新、项目结构升级、整库迁移分别判断。先核对[兼容说明](../../docs/compatibility.md)。独立旧网络不自动双写，停写后按授权范围迁移。
- 回滚只恢复运行包，不恢复项目结构或关系库；新 v7 项目和已升级项目需另行评估旧程序兼容性。
- 38 项服务环境、PostgreSQL 和 Neo4j 专用测试跳过；未覆盖全部外部项目、真实硬件断电、网络文件系统和生产环境，未采集行/分支覆盖率。
- 完整运行包必须组合 `agent-workflow/` 与 `experiments/frontier/`；只复制基础源码不能替代发行包。

## 发布治理与接手

- 新会话读取 `AGENTS.md` → 工作流 README → 本文件 → 目标工作项的 README / current-status / work-item。核对本地 Git 与工作项中的授权范围。
- 发布操作使用[本项目发布流程](../10-project/release-process.md)、[维护者指南](../../docs/releasing.md)和[发布经验索引](release-experience.md)。候选、已发布和已安装分别记录，历史证据不冒充当前结果。
- 安装目录仅用于运行。状态与活动使用当前已核验的安装包脚本，不能混用旧版写入器。只做本地记录且禁止访问真实登记簿时，对该次写入设置 `AGENT_WORKFLOW_AUTO_REGISTER=0`。

## 历史里程碑与候选方向

- `v1.4.0-beta.1` 保留追溯。`v1.4.0-beta.2` 固定于 `ea7622b`，v7、92 文件，2026-12-11 [发布](work-items/W-20261211-release-1-4-0-beta-2/README.md)，2026-12-14 [本机同步](work-items/W-20261214-local-beta2-upgrade/README.md)。
- [1.3.0 正式发布](work-items/W-20261203-release-1-3-0/README.md)：2026-12-03 正式下载核验并安装，87 文件、v6；标签 `v1.3.0` 固定于 `9b8f0cf`。
- [本机 1.2.0 更新与仓库升级](work-items/W-20261201-local-upgrade/README.md)、[1.2.0 发布](work-items/W-20261126-upgrade-experience/README.md)、[主线推广与 v5 备份](work-items/W-20261125-mainline-promotion/README.md)保留各自历史证据；v5 基线在 `v5-20261125`。
- 三阶段改进与 CI 可移植性修复已纳入稳定 1.3.0，详见[主线整合工作项](work-items/W-20261203-main-integration/README.md)。
- 全局登记路线选型见[最终方案](../../docs/research/2026-12-08-global-workflow-registry-route-selection.md)。[迭代规划与候选能力记录](capability-ideas.md)保留原始讨论，第二批为多工作空间管理和多会话协作，P3 高级扩展暂存。
