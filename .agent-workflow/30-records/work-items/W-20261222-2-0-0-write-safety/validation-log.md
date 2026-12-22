# 阶段 1 隔离验证

2026-12-22 于实验分支 `feat-2-0-0-experiment` 开展。开工点 `7be4b45`，对照 `v1.4.0` 和 `v1.4.0-beta.5`。使用 Python 3.8.3，在临时目录隔离 HOME、TMPDIR 和登记簿。只有合成样本显式启用自动登记。原始日志与临时包未纳入工作项。

## V07 收口

- 对照正式版，两种围栏示例被改写，工作项缺失、非法产物均输出调用栈。新增 4 个回归在对照上失败，普通收口对照通过。
- `tests/test_finalize_context.py` 和 `tests/test_artifact_governance.py` 验证围栏长度与缩进、CRLF、手写段落、引用、旧标题、重复或异常标记。受管区外原文保持，无法确认归属时提示人工补建。预检拒绝退出 1，标准输出为空，项目零写入。成功仍输出 JSON，内部异常保留诊断。
- 仅覆盖 #15 和 #11。原重放规则保留。收口与活动整组重试 #14 和跨端重试后移。

## V08 交付

- `tests/test_delivery_context.py` 对照原版，改过正文与缺摘要历史审批均可发布，CRLF 被转换。128 字节文件限制下批准或发布失败，解除限制后原 ID 重试失败。替代和发布第二次写入中断也无法续办。对照合计 7 项失败，3 项通过。
- 新版按审批摘要、实际字节和内容规则发布。改变正文或缺少批准证明时拒绝，明确重批后可发布，保留实际审批时间。成对提交前保留摘要回执，第一端、第二端中断均可识别和续办。用户修改后保留现场，未完成记录由检查器报告。
- 只覆盖批准、发布、替代。生成、归档不提供双文件回滚保证。目录稳定、单写者是本轮验证前提。

## V09 入口与升级

- 对照正式组合包，初始化没有文档基线，自定义根入口一直处于 review。模拟模板和项目同一行分别修改时，旧计划仅有冲突行号，无法审阅双方正文。
- `tests/test_document_baseline.py`、`tests/test_upgrade_safety.py` 和 `tests/test_unified_upgrade.py` 验证完整模板与部分基线、自填摘要不提升信任、手动对齐后按段采纳、废弃段保留、冲突预览、独占导出、过期计划拒绝和项目事务恢复。完整基线沿用格式 1，部分基线使用格式 2。合法旧版无基线样本显式模拟缺文件。
- 仓库外组合包重放，普通预检保持只读。`review-documents` 预览包含双方正文。按指纹执行后仅新增项目事务锁、事务日志和相邻的 `AGENTS.md.conflict.md`。原件不变。另复现并修复覆盖模式下先改入口再发现基线损坏的问题。

## V10 和 V11 登记簿

- `experiments/frontier/test_registry_backup.py` 及全局登记、演进、兼容写入测试覆盖首次登记、批量合并、空操作、保护点、独立开关、轮换、跨年、损坏回退、备份失败和单独重试。并发登记检查实际覆盖修订与重复快照。迁移使用既有事务的前置双库副本和完成后的保护点。恢复使用既有 quarantine 保护和新代次。
- 仓库外组合包模拟自动登记时备份策略不可读。本地写入成功，警告明确业务已提交。修正策略后单独重试两次分别得到 backup_completed 和 unchanged，修订均为 2。该样本 `doctor` 执行前后全目录文件内容对照无差异，含 SQLite 辅助文件。
- 三节点隔离恢复，快照时已经换父、改名、迁址并注销一个节点。之后再改名和移除关系，恢复后逐项对照节点、路径历史、管理事件、展示名及关系，项目原文未变。实际修订从快照 9 经后续操作恢复至 12，首次写入到 13 并核验新恢复点。
- 补充故障注入发现，修改自动副本展示名后 SQLite 完整性仍通过，旧实验实现允许恢复。已补清单摘要复核。相同输入现拒绝且原库不变。外部手动来源仍使用既有校验。
- 普通备份和自动清理默认开，日期固定按 UTC。合成单节点改名各 30 次，关闭和开启的中位耗时分别为 2.51、16.31 毫秒。观测到的 flock 单次调用最大值分别为 0.008、0.012 毫秒。轮换后 10 个数据库合计 409600 字节。该测量未覆盖大库、长时间锁竞争或断电。
- 限制包括提交至快照之间仍有中断窗口。无效或无法确认归属的文件保留，保护副本另计。旧库未记录的月份无法反推变更。
- 实际变更在同一事务记录 UTC 月份。首次提交即中断且无清单时，模拟到第 12 个后续月，`doctor` 只报告有变更却没有可用恢复点的那个月。事务回滚不留记录。旧库只读检查不建表。普通备份关闭期间仍记录变更月份。
- 组合包另用合成 UTC 时钟生成 108 个 SQLite 文件。先关闭清理，跳过一个月，破坏 4 月最后一份，再开启清理并写入。按日历独立计算的并集与实际保留的 50 份有效副本一致。30 个日末、11 个有备份的完整月均覆盖，4 月退回同月上一份。手动、损坏和未知来源文件内容未变，检查报告后两项异常。

