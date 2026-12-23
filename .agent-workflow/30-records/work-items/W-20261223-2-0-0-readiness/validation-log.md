# 2026-12-23 个人预发前复审

- 复审结论为有条件通过，可以准备个人预发。当前 `2.0.0-beta.1` 取自 `feat-2-0-0-experiment` 的 `9d3e3db` 加未提交变更。未覆盖日常安装，未接入真实项目或中央库。
- 修复后全量 2,426 项通过，零跳过、零排除。临时 PostgreSQL 16.15、Neo4j 5.26.31 覆盖原 38 项，停止后均已核对端口。登记簿场景门槛通过。
- 隔离验证覆盖旧项目续写、交接重放、父子项收口、归档恢复、自动备份、程序更新与回退。旧版仍可绕过新保护，切换前需停写并分开保全程序、项目和中央库。
- 当前完整包 108 文件，v7。两种入口检查和完整包校验通过，补充试用说明后复建的压缩包逐字节一致。实际试用包待从干净提交构建并核对差异。

## 如何核对结果

- 在冻结的隔离副本以 Python 3.10.10 运行 `pytest tests experiments/frontier`，用时 502.65 秒。首轮有 1 个临时目录断言失败，原因及修正见[修复过程](progress/001-试用前复审与修复.md)。Python 3.8 另跑 158 项定向验证通过，未在该解释器跑全量。
- 运行 ID `14641fcb5ee7453cbecf2cf230d94849`。运行时与复核时的源码摘要均为 `b32c0d1405ad87c839d04ac9d1f776bb1e3f7d6d0b63575fae5cbefdb55b2bb5`。用可信运行输出的报告 SHA-256 `deeb2a06e0493dbc7c5e1e4b5bf47337f3173130e96f25a4edce950a74d5ec6c` 读回报告，`experiments.frontier.validation_gate` 返回 `ready=true`，各错误列表为空。该门槛仅覆盖登记簿场景目录。
- 组合包内容 SHA-256 `82f5b11e4695877c7b11d98559f7459bc072853854bcbde958bc1336f9bf7730`，清单 `0b4dc1ef9cfeaf8de84a14196f91376e4eee81869e749ac692160ea7dd27c241`，压缩包 `4fe38c8cc460f9c3b8f3690b25ff5015830002494f813fb314e6aefd25581847`。`dirty=true`。下表按[计划 V01–V20](../../../../docs/plans/2.0.0-iteration-plan.md#11联合验收清单)列证据。命令、断言和自动用例有交叉，不能相加为覆盖率。

## 同一候选包的实际操作

| 场景 | 已核对的行为与边界 |
|---|---|
| V01、V02、V18–V20 | 328 条命令，184 条只读，21 次非零退出前后无落盘变化。覆盖切换项目、唯一目标、阻塞解除、规则变动、补漏重开和跨月重放。普通 SQLite 查询可改变辅助文件，不能承诺所有只读路径在系统层零写入。 |
| V03、V06、V15 | 独立接手主路径 69 项、父项 5 项、中断恢复 11 项均符合预期。组合收口证据变化时父项保持进行中。新增订单更正盲验使用本轮中间包。[上轮真实 Codex 与 DSH 双向验收](../W-20261223-2-0-0-joint/validation-log.md#双向交接)用作对照，本轮实测见下文。 |
| V04、V07–V09 | 旧项目 315 条命令、75 个核对点无差异。独立 beta.5 试用 135 次调用、43 项核对通过。切换前 2 条、新版续写后 5 条、恢复配套旧副本再写后 3 条，单独保留新成果。首次提醒、丢响应重试及换会话均指出旧摘要问题。未改个人批注或父仓库索引。 |
| V05 | 六类路径、三类项目各三轮，共 54 对。状态和接手主动读取字符下降 31.26% 至 44.94%。记录、汇总及升级增加 2.69% 至 12.50%。不能推算真实会话的令牌和费用。 |
| V10、V11、V14 | 24 组共 866 条命令无预期差异，独立登记簿核对 58 项通过。系统 Python 3.9.6 对静止库首次补备及保护均成功。旧程序恢复造成配置与主库代次不一致时，诊断返回 `partial`、`generation_mismatch`、`covered=false`，拒绝改名且主库未变。手动保全后经同源恢复重新对齐。 |
| V12、V13、V17 | 两个临时 HOME 执行 35 条命令。原路径离线后区分可补入、相同、冲突及目标独有项。拒绝覆盖冲突，补入后重复执行无变化，重试同一活动未重复，新增独立结果后共 4 项 6 条活动。未授权的订单原件未带出，新端未继承自动备份许可。快速包、限期材料和轮换边界另由自动回归覆盖。 |
| V16 | 独立安装重放 10 组 178 步，146 次正常退出、29 次拒绝、3 次主动中断。逐份核对 27 个切换前备份，未发现切换改动项目、登记簿、包外配置或相邻技能。1.4.0 及 beta.5 均实测更新、回退、配套项目和库恢复后续写。另一个兼容性探针退出 2，已知限制见下文。 |

## 独立会话与压力验证

- 登记簿同题两会话各自从中央两页核到 4 节点、3 关系、7 份备份，最新修订 8。第一问只查中央。第二问授权部分项目，均只纳入 12 月 11 日巡检中心一条活动。西港证据变化，南港仅有 11 月 26 日记录，东站拒读。关系已验证，节点与日期范围部分覆盖，未全面查阅历史证据正文。
- 独立执行者另遇中央登记改名为联合稽核组、修订 9、备份 8，正确提示落后。第三人对照两份回答与 9 次采集结果，各观测点中央文件未变，未出现 WAL、SHM 或 journal。未做操作系统级文件访问审计。
- 12 个进程同时创建同一编号，一次成功、11 次拒绝。占用锁时约 5.14 秒受控返回，释放后成功。写一半强杀后可用原号重试。新建至 250 项后检查通过，备份的 1,510 个文件包含 250 份状态，无隐藏暂存目录或强杀前的临时正文。10 轮 CLI 状态查询中位 206 毫秒，指定接手中位 134 毫秒。并行负载下的本机样本不能代表容量上限。

## 原端离线与真实客户端

- 新接收人只拿到可信完整归档、归档摘要和候选程序，恢复后逐一核对 37 个文件。3 个工作项有 4 条原活动。订单明细未授权带出，接收人指出无法判断 4 单和后来 7 单是否重叠，未臆算总数。获知原端程序完整摘要并确认停写后追加一条更正。活动变为 5 条，未开启备份或登记。
- 模拟首次响应丢失，原参数重试因快照过期退出 2，既有记录不变。主会话另行核对授权、原输入、3 条当前项引用及新快照，只替换快照重试，退出 0，`recorded=false`，返回原活动，全部项目文件的内容和修改时间不变。将操作步骤补入[试用说明](../../../../docs/usage.md#实验预览版)。未放松快照校验。
- 真实 DSH 0.3.0-rc.4，使用 `deepseek-flash` 配置和手动包入口，四个独立进程均退出 0，均交回正确完整程序摘要。仅用合成数据。主机两份配置与认证文件的大小和修改时间前后一致。两次只读复核均未改变项目文件的内容和修改时间。
- Codex 发起走访核查，首批已核实 36、待确认 9。DSH 核对两批后为 37、6，指出旧说明过期。原路径离线，快速包可读且拒绝激活。完整包恢复后未带出个人便签，Codex 重算第三批得到 46、12。只读写入、旧快照及截短摘要均被拒，重试成功且只新增一次。DSH 新会话核出 46、12 以及三条不同活动，未累计各次重算值。
- 反向由 DSH 发起第一册校对并交接。Codex 保存第二册，重试未新增。DSH 只读复核两册通过 345 字。保留稿号原样时待改 130 字，合并前导零时待改 57 字。保留口径争议和签收要求。两条活动无重复。两组共五条依据已独立校验摘要、行数和生命周期。
- 在本次指定客户端与配置上达到手动接入 L2。四个进程的工具调用数和秒数分别为走访续写 10 次、42.50 秒，恢复复查 46 次、127.29 秒，发起校对 74 次、200.92 秒，交回复查 36 次、105.69 秒。发起校对曾多次读取源码核查登记和写入范围。个人试用需观察额外读取和响应延迟。未拆分模型、网络与本地工具耗时，不能将其归因于单个脚本。

## 遗留风险和下一步

- 安装首轮脚本共执行 174 步，汇总时有一组未完成。旧 beta.5 更新器将缺清单的目录误判为旧式安装，新版拒绝直接回滚到该残缺备份。保留原结果，第二轮将两种工具分开核对。新版预检和回退均拒绝且现场未变。旧工具仍会降级，个人文件只留在备份中。另复制一份备份，单独找回个人文件，对照可信原件后重新验包成功。清单与全部版本标记同时遗失时仍难区分损坏副本和真正旧式安装。
- 切换探针确认旧写入器能改动项目或使中央库修订达到 4、备份停在 3。旧迁移器拒绝包含新增月份表的库。使用[本轮候选包工具](../../../../docs/usage.md#更新中断与回滚)，停止旧会话写入，分别保存并核对三类回退点。不能停写时继续使用隔离副本。
- 建议从干净提交重新打包，核对交付文件和来源差异，用实际解压件复验更新、回退、恢复后续写和目标客户端接手。真实安装、真实项目、桌面自动发现、实体异机、跨月留存及全模型组合均未验。其他停止条件见[风险清单](risk-log.md)。

## 收口 2026-12-23T15:26:34+08:00
- 摘要：个人预发前复审与隔离复验完成。修复创建中断、父项证据、旧摘要提示、登记簿恢复代次及安装回退问题。可准备个人预发，尚未切换日常安装。
- 测试：全量 2426 项通过，零跳过。登记簿场景门槛、旧安装及回退、离线恢复盲验、响应丢失后的新快照重试、真实 DSH 双向交接均已复核。旧工具可绕过保护，实际异机、长期使用及其他模型待验。
- 工作区差异快照（非本轮归属）：.agent-workflow/30-records/current-status.md, CHANGELOG.md, README.md, VERSION, agent-workflow/SKILL.md, agent-workflow/assets/templates/.agent-workflow/README.md, agent-workflow/assets/templates/AGENTS.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/init-mode.md, agent-workflow/references/workspace-mode.md, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/delivery\_context.py, agent-workflow/scripts/document\_baseline.py, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/resume\_context.py, agent-workflow/scripts/task\_context.py, agent-workflow/scripts/upgrade\_workflow.py, agent-workflow/scripts/workspace\_assets.py, agent-workflow/scripts/workspace\_incremental.py, agent-workflow/scripts/workspace\_restore.py, docs/compatibility.md, docs/usage.md, experiments/frontier/global\_registry.py, experiments/frontier/handoff.py, experiments/frontier/mvp\_light.py, experiments/frontier/node\_workflow.py, experiments/frontier/registry\_backup.py, experiments/frontier/registry\_migration.py, experiments/frontier/release\_update.py, experiments/frontier/skill/SKILL.md, experiments/frontier/skill/references/handoff-mode.md, experiments/frontier/sqlite\_store.py, experiments/frontier/test\_handoff.py, experiments/frontier/test\_handoff\_journey.py, experiments/frontier/test\_real\_project\_trial.py, experiments/frontier/test\_release\_update.py, .agent-workflow/30-records/work-items/W-20261223-2-0-0-joint/, .agent-workflow/30-records/work-items/W-20261223-2-0-0-readiness/, tests/test\_joint\_entry.py, tests/test\_joint\_legacy.py, tests/test\_joint\_parent.py, tests/test\_joint\_registry.py, tests/test\_trial\_legacy\_advice.py, tests/test\_trial\_readiness.py
