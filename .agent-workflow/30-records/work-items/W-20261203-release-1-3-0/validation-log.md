# 1.3.0 验证记录

## 已执行

| 项目 | 结果与证据 | 证明范围 |
| --- | --- | --- |
| 版本输入检查 | 1.3.0 / stable / v1.3.0 一致，当前 dirty=true | 版本与说明可构建；不代表正式发行 |
| 升级测试版本数据修正 | 原 3 failed、39 passed；修正后 42 passed，见 `progress/version-fixture-before.log`（历史文件，已清理） 和 after.log | 修复候选版本与写死未来版本碰撞；未改运行实现 |
| 旧正式资产 | API 资产 799642861，SHA-256 与发布摘要一致，verify 87 文件 | 使用真实 1.2.0 发行包作为基线 |
| 隔离候选验收 | 51 次命令通过，见 `progress/isolated-candidate-evidence.json`（历史文件，已清理） | 安装/更新/重复/回滚、代表旧调用、资料哈希保护及检查变化 |

## 环境与后续门禁

- Python 3.8.3：1331 passed、38 skipped，383.54 秒；Python 3.12.1：1331 passed、38 skipped、1659 warnings，264.35 秒。见 `progress/local-validation-summary.json`（历史文件，已清理） 及两份原始日志。系统 python3.12 未装 pytest，首次调用失败后使用已配置虚拟环境；未改系统依赖。
- 工作流 CLI 没有 --strict 参数；错误尝试退出 2，后续以支持的 --require-work-items --json 执行，不冒称 strict CLI 验证通过。
- 已安装 1.2.0 与候选源码分别运行 --require-work-items --json，均 ok=true、issues=[]。18 份文档的 49 个本地链接全部存在，git diff --check 通过。
- 5668917 的 CI 47108661275 三环境全部成功，干净包再次通过 51 次隔离验收。
- 项目升级预检发现两处 Markdown 元数据与权威状态不一致；仅修正文档后 up_to_date=true、conflicts=[]。原始前后 JSON 见 `progress/project-preflight-before.json`（历史文件，已清理）、`project-preflight-after.json`（历史文件，已清理）。
- 上述为候选阶段记录；最终冻结 CI、发行读回与真实安装现已完成，证据见下文。

## 能证明与不能证明

隔离验收证明选定正常调用及实际 1.2.0→1.3.0 包更新组合可用，快照覆盖的项目文件未被安装切换改写；缺状态的诊断变化确实存在且未写入项目。它不证明所有外部调用、生产环境、断电竞态或全部 OS/Python 均兼容，也不替代发行来源 SHA 和真实安装核验。

38 项跳过：36 项 PostgreSQL/Neo4j 专用环境，2 项服务节点环境；未采集行/分支覆盖率。审批与正文绑定/草稿直发、多文件事务/崩溃恢复、归档替代引用、收口幂等与归属仍后移。

## 收口 2026-12-03T20:42:23+08:00
- 摘要：完成1.3.0版本文档、兼容边界与本地候选验收，等待发布分支CI及正式发行门禁
- 测试：Python3.8.3与3.12.1各1331通过38跳过；隔离验收51命令通过；工作流与文档链接通过
- 变更文件：.agent-workflow/15-modules/agent-workflow-skill.md, .agent-workflow/30-records/current-status.md, AGENTS.md, CHANGELOG.md, README.md, VERSION, docs/plans/next-stable-release-plan.md, docs/plans/release-version-assessment.md, docs/releasing.md, docs/usage.md, experiments/frontier/test_release_update.py, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/, docs/compatibility.md

## 正式发行、下载与真实安装

| 验证 | 实际结果 | 证据 |
| --- | --- | --- |
| 最终 SHA CI | 9b8f0cf 的候选 47111222376、main 47118178807、标签 47123271067 均三环境成功 | `progress/release-ci-evidence.json`（历史文件，已清理） |
| 最终冻结包 | source commit=9b8f0cf、dirty=false、1.3.0 / stable / v6；真实 1.2.0→最终包隔离 51 命令通过 | `progress/final-package-isolation.json`（历史文件，已清理） |
| 正式 Release | 467735553，v1.3.0，非草稿/非预发布；2026-12-03 22:23:15 +08:00 发布，下载核验后设置 Latest 并由 API 读回 | `progress/published-release.json`（历史文件，已清理） |
| 实际下载资产 | 压缩包、摘要、notes 三文件与 API digest 一致；压缩包与冻结包逐字节一致，notes 与 Release 正文按换行规范化一致 | `progress/published-download-verification.json`（历史文件，已清理） |
| 下载包独立执行 | 安全解压，完整性/来源/版本正确；仓库外、移除 PYTHONPATH 后初始化、任务、检查、升级计划和 self 汇总等 6 命令通过 | 同上 |
| 真实安装 | 1.2.0→1.3.0；旧包完整备份哈希一致，安装与下载包逐文件一致；87 个清单文件 verify 及 skill quick_validate 通过 | `progress/installed-verification.json`（历史文件，已清理） |
| 当前项目 | 新安装版 status/plan 为 complete；v6、up_to_date=true、无冲突/迁移/待审文档；check ok=true | `progress/installed-project-status.json`（历史文件，已清理）、`installed-project-plan.json`（历史文件，已清理）、`installed-project-check.json`（历史文件，已清理） |
| 数据保护 | 安装更新及上述只读复核没有改变仓库原有 1444 个受管文件 | `progress/installed-verification.json`（历史文件，已清理） |