## V05 和 V16 基线

- [样本及读取成本](progress/002-样本与读取基线.md)记录六类固定读取路径的程序对照和未测项。
- 仓库外将当前源码副本临时标为 `2.0.0-lab.1`，只为验证连续升级。组合包 94 个清单文件，基础包和组合包 `quick_validate` 均通过。首次和重复安装正常。对两个各 93 文件的旧版分别验证未停写时拒绝更新、停写后升级和完整回退。仓库外清除 PYTHONPATH 后以包内脚本初始化、创建任务、检查并自动登记。回退前后的项目与登记簿文件逐一比对相同。
- 两个旧版脚本都能直接改写新项目状态。同目录混写仍有风险，后续试用继续隔离。程序回退不会恢复项目或登记簿。未触及真实安装、中央登记簿或正式发行。
- 1.4.0 临时建库登记，实验版 `doctor` 只读检查后未新增表。首次实际改名后有且仅有 `2026-12` 月份。旧迁移器的 `_database_hash` 拒绝未知表，实验版识别该表。旧库迁移和回退应分别使用隔离副本。

## 本轮全量回归

- 2026-12-22 用最终产品和测试副本运行 `python3 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -p experiments.frontier.validation_run --validation-report <临时报告>`。共采集 1696 项，1658 项通过，38 项跳过，0 失败，未排除测试，退出码 0。耗时 553.72 秒。
- Neo4j 和 PostgreSQL 专用环境未配置，各跳过 18 项。另 2 项服务环境未启用。未执行跨平台发行门禁、真实跨端试用或生产环境验证。
- 使用 `validation_run.read_report` 独立核对终端摘要、采集范围、逐项结果与当前源码。运行期间验证范围内的源码未变。运行标识 `bff4c7f90d694a6fa464ce2651be9735`。
- 源码 SHA-256 为 `eec0b5568b516d3a6be74913023c3b9317f274a6b02c9ba4cae22902c2146ce4`。报告 SHA-256 为 `a1126f9e5d39fd257b99ed7fd2c161e57af611fea399e0ccf82184a48721f7e2`。
- 已核对变更的 Python 文件编译、工作流结构与必填字段、文档新增相对链接及 `git diff --check`。看板的“已验证”仅指实验分支隔离回归。

## 收口 2026-12-22T12:23:57+08:00
- 摘要：完成阶段 1 的 8 项收口、交付和入口升级修复及登记簿自动备份与恢复隔离验证。保留旧写入器混写和旧迁移器兼容限制，待复核。
- 测试：最终源码全量 1658 项通过、38 项因服务环境跳过。1.4.0 和 beta.5 隔离升级回退、备份轮换与恢复演练通过。
- 工作区差异快照（非本轮归属）：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/decision-log.md, .agent-workflow/30-records/fix-backlog/BUG-07a-conflict-content-dropped.md, .agent-workflow/30-records/fix-backlog/BUG-09-supersede-non-atomic.md, .agent-workflow/30-records/fix-backlog/BUG-10a-baseline-lazy-init.md, .agent-workflow/30-records/fix-backlog/BUG-10b-baseline-trust-model.md, .agent-workflow/30-records/fix-backlog/BUG-11-finalize-entry-traceback.md, .agent-workflow/30-records/fix-backlog/BUG-13-approval-content-binding.md, .agent-workflow/30-records/fix-backlog/BUG-15-finalize-overwrites-example.md, .agent-workflow/30-records/fix-backlog/BUG-17-delivery-partial-write.md, .agent-workflow/30-records/fix-backlog/README.md, .agent-workflow/30-records/progress-log.md, agent-workflow/references/delivery-mode.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/upgrade-mode.md, agent-workflow/scripts/artifact\_policy.py, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/delivery\_context.py, agent-workflow/scripts/document\_baseline.py, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/project\_upgrade\_transaction.py, agent-workflow/scripts/scaffold\_workflow.py, agent-workflow/scripts/unified\_upgrade.py, docs/compatibility.md, experiments/frontier/build\_release.py, experiments/frontier/global\_registry.py, experiments/frontier/global\_registry\_cli.py, experiments/frontier/registry\_migration.py, experiments/frontier/skill/references/registry-mode.md, experiments/frontier/sqlite\_store.py, experiments/frontier/test\_global\_registry.py, experiments/frontier/test\_registry\_evolution.py, experiments/frontier/test\_registry\_field\_regression.py, tests/test\_delivery\_context.py, tests/test\_document\_baseline.py, tests/test\_finalize\_context.py, tests/test\_upgrade\_safety.py, .agent-workflow/30-records/work-items/W-20261222-2-0-0-write-safety/, docs/adr/0037-document-baseline-ownership.md, experiments/frontier/registry\_backup.py, experiments/frontier/test\_registry\_backup.py

