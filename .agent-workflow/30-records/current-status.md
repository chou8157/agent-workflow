# 当前状态

## 项目状态（结构化）

```yaml
project_status: maintenance
current_phase: registry_evolution_planning
primary_work_item: W-20261215-global-registry-evolution
updated_at: 2026-12-15
```

## 当前结论

- 2026-12-15 已建立[登记簿演进工作项](work-items/W-20261215-global-registry-evolution/README.md)，继续试用 beta.2。登记和显式关系统一管理，各项目保留本地事实。已确认十项决策及批量升级，产品实现及实际迁移未开始。
- `1.4.0-beta.2` 已于 2026-12-11 从实验分支发布为预发布；文档说明覆盖全局登记簿、v7 产物治理、日常任务协作与收口可靠性、交付判定和路径保护。完整证据见[发布工作项](work-items/W-20261211-release-1-4-0-beta-2/README.md)。
- 发行标签 `v1.4.0-beta.2` 固定于 `ea7622b`，下载包为 preview / v7 / 92 文件。完整回归 1488 passed / 38 skipped，发行提交三环境 CI 成功，资产 SHA-256 与临时更新/回滚核验通过。
- 实验分支为 `feat-global-registry-p1-20261209`；后续发布记录与文档澄清留在该分支，不移动发行标签。代码状态见[发布代码记录](work-items/W-20261211-release-1-4-0-beta-2/code-state.md)。
- `main` 保持 `a0c4569`，稳定发行仍为 `1.3.0/v6`；本机已于 2026-12-14 更新为 `1.4.0-beta.2/v7`，92 文件校验通过，旧 1.3.0 完整备份保留。当前项目保持 v7，模板增量审阅完成，统一计划 complete，无迁移或审阅待办，见[本机更新工作项](work-items/W-20261214-local-beta2-upgrade/README.md)。外部项目未迁移。
- `v1.4.0-beta.1` 保留用于追溯，试用采用文档补齐后的 beta.2；不覆盖旧标签或旧资产。

## 下一步与授权边界

下一会话先读[开发交接](work-items/W-20261215-global-registry-evolution/development-readiness.md)。已认领登记簿 #12、#16、#18、#19。新版本计划默认自动登记，按能力设置最低结构版本，支持批量升级后整库迁移。下列试用安排对应已发布的 beta.2。

1. 发布、本机安装与当前项目同步均已完成。新建会话使用 beta.2，开始长期试用；其他项目如需升级，另对明确范围做只读计划。
2. 记录试用收益、阻碍和缺陷。小问题在实验分支修复并产生新 beta；影响工作流时先停止写入，按安装事务回滚程序，并另行核对项目结构及数据兼容性。
3. 长期试用后由用户决定正式发布及合入 `main`，当前不自动推进这两步。
4. P0 持续维护按[公共看板](fix-backlog/README.md)分批处理。下次迭代讨论从[当前迭代规划](capability-ideas.md)继续。第一批将通用工作空间、跨 Agent 兼容和工作空间资产安全合为一个版本，分阶段实施、统一验收。`2.0.0` 暂定，详细方案待讨论，尚未启动开发。

## 本次版本的能力来源

以下工作项的成果已经纳入 beta.2；各项开发阶段的“未发布”描述属于当时事实，不能当作当前发布状态。

| 工作项 | 纳入内容与证据 |
| --- | --- |
| [全局工作流登记簿 P1](work-items/W-20261209-global-registry-p1/README.md) | 默认关闭的身份、扫描、登记、补账、迁址、关系、注销、备份恢复与导出；V01–V12 本地验收 |
| [PF-003 产物治理](work-items/W-20261210-progress-artifact-governance/README.md) | v7 规则、检查/收口/活动写入共用门禁、历史产物治理 |
| [日常任务协作](work-items/W-20261210-adaptive-collaboration/README.md) | 七类能力路由、限定前提下的收尾去重、独立审查与会话验收 |
| [交付治理修复](work-items/W-20261211-delivery-governance-bugs/README.md) | BUG-03/04/08：判定一致性、先批准后发布、项目根别名一致性 |
| [beta.2 发布](work-items/W-20261211-release-1-4-0-beta-2/README.md) | 完整文档封板、回归、组合包、标签、Release 与实际下载核验 |

## 使用与验证边界

- 全局登记簿采用本机 SQLite 单一权威，项目任务和活动仍在项目本地；未启用项目不访问中央库。旧独立网络、多 worktree、多父操作界面、跨设备及常驻服务不进入 P1。
- 默认关闭仅指全局登记簿。新版程序的产物门禁、协作路由和交付审批会生效；旧项目应先核对升级计划与[兼容说明](../../docs/compatibility.md)，不承诺所有工作流零变化。
- 回滚只恢复运行包，不恢复项目结构或关系库；新 v7 项目和已升级项目需另行评估旧程序兼容性。
- 38 项服务环境、PostgreSQL 和 Neo4j 专用测试跳过；未覆盖全部外部项目、真实硬件断电、网络文件系统和生产环境，未采集行/分支覆盖率。
- 完整运行包必须组合 `agent-workflow/` 与 `experiments/frontier/`；只复制基础源码不能替代发行包。

## 发布治理与接手

- 新会话读取 `AGENTS.md` → 工作流 README → 本文件 → 目标工作项的 README / current-status / work-item；继续 beta.2 时读取其代码状态与验证记录，先核对当前 Git 和远端。
- 发布操作使用[本项目发布流程](../10-project/release-process.md)、[维护者指南](../../docs/releasing.md)和[发布经验索引](release-experience.md)。候选、已发布和已安装分别记录，历史证据不冒充当前结果。
- 安装目录用于运行，不直接开发。状态与活动统一使用已安装的 beta.2 脚本；切换前用户已确认其他写入会话暂停，后续不能混用旧版写入器。
- 当前无发布阻塞；真实使用效果仍待试用，不能由 CI 推定。

## 历史里程碑与候选方向

- [1.3.0 正式发布](work-items/W-20261203-release-1-3-0/README.md)：2026-12-03 正式下载核验并安装，87 文件、v6；标签 `v1.3.0` 固定于 `9b8f0cf`。
- [本机 1.2.0 更新与仓库升级](work-items/W-20261201-local-upgrade/README.md)、[1.2.0 发布](work-items/W-20261126-upgrade-experience/README.md)、[主线推广与 v5 备份](work-items/W-20261125-mainline-promotion/README.md)保留各自历史证据；v5 基线在 `v5-20261125`。
- 三阶段改进与 CI 可移植性修复已纳入稳定 1.3.0，详见[主线整合工作项](work-items/W-20261203-main-integration/README.md)。
- 全局登记路线选型见[最终方案](../../docs/research/2026-12-08-global-workflow-registry-route-selection.md)。[迭代规划与候选能力记录](capability-ideas.md)保留原始讨论，第二批为多工作空间管理和多会话协作，P3 高级扩展暂存。