压缩包 SHA-256：`c01becfc16e0eeba10fcfabcb6f2297bc3fb937bd2dfb9c82464db9276bb942c`。

安装事务：`13fca5d2f7d04181ac7b5e923d6a3c5c`；旧包备份：`/Users/yizhoucp/.codex/skills/.agent-workflow-updates/13fca5d2f7d04181ac7b5e923d6a3c5c/before`。该事务只回滚运行包，不回退项目数据；未对真实安装执行破坏性回滚，回滚能力在隔离副本中验收。

安装前本会话旧版写入已结束，单独进程核查未发现相关运行命令；这不能探测其他 Agent 会话未来是否启动旧写入。统一预检因待工具更新返回 2 / pending，是正确契约；首个辅助封装误断言退出 0，纠正读取后确认仅工具待更新，项目无待办。并未因此修改产品逻辑。

新增证据证明“实际公开资产与已验包一致”“当前安装内容确为正式 1.3.0”“当前项目无需迁移且原文件未因安装改变”。它们仍不证明全部外部项目、私有调用、生产、跨机器并发、任意断电或未启用服务环境通过。API CI 状态未提供逐例统计，不据此编造远端 passed 数量。

## 发布后记录的远端复核

91990b7a1ff09beb44aaec23d6f1849112c87266 已快进合入并推送 main，无冲突。发布分支 CI 47137439535 与 main CI 47138508046 均三环境成功，见 `progress/record-ci-evidence.json`（历史文件，已清理）。该提交只归档文档/证据，不改变运行源码、VERSION、CHANGELOG 或已冻结资产。

收口前 9 份变更 Markdown 的 21 个本地链接通过，工作流检查 ok=true、issues=[]，git diff --check 通过。旧分支/标签/stash 未改变；发布基线中本次授权 diff 之外的 1405 个文件哈希保持，见 `progress/preservation-check.json`（历史文件，已清理）。活动继续使用新安装版和独立证据行，不改写旧引用。

最后收口提交还会触发独立 CI；交付时按该精确 SHA 读回结果。此处的旧运行编号不代表后续提交已通过。

## 收口 2026-12-03T23:32:48+08:00
- 摘要：完成1.3.0正式发布、资产核验、真实安装及当前项目复核，发布记录已推送main并通过三环境CI
- 测试：发行SHA候选/main/tag三环境成功；91990b7分支/main三环境成功；下载摘要与来源一致；安装87文件及quick_validate通过；项目complete/v6；旧refs与stash保护通过
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/.state.json, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/code-state.md, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/current-status.md, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/progress/README.md, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/validation-log.md, docs/plans/next-stable-release-plan.md, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/progress/005-release-closeout.md, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/progress/closeout-doc-links.json, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/progress/preservation-check.json, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/progress/record-ci-evidence.json

最终本地收口：新安装版更新工作项为 completed，追加活动 activity-2942e06a86fd50aa47987099；工作流检查通过，8 份变更 Markdown 的 22 个本地链接通过，self 活动汇总 full（成功1/失败0/跳过0），新旧活动证据均可核验。

## 原始产物治理说明

2026-12-10 按用户授权清理本工作项 27 个原始输出/临时产物。以上命令、结论、验收边界与阶段 Markdown 继续保留；原始文件名明确标为历史，原文件链接改为摘要说明。此处不再提供原日志逐字节复核，也不表示重新执行过历史测试。

历史变更清单和命令中的路径只说明当时发生的操作；正文中“已归档”等措辞为当时状态。清理明细、备份与历史映射见 [PF-003 治理工作项](../W-20261210-progress-artifact-governance/README.md)。