## 专项审查复验 2026-12-22

[范围、分项实测和残余风险](progress/003-专项代码审查与验收.md)涵盖规范与需求两条审查线、模拟工作日、并发、故障注入、性能和仓库外组合包。以下结果对应复评后的源码。

- 首轮集成暴露 7 项失败。5 项来自首次备份提示混入业务警告，1 项为无变化升级仍登记以及测试未构造真实写集，1 项为旧中央 SQLite 测试期望空写推进修订。第二个隔离副本仅余该 SQLite 断言失败。修订旧测试前单独确认空操作零写入、过期修订拒绝和真实关系写入的要求，改用真实增删关系验证 CAS。
- 最终使用 Python 3.8.3 运行 `python3 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -p experiments.frontier.validation_run --validation-report <临时报告>`。采集 1,806 项，1,768 项通过，38 项跳过，无排除、失败或错误。Neo4j 和 PostgreSQL 专用环境缺失各 18 项，另有服务环境未启用 2 项。跳过项保留待配置对应 CI 环境复验。
- 独立用终端摘要和 `validation_run.read_report` 校验源码与报告一致，运行标识 `42512dbf3ab443b28497ed5abbb6a6bc`。源码 SHA-256 为 `94304a0988a9df6e5e4c72fe7bce7a29e6350d52038cd17ff529f10ebc7a9c4a`。报告 SHA-256 为 `ee5ebf2fde2a585ce948456b3afc8cb623f07aca595dc782ab3972966449ddc1`。
- Python 3.8 的定向回归 439 项通过。Python 3.10.10 的收口、交付、升级、登记与备份定向回归 548 项通过，SQLite 另测 14 项通过。定向项与全量有重叠，不累计。基础包与 95 文件组合包通过 `quick_validate`。编译检查覆盖所有变更 Python 文件及 `task_context.py`。
- 按本次报告逐项列入跳过原因并检查 `validation_gate.evaluate_input`。REG-01 至 REG-07 共 8 个映射用例全部通过。发行门槛仍未通过，缺 REG-04 和 REG-07 的真实新旧会话对照及独立探索记录。未将模拟命令当成真实会话。阶段 1 按路径的本机隔离验收通过，真实体验和发布另行判断。

## 收口 2026-12-22T13:06:23+08:00
- 摘要：完成阶段 1 专项审查和隔离复验。修复示例误纳管、交付续办、空升级登记和迁移保护缺口，验证同步备份成本。真实 A 轮写入与发行仍待后续验证。
- 测试：Python 3.8 全量 1768 通过、38 环境跳过，Python 3.10 定向 548 和 SQLite 14 通过。95 文件组合包升级回退、48 命令模拟工作日、143 次并发变更及恢复演练通过。
- 工作区差异快照（非本轮归属）：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/decision-log.md, .agent-workflow/30-records/fix-backlog/BUG-07a-conflict-content-dropped.md, .agent-workflow/30-records/fix-backlog/BUG-09-supersede-non-atomic.md, .agent-workflow/30-records/fix-backlog/BUG-10a-baseline-lazy-init.md, .agent-workflow/30-records/fix-backlog/BUG-10b-baseline-trust-model.md, .agent-workflow/30-records/fix-backlog/BUG-11-finalize-entry-traceback.md, .agent-workflow/30-records/fix-backlog/BUG-13-approval-content-binding.md, .agent-workflow/30-records/fix-backlog/BUG-15-finalize-overwrites-example.md, .agent-workflow/30-records/fix-backlog/BUG-17-delivery-partial-write.md, .agent-workflow/30-records/fix-backlog/README.md, .agent-workflow/30-records/progress-log.md, agent-workflow/references/delivery-mode.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/upgrade-mode.md, agent-workflow/scripts/artifact\_policy.py, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/delivery\_context.py, agent-workflow/scripts/document\_baseline.py, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/project\_upgrade\_transaction.py, agent-workflow/scripts/scaffold\_workflow.py, agent-workflow/scripts/unified\_upgrade.py, docs/compatibility.md, experiments/frontier/build\_release.py, experiments/frontier/global\_registry.py, experiments/frontier/global\_registry\_cli.py, experiments/frontier/registry\_migration.py, experiments/frontier/skill/references/registry-mode.md, experiments/frontier/sqlite\_store.py, experiments/frontier/test\_global\_registry.py, experiments/frontier/test\_registry\_evolution.py, experiments/frontier/test\_registry\_field\_regression.py, experiments/frontier/test\_sqlite\_store.py, tests/test\_delivery\_context.py, tests/test\_document\_baseline.py, tests/test\_finalize\_context.py, tests/test\_global\_registry\_integration.py, tests/test\_upgrade\_safety.py, .agent-workflow/30-records/work-items/W-20261222-2-0-0-write-safety/, agent-workflow/scripts/markdown\_boundaries.py, docs/adr/0037-document-baseline-ownership.md, experiments/frontier/registry\_backup.py, experiments/frontier/test\_registry\_backup.py
