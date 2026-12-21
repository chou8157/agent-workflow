# 1.4.0 验证记录

## 2026-12-21 本地与独立验收

- 发行来源 `c53145f3fc52bf275cb620d0dd1227aa524ff870`。隔离 Python 3.8.3 完整运行 `tests` 和 `experiments/frontier`。收集 1,658 项，1,620 项通过，38 项跳过，无排除、失败或错误。JUnit 数量一致。PostgreSQL 和 Neo4j 专用环境各缺 18 项，另 2 项未启用服务环境。
- 运行编号 `5174e5a1188b45328aef837e53cdbbd2`。终端报告 SHA-256 为 `3c3b3ebe16348858a3605e14085e8eb74233b9b7d138c4b7b58fc74d5e33abb7`，源码摘要 `5d4ab7c2fcf1a5cd528bad9872766bfe1878e28295462a8ec56184715181fc06`，运行前后与发行提交一致。逐项复核跳过原因和 8 个映射场景，`validation_gate` 返回 0。
- 原会话在合成工作集根、新会话在空目录核对 REG-04 和 REG-07。中央修订 10，备份 9。12 月 14 日至 20 日的报告读取 3/4 个节点，拒读 1 项，返回 2 条活动。关系已核实，根日期未知，历史资料正文未查。三组获准读取的项目各 61 个文件摘要不变。
- 独立执行和交叉审查覆盖单条分页、拒读和窗口外对照。4 页共 4 节点、3 条关系。12 月 13 日和 21 日的对照均将期外活动与未知日期区分。Python 层审计只观察到获准项目。健康检查审计拦截来源为 `/dev/null`。SQLite 读取可产生 WAL/SHM 辅助文件，严格禁止任何写入时新会话使用摘要相同的隔离静态副本，未以原库打开失败的结果断言健康。
- 发布准备前后的严格工作流检查通过。候选相对 beta.5 的 30 份变更 Markdown 中共检查 170 个本地相对链接，目标均存在。登记场景结论不覆盖[后移问题](pending-fixes.md)。未验证真实外部项目、生产环境、硬件断电或多机并发。

## 组合包与升级

- 正式候选由干净 Git 来源组合构建，`stable`、v7、93 个清单文件，格式与独立摘要检查通过。相对已核验的 beta.5，只有 `SKILL.md` 版本行、`VERSION`、发行信息、说明和清单变化。标签复建压缩包与候选逐字节相同。
- 从公开下载的 1.3.0（87 文件）和已核验 beta.5 副本分别做临时安装、重复安装、更新、重复更新和回滚。两组项目各 18 个文件保持不变，原程序均逐文件恢复。v6 项目提示 `workflow_upgrade_required`，v7 项目检查通过。1.4.0 首次和重复安装、工作项创建与读取通过。
- 补充 beta.5 后续记录追溯。[652448f 的 CI](https://github.com/chou8157/agent-workflow/actions/runs/50723410418) 与 [652fe4b 的 CI](https://github.com/chou8157/agent-workflow/actions/runs/50741909762) 均成功，原发行标签仍指向 `65556e4`。

## 远端验收与公开资产

[发布分支](https://github.com/chou8157/agent-workflow/actions/runs/50746146531)、[主线](https://github.com/chou8157/agent-workflow/actions/runs/50747886864)和[标签](https://github.com/chou8157/agent-workflow/actions/runs/50747904602)均在同一发行提交通过三环境检查。9 份报告的源码摘要、用例集合与本地一致，各环境在三轮中的逐项结果一致。macOS 15 / Python 3.12 为 1,620 通过、38 跳过。Ubuntu 22.04 / Python 3.8 和 Ubuntu 24.04 / Python 3.12 各 1,612 通过、46 跳过。额外 8 项均限 macOS 且在该环境通过。9 个归档的自带摘要和包内全部文件均已比对。

[实际发行](progress/002-正式发行与下载核验.md)的三份附件分别经 GitHub CLI 和匿名公开资产接口下载。重新解压实际下载的归档，校验完整清单和发行来源，复跑首次安装、重复操作、两条更新与回滚路径。均通过。未切换本机安装。

## 收口 2026-12-21T15:17:01+08:00
- 摘要：已合入主线并正式发布 1.4.0，公开附件与原候选一致，Latest 已读回。本机保留 beta.5，缺陷与新功能后移。
- 测试：本地 1620 通过、38 跳过，validation_gate 通过，分支、主线、标签三环境 CI 和 9 个组合包核对通过，实际下载包隔离安装及两条更新回滚通过。
- 工作区差异快照（非本轮归属）：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/progress-log.md, .agent-workflow/30-records/release-experience.md, .agent-workflow/30-records/work-items/W-20261221-release-1-4-0/.state.json, .agent-workflow/30-records/work-items/W-20261221-release-1-4-0/current-status.md, .agent-workflow/30-records/work-items/W-20261221-release-1-4-0/pending-fixes.md, AGENTS.md, README.md, .agent-workflow/30-records/work-items/W-20261221-release-1-4-0/progress/002-正式发行与下载核验.md, .agent-workflow/30-records/work-items/W-20261221-release-1-4-0/validation-log.md
