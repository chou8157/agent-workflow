# 遗留问题公共看板

2027-01-01 [#14 重新验证](../work-items/W-20270101-fix-14-replay/validation-log.md)通过。共 34 条，13 条已随版本发布，21 条已验证待发布。

2027-01-01 [RC 准入复验](../work-items/W-20270101-rc-admission/progress/002-旧组合重试与回退.md)重开 #14 的旧组合重试场景。共 34 条，13 条已随版本发布，20 条已验证待发布，1 条待认领。固定标识的组合收口复验通过。

2027-01-01 [beta.8 集中修复](../work-items/W-20270101-beta8-fixes/validation-log.md)完成 #31 和 #32 本地复验。共 34 条，13 条已随版本发布，21 条已验证待发布。

2026-12-31 [第三轮联合验收](../work-items/W-20261231-rc-joint-round3/validation-log.md)新增 #31、#32。共 34 条，13 条已随版本发布，19 条已验证待发布，2 条待认领。定级为验收建议。

2026-12-31 [beta.7 集中修复](../work-items/W-20261231-beta7-fixes/validation-log.md)完成 #29 和 #30 的本地复验。共 32 条，13 条已随版本发布，19 条已验证待发布。

2026-12-31 [第二轮联合验收](../work-items/W-20261231-rc-joint-round2/validation-log.md)新增 #29、#30。发现时共有 32 条，13 条已随版本发布，17 条已验证待发布，2 条待认领。定级为验收建议。

2026-12-31 [beta.5 集中修复](../work-items/W-20261231-beta5-fixes/work-item.md)完成 #22 至 #28 的专项复验。共 30 条，13 条已随版本发布，17 条已验证待发布。下方保留原始快照。

2026-12-31 [RC 前联合验收](../work-items/W-20261231-rc-joint/validation-log.md)新增 #22 至 #28。当前共 **30 条**，13 条已随版本发布，10 条已验证待发布，7 条待认领。定级为验收建议，未排期。

2026-12-30 对账后共 **23 条**。13 条已随版本发布，10 条在 2.0.0 实验分支已验证、待发布。 [#21](BUG-21-compressed-path-false-positive.md) 影响已选入的压缩文件。未授权选入的工作流外成果另见[备份范围评审](../../../docs/plans/2.0.0-beta.2-review.md)。下方保留各轮原始快照。

2026-12-22 [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md)已覆盖 #15、#11、#13、#17、#9、#10b、#10a 和 #7a，均在实验分支验证，尚未发布。#14 已通过[阶段 2 单端隔离验证](../work-items/W-20261222-2-0-0-trial-a/validation-log.md#v07-收口与活动重试)，尚未发布。#20 沿用原记录，发行状态另行对账。

历史快照截至 2026-12-17 共 **22 条**，其中 **9 条待认领**（必须修 2、值得修 4、顺手修 3），另有 1 条已验证待发布。已有 5 条随 `1.4.0-beta.2`、7 条随 `1.4.0-beta.3` 预发布。稳定版仍为 `1.3.0`。

[双版本复核记录](../validation-log.md#review-beta2-20261214) · [预发布核验](../work-items/W-20261211-release-1-4-0-beta-2/validation-log.md) · [本机安装核验](../work-items/W-20261214-local-beta2-upgrade/validation-log.md)

> 首批条目来源：外部分析文档《07-1.3.0-真实遗留问题与修复定级》（`/Users/yizhoucp/Documents/chixinyuchun/deepseek-harness/agent-workflow-analysis/07-1.3.0-真实遗留问题与修复定级.md`，外部只读参考）+ 本项目 2026-12-08 逐条审查核实。
>
> 性质：**待修复问题的公共看板，不是实施授权。** 不做一次性"全量修复"需求，也不预先绑定具体能力方向（各能力方向仍在想法/讨论阶段）；后续无论何时立项、立什么项，都可从本看板**申领**条目，修复验证通过后回写状态与证据。
>
> 每个条目关联一份**详细 bug 描述**（`BUG-*.md`），含问题描述、复现步骤、期望/实际行为、根因与证据、修复方向、约束风险与验收标准——申领时以详情文件作为修复方案的输入。
>
> 2026-12-08 首次核实方法与限度：#1~#5 为行为复现（临时目录探针，未改动产品文件）；#6~#10 为源码静态核实并对比 v1.2.0；`tests/` 基线 609 passed（当时使用的解释器）。未逐条复核"明确不修"清单的事实断言，仅转录为硬边界。证据细节见各 BUG 详情文件及[进展日志](../progress-log.md)、[验证日志](../validation-log.md)同日条目。

2026-12-14 依据 1.3.0 和 1.4.0-beta.2 组合包实测补充 #1–#10b，新增 #11–#17。发现版本按首次登记时的审查版本记录，不推定最早引入版本。待认领条目的证据说明当前行为，修复验收留待后续工作项。已随版本发布的条目以“修复版本”列标明渠道，稳定版仍为 1.3.0。

2026-12-15 在[旧关系迁移准备](../work-items/W-20261215-global-registry-evolution/validation-log.md)中用源码和 beta.2 安装包复现 #18、#19。用户随后确认本工作项认领 #12、#16、#18、#19，当时均待实施。

2026-12-16 上述四项与[升级安全修复](../work-items/W-20261215-upgrade-safety/validation-log.md) #5、#6、#7b 一并随 [beta.3 预发布](../work-items/W-20261215-global-registry-evolution/progress/005-beta3预发布与下载核验.md)。2026-12-17 根据[使用评估](../work-items/W-20261217-global-registry-hardening/validation-log.md)登记 #20。其余就绪与授权策略等候方案评审，未认领。

## 看板总表

| 编号 | 问题（简述） | 定级 | 状态 | 发现版本 | 修复版本 | 详情 | 认领工作项 | 验证证据 | 申领条件/备注 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| #1 | git 仓库中 finalize 幂等失效 | 必须修 | 已随版本发布 | 1.3.0 | 1.4.0-beta.2（预发布） | [BUG-01](BUG-01-finalize-idempotent.md) | W-20261210-adaptive-collaboration | [正式验收](../work-items/W-20261210-adaptive-collaboration/progress/004-正式验收.md)、[复核](BUG-01-finalize-idempotent.md#验证记录) | 保留 O23 旧指纹兼容，跨版本重放见详情。 |
| #2 | "本轮变更"记入无关脏文件 | 必须修 | 已随版本发布 | 1.3.0 | 1.4.0-beta.2（预发布） | [BUG-02](BUG-02-changed-files-scope.md) | W-20261210-adaptive-collaboration | [正式验收](../work-items/W-20261210-adaptive-collaboration/progress/004-正式验收.md)、[复核](BUG-02-changed-files-scope.md#验证记录) | 快照明确非本轮归属，未引入自动归属推断。 |
| #3 | 禁词表误杀 + 多处判定相反 | 必须修 | 已随版本发布 | 1.3.0 | 1.4.0-beta.2（预发布） | [BUG-03](BUG-03-forbidden-words-mismatch.md) | W-20261211-delivery-governance-bugs | [独立验收](../work-items/W-20261211-delivery-governance-bugs/progress/003-独立场景验收.md)、[复核](BUG-03-forbidden-words-mismatch.md#验证记录) | 统一普通规则，存量检查不新增敏感词规则。 |
| #4 | 审批门缺失 + 假 `approved_at` | 必须修 | 已随版本发布 | 1.3.0 | 1.4.0-beta.2（预发布） | [BUG-04](BUG-04-publish-gate-missing.md) | W-20261211-delivery-governance-bugs | [独立验收](../work-items/W-20261211-delivery-governance-bugs/progress/003-独立场景验收.md)、[复核](BUG-04-publish-gate-missing.md#验证记录) | 仅审批门和时间，正文绑定见 #13。 |
| #5 | `recover-project` 恢复入口必崩 | 必须修 | 已随版本发布 | 1.3.0 | 1.4.0-beta.3（预发布） | [BUG-05](BUG-05-recover-entry-crash.md) | `W-20261215-upgrade-safety` | [修复验证](BUG-05-recover-entry-crash.md#验证记录) | **必须与 #6 同批申领、联合交付**，覆盖未完成事务下的写入入口。 |
| #6 | 硬崩溃恢复覆盖用户修改 | 必须修 | 已随版本发布 | 1.3.0 | 1.4.0-beta.3（预发布） | [BUG-06](BUG-06-crash-recovery-clobber.md) | `W-20261215-upgrade-safety` | [修复验证](BUG-06-crash-recovery-clobber.md#验证记录) | **必须与 #5 同批**，先保护用户修改，再放通恢复入口。 |
| #7a | 升级冲突标记正文被丢弃 | 值得修 | 已验证 | 1.3.0 | — | [BUG-07a](BUG-07a-conflict-content-dropped.md) | `W-20261222-2-0-0-write-safety` | [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md#v09-入口与升级)、[实测](BUG-07a-conflict-content-dropped.md#验证记录) | 不得在 plan 阶段写盘（只读被测试钉死）；冲突文件须进事务写集 |
| #7b | 陈旧计划覆盖用户较新修改 | 必须修 | 已随版本发布 | 1.3.0 | 1.4.0-beta.3（预发布） | [BUG-07b](BUG-07b-stale-plan-overwrite.md) | `W-20261215-upgrade-safety` | [修复验证](BUG-07b-stale-plan-overwrite.md#验证记录) | 覆盖事务开始后到实际写入前的变更窗口。 |
| #8 | 符号链接项目根判定不一致 | 顺手修 | 已随版本发布 | 1.3.0 | 1.4.0-beta.2（预发布） | [BUG-08](BUG-08-symlink-root-inconsistency.md) | W-20261211-delivery-governance-bugs | [独立验收](../work-items/W-20261211-delivery-governance-bugs/progress/003-独立场景验收.md)、[复核](BUG-08-symlink-root-inconsistency.md#验证记录) | 仅修复根别名误报，内部不安全链接仍阻断。 |
| #9 | supersede 非原子留单向引用 | 值得修 | 已验证 | 1.3.0 | — | [BUG-09](BUG-09-supersede-non-atomic.md) | `W-20261222-2-0-0-write-safety` | [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md#v08-交付)、[实测](BUG-09-supersede-non-atomic.md#验证记录) | 核对双向引用和失败重试，通用写入协议另行评估。 |
| #10a | 基线惰性建立（scaffold 落基线） | 顺手修 | 已验证 | 1.3.0 | — | [BUG-10a](BUG-10a-baseline-lazy-init.md) | `W-20261222-2-0-0-write-safety` | [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md#v09-入口与升级)、[实测](BUG-10a-baseline-lazy-init.md#验证记录) | 注意 `--overwrite` 模式基线同步重建语义 |
| #10b | 基线信任模型（接受非模板来源） | 顺手修 | 已验证 | 1.3.0 | — | [BUG-10b](BUG-10b-baseline-trust-model.md) | `W-20261222-2-0-0-write-safety` | [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md#v09-入口与升级)、[实测](BUG-10b-baseline-trust-model.md#验证记录) | 已记录 [ADR 0037](../../../docs/adr/0037-document-baseline-ownership.md)，仅信任可核对来源的范围。 |
| #11 | 收口遇到可预期的输入错误时输出 Python 调用栈 | 顺手修 | 已验证 | 1.4.0-beta.2 | — | [BUG-11](BUG-11-finalize-entry-traceback.md) | `W-20261222-2-0-0-write-safety` | [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md#v07-收口)、[实测](BUG-11-finalize-entry-traceback.md#验证记录) | 保持退出码 1 和成功输出格式。 |
| #12 | 登记簿 CLI 参数帮助不足，人读输出难以区分登记结果 | 顺手修 | 已随版本发布 | 1.4.0-beta.2 | 1.4.0-beta.3（预发布） | [BUG-12](BUG-12-cli-output-conformance.md) | `W-20261215-global-registry-evolution` | [修复验证](BUG-12-cli-output-conformance.md#验证记录) | 限登记簿，保留 JSON 协议与前置参数用法。 |
| #13 | 审批后手改正文仍可沿用原审批发布 | 必须修 | 已验证 | 1.4.0-beta.2 | — | [BUG-13](BUG-13-approval-content-binding.md) | `W-20261222-2-0-0-write-safety` | [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md#v08-交付)、[实测](BUG-13-approval-content-binding.md#验证记录) | 与 #4 分开，明确历史审批缺少正文摘要时的处理。 |
| #14 | 收口和记活动整组重试会重复计入汇总 | 值得修 | 已验证 | 1.4.0-beta.2 | — | [BUG-14](BUG-14-closeout-activity-replay.md) | `W-20270101-fix-14-replay` | [修复复验](../work-items/W-20270101-fix-14-replay/validation-log.md) | [原准入反例](../work-items/W-20270101-rc-admission/progress/002-旧组合重试与回退.md)已复验，待发布。 |
| #15 | 收口覆盖 Markdown 围栏中的用户示例 | 必须修 | 已验证 | 1.4.0-beta.2 | — | [BUG-15](BUG-15-finalize-overwrites-example.md) | `W-20261222-2-0-0-write-safety` | [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md#v07-收口)、[实测](BUG-15-finalize-overwrites-example.md#验证记录) | 只更新明确受管的摘要位置。 |
| #16 | 登记簿迁回曾用路径时 last_seen 未更新 | 值得修 | 已随版本发布 | 1.4.0-beta.2 | 1.4.0-beta.3（预发布） | [BUG-16](BUG-16-path-history-last-seen.md) | `W-20261215-global-registry-evolution` | [修复验证](BUG-16-path-history-last-seen.md#验证记录) | 核对历史时间，保持身份和当前路径正确。 |
| #17 | 批准或发布写入中断后交付元数据损坏，原 ID 无法直接重试 | 值得修 | 已验证 | 1.4.0-beta.2 | — | [BUG-17](BUG-17-delivery-partial-write.md) | `W-20261222-2-0-0-write-safety` | [阶段 1 隔离验证](../work-items/W-20261222-2-0-0-write-safety/validation-log.md#v08-交付)、[实测](BUG-17-delivery-partial-write.md#验证记录) | 与 #9 分开，写入协议变更须单独评估。 |
| #18 | 全局库经兼容接入命令可给子项目增加第二个父级 | 必须修 | 已随版本发布 | 1.4.0-beta.2 | 1.4.0-beta.3（预发布） | [BUG-18](BUG-18-registry-parent-bypass.md) | `W-20261215-global-registry-evolution` | [修复验证](BUG-18-registry-parent-bypass.md#验证记录) | 保留独立旧库的既有语义，存量多父只诊断。 |
| #19 | 身份冲突拒绝登记后仍改写既有锚点 | 必须修 | 已随版本发布 | 1.4.0-beta.2 | 1.4.0-beta.3（预发布） | [BUG-19](BUG-19-registry-conflict-anchor.md) | `W-20261215-global-registry-evolution` | [修复验证](BUG-19-registry-conflict-anchor.md#验证记录) | 区分确定冲突与中央暂不可用时的待补处理。 |
| #20 | 整库迁移中断后无关历史证据过期同时阻断续办与回退 | 必须修 | 已随版本发布 | 1.4.0-beta.3 | 1.4.0-beta.4（预发布），1.4.0（正式） | [BUG-20](BUG-20-migration-recovery-expiry.md) | W-20261217-global-registry-hardening | [隔离验证与发行对账](BUG-20-migration-recovery-expiry.md#验证记录) | 原件到期保留警告，新迁移仍严格预检。 |
| #21 | Excel 压缩字节被误判含未授权的绝对路径 | 必须修 | 已验证 | 2.0.0-beta.1 | — | [BUG-21](BUG-21-compressed-path-false-positive.md) | `W-20261230-beta2-backup` | [第一批隔离验证](../work-items/W-20261230-beta2-backup/validation-log.md) | 普通 XLSX 配对、拒绝及离线恢复通过，真实原件未核实。 |
| #22 | 轮换让无法恢复的快照占用保留名额 | 必须修 | 已验证 | 2.0.0-beta.2（`755dcef`） | — | [BUG-22](BUG-22-registry-backup-retention.md) | `W-20261231-beta5-fixes` | [beta.5 复验](../work-items/W-20261231-beta5-fixes/validation-log.md) | 轮换核对库内代次与修订，删除前复查保留点。错位样本保住十份有效副本，跨年保留 50 份。读取不确定时停止清理。 |
| #23 | 旧会话把最新权限与受限正文合并读取 | 必须修 | 已验证 | 2.0.0-beta.2（`755dcef`） | — | [BUG-23](BUG-23-permission-before-read.md) | `W-20261231-beta5-fixes` | [beta.5 复验](../work-items/W-20261231-beta5-fixes/validation-log.md) | 单独核权后再读业务资料。两端各四轮，撤权后均未读取清单，恢复后读到新内容。指引依赖客户端遵守。 |
| #24 | 重复状态键让受阻工作项恢复写入 | 必须修 | 已验证 | 2.0.0-beta.2（`755dcef`） | — | [BUG-24](BUG-24-duplicate-work-item-status.md) | `W-20261231-beta5-fixes` | [beta.5 复验](../work-items/W-20261231-beta5-fixes/validation-log.md) | 统一拒绝重复键。正逆序均拒绝交接与收口，状态原件和活动数不变。 |
| #25 | 交付替代链相邻关系冲突时仍报告成功 | 必须修 | 已验证 | 2.0.0-beta.2（`755dcef`） | — | [BUG-25](BUG-25-replacement-neighbor-consistency.md) | `W-20261231-beta5-fixes` | [beta.5 复验](../work-items/W-20261231-beta5-fixes/validation-log.md) | 首次替代与中断续办均核实双向关系和反向占用。两组历史冲突均拒绝，保留人工改动及既有回执。 |
| #26 | 收口待恢复时关联反馈可以回访结案 | 必须修 | 已验证 | 2.0.0-beta.2（`755dcef`） | — | [BUG-26](BUG-26-followup-pending-closeout.md) | `W-20261231-beta5-fixes` | [beta.5 复验](../work-items/W-20261231-beta5-fixes/validation-log.md) | 关联工作项收口未完成时回访被拒绝，保持待核实。恢复后待回访，活动未重复。 |
| #27 | 合并反馈后按原月查询遗漏当前去向 | 值得修 | 已验证 | 2.0.0-beta.2（`755dcef`） | — | [BUG-27](BUG-27-followup-merge-month.md) | `W-20261231-beta5-fixes` | [beta.5 复验](../work-items/W-20261231-beta5-fixes/validation-log.md) | 按原始事件月追踪最终关联。旧反馈有无原去向均返回当前 PF-002，旧号仍可查。 |
| #28 | 无版本块的重制包可带错版入口通过验包 | 值得修 | 已验证 | 2.0.0-beta.2（`755dcef`） | — | [BUG-28](BUG-28-legacy-package-version-check.md) | `W-20261231-beta5-fixes` | [beta.5 复验](../work-items/W-20261231-beta5-fixes/validation-log.md) | 同版历史入口按已知摘要识别。错版重制包拒绝，六份历史包均通过隔离验包和更新回退。 |
| #29 | 缺少原件清单授权时限期正文副本仍可入包 | 必须修 | 已验证 | 2.0.0-beta.2（`bed020f`） | — | [BUG-29](BUG-29-retention-copy-without-manifest.md) | `W-20261231-beta7-fixes` | [beta.7 复验](../work-items/W-20261231-beta7-fixes/validation-log.md) | 期限无法核实时暂停复制，保留只读预览与已保存活动。 |
| #30 | 替代续办未核对前序已发布正文摘要 | 必须修 | 已验证 | 2.0.0-beta.2（`bed020f`） | — | [BUG-30](BUG-30-delivery-predecessor-digest.md) | `W-20261231-beta7-fixes` | [beta.7 复验](../work-items/W-20261231-beta7-fixes/validation-log.md) | 写入和清除回执前核对整条链，异常时保留待办与人工原文。 |
| #31 | 限期原件变化后仍会复制旧正文 | 必须修 | 已验证 | 2.0.0-beta.2（`5c2de28`） | — | [BUG-31](BUG-31-retention-copy-after-change.md) | [W-20270101-beta8-fixes](../work-items/W-20270101-beta8-fixes/work-item.md) | [beta.8 验证](../work-items/W-20270101-beta8-fixes/validation-log.md) | 覆盖跨项自动备份、直接备份、两类导出和导入保护点。 |
| #32 | 发布物缺少必填字段仍能完成替代 | 必须修 | 已验证 | 2.0.0-beta.2（`5c2de28`） | — | [BUG-32](BUG-32-delivery-required-metadata.md) | [W-20270101-beta8-fixes](../work-items/W-20270101-beta8-fixes/work-item.md) | [beta.8 验证](../work-items/W-20270101-beta8-fixes/validation-log.md) | 首次写入与中断续办均须复核同链及两端。 |

## 看板使用规则

1. **状态流转**：`待认领 → 已认领 → 修复完成待验证 → 已验证 → 已随版本发布/关闭`；无法推进可用 `搁置` 并写明原因。申领时在总表"认领工作项"列填工作项 ID、改状态，并在详情文件"认领记录"补一行；**修复验证通过后必须回写总表"验证证据"列和详情文件的验证记录**，才算流转到"已验证"。
2. **申领约束**：申领条目必须写入对应工作项的**范围与验收**（门禁禁止夹带修复）；带"申领条件"的条目按条件执行——尤其 **#5+#6 联合交付**、**#1+#2 同批 + O23 门槛**，不得拆开发半成品。
3. **详情文件用法**：申领后以该文件作为修复方案输入——复现步骤用于固化失败回归，验收标准用于定义"修好了"；修复方案、决策取舍、验证证据追加记录在详情文件内，不改写既有事实段落。
4. **通用修复约束**（沿用三阶段纪律）：先把缺陷固化为失败回归再修；不改函数签名/返回形状/退出码；Python 3.8 兼容、零新依赖、原子写协议不变；修完 #4/#5/#6 等语义变化项后更新对应工作项"已知限制"。
5. **优先级提示（非排期）**：#5、#6、#7b、#13、#15 涉及恢复安全、用户内容或审批一致性。#18、#19 涉及全局关系和本地身份写入。#10b 的实验决策见 [ADR 0037](../../../docs/adr/0037-document-baseline-ownership.md)。
6. 本看板只记事实与状态；修复行为本身仍需正常工作项授权，看板不替代立项。

## 对原分析文档的修正清单（供回改）

1. #3 "2030 年失效"不成立；真实边界是 W-21xx 及不含 "W-20" 子串的 ID。
2. #3 验收样例应改用 W-alpha 类与误伤串（`W-20261201-x` 现状两边已一致）。
3. #3 "单点化"须覆盖三处词表（含 check 内联词表）；SENSITIVE 反向不一致需先决策再收紧。
4. #7a 丢弃点是 `document_baseline.build_plan`，非 upgrade_workflow。
5. #7b "upgrade_workflow 单独入口仍有窗口"不属实；准确口径是 unified 写前残余窗口无防护；`expected_plan_fingerprint` 为死参数。
6. #8 在结构遍历中遇到根以下不安全链接时，两版均保留已收集的结构诊断、清空自动修复动作，跳过后续工作项和交付物检查。根别名误报已修复，两种场景分开判定。

## 明确不修（硬边界，转录自原分析文档，防"为修而修"）

1. 假设性触发：copy_template_tree 的 UTF-8 假设、反斜杠 artifact ID 的 Windows 穿越、文档基线伪造（单用户信任边界）。
2. 纯卫生零业务影响：诊断重复报两条、`fix --json` 不列修复内容、usage banner 噪音、`_save_metadata` 死代码、`structure_plan` 裸元组、`__import__("sys")`、upgrade 模块级 IO、建议后缀混堆、ID 尾随连字符、`light_cli --save` 预检错位、双锁并存、check 阻断时丢部分只读诊断。
3. 设计取舍已定：时区偏移表示、`created_at` 双标准、`completed→in_progress` 清历史、草稿覆盖即"重生成"语义、`version` 恒 1、CLI 不加 `--source`。
4. 已裁决不采纳：validate_agent_draft 接线、aggregate 双记账修正、测试随包、日期表示统一。
5. 能力缺口（长期路线，不是 bug）：结构化查询/导出、审计流水、disable 命令、多用户语义。

## 策略记录（2026-12-08 已定调）

- 不做一次性"全量问题修复"需求；**不预先分散绑定到具体能力需求**（能力方向仍在想法/讨论阶段，未立项）。
- 采用**公共看板 + 申领制**：后续迭代无论何时确定、何时开发，从本看板申领条目；修复验证通过后回写状态与验证证据。
- 每条目关联详细 bug 描述（`BUG-*.md`），作为申领后的修复方案输入与生命周期记录（用户 2026-12-08 补充要求）。
- Agent 早前的"归属映射"建议已撤回（绑定过早）；保留的只有看板上的**申领条件**（联合交付、O23 门槛）和**优先级提示**（非绑定、非排期）。
