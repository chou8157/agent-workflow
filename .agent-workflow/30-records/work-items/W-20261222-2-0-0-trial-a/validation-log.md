# 试用 A 验证记录

2026-12-22 在本机临时目录、合成项目和隔离用户目录中复验。涉及自动登记时使用临时登记簿，其余测试关闭自动登记。开发包未安装。原始命令输出和机器报告仅留在临时目录。

## V07 收口与活动重试

- [#14](../../fix-backlog/BUG-14-closeout-activity-replay.md) 的旧命令组合回归在 `v1.4.0` 和 `b533e71` 各复现 1 项失败、3 项通过。动态证据路径累计 1、2、3 条。修正后重复执行 `finalize_context.py`、`light_cli.py record` 和 `report` 均维持 1 条。固定证据、首次登记、旧空活动字段和独立复做均有回归。
- `experiments/frontier/test_recoverable_closeout.py` 使用子进程在六个落盘或响应位置强制退出。复核原操作、冲突、用户内容变化、并发升级、登记续办、历史时间、归档和重开。回归包含先失败再修复的锁外误拒、归档新增操作和空白原因重开用例。
- 独立 CLI 压测用 4 种组合 × 3 轮 × 8 进程，首轮 96 次请求，逆序另重试 96 次。最终 12 批均符合预期。另测 6 类输入冲突、7 个日期窗口、丢响应、断管及完成后续工作再重试。见[故障与修正](progress/001-可靠收口与专项复验.md)。没有模拟真实断电或跨客户端并发。

## V01–05 接手和成本

- 组合包 `scaffold_workflow.py --new-directory`、`task_context.py`、`resume_context.py`、`light_cli.py closeout/report` 和 `check_workflow.py --require-work-items` 串行走通无 Git 调研。`tests/test_resume_context.py` 与 `tests/test_trial_a_workflow.py` 覆盖目标选择、边界和拒绝行为，包含被授权的 Git 子目录与外层无关变更。
- [接手和成本对照](progress/002-试用A接手与读取对照.md)包含三组两批共 216 次命令、独立新会话、资料冲突、补核及再接手、批量收口和 1,000 个归档项试验。固定材料对照达到首轮字符目标。实际日常客户端每组至少三次配对以及补读、自动注入和等待成本仍待验。
- 对当前开发仓库做只读定位，默认选择与指定选项均指向本工作项，提示尚未收口的活动依据缺口。仅查状态显示 36 个完成、1 个进行中。对照本轮收口前 569 份工作流文件的内容与修改时间，均未变化。

## V14、V18–20 汇总与规则

- 用临时 SQLite 明确连接三层项目。给两个下级建立父子工作项，模拟 11 月完成和 12 月补验并回放旧操作。11 月、12 月、拒读末级后的 12 月、两月合计、拒读且窗口内无已知活动分别为 2、3、2、5、0 条。拒读返回 2 并列出缺口。未知日期不推算，源文件摘要不变。
- 独立新会话验证跨项目格式切换、引述与脱敏门禁失败。组合命令拒绝对归档项新增操作，原结果可复核。额外在副本中模拟 2026 年 12 月归档和 2027 年 1 月另建关联项。两期汇总分别为 2、1 条，归档文件内容和修改时间均未变化。
- 模拟脱敏检查连续两次失败，重入时均定位为受阻。草稿修订并通过样例检查后仍保持受阻，明确执行恢复才进入进行中，重试未重复写入。此处仅检查合成标记和交接行为，未导出或发布。真实跨客户端恢复仍待验。

## 环境与构建

- `python3 -m py_compile` 检查 11 个变更的运行脚本。`python3.10 -B` 调用 `quick_validate.py` 检查基础包和实验组合包，均通过。
- `python3 -B experiments/frontier/build_release.py build --output <临时目录>` 与 `verify`、包内 `release_package.py verify` 通过。清单共 97 文件，SHA-256 为 `a780aaa3fa1edfff09a4c8f29f7897b164f6c1f45a3ac6cef330d784b8005d39`。该包来自检查点上的未提交源码，只用于本轮实验。
- Python 3.10.10 定向回归 186 项通过，耗时 105.50 秒。范围为 `tests/` 中的 `test_finalize_context.py`、`test_task_context.py`、`test_resume_context.py`、`test_trial_a_workflow.py`、`test_global_registry_integration.py` 和 `experiments/frontier/` 中的 `test_legacy_closeout_replay.py`、`test_recoverable_closeout.py`、`test_activity_closeout.py`。

## 最终全量回归

在隔离的固定源码副本执行 `python3 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -p experiments.frontier.validation_run --validation-report <临时报告>`。Python 3.8.3 共采集 1,872 项，通过 1,834 项，失败 0 项，跳过 38 项，耗时 703.12 秒。PostgreSQL 与 Neo4j 专用环境各有 18 项未配置，另有 2 项服务环境测试未启用。

用终端独立输出的摘要和 `validation_run.read_report` 回查当前仓库。运行前后源码一致，测试清单和逐项结果匹配，无排除项。仅保存核验标识。

- 运行标识 `62c5f179b09c4230b6a41d702d33b09d`
- 源码与夹具 SHA-256 `a699a48a988bf1ee50fdecbe9d288abaeaa6146d447d0946d60f0063dbde14b4`
- 报告 SHA-256 `62c138532945069d665b8aef2a87b79b0d7199c9d09723df04d7cc6802699a30`

## 收口 2026-12-22T15:17:57+08:00
- 摘要：阶段 2 已修复 #14 组合重试多计，完成单端收口恢复、只读接手及试用 A 隔离验证。真实客户端体验待验。
- 测试：Python 3.8 全量 1834 通过、38 环境跳过，Python 3.10 定向 186 通过。8 进程并发、六处中断、独立接手、跨期汇总及 97 文件组合包校验通过。
- 工作区差异快照（非本轮归属）：.agent-workflow/15-modules/agent-workflow-skill.md, .agent-workflow/30-records/current-status.md, .agent-workflow/30-records/fix-backlog/BUG-14-closeout-activity-replay.md, .agent-workflow/30-records/fix-backlog/README.md, .agent-workflow/30-records/progress-log.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-write-safety/.state.json, .agent-workflow/30-records/work-items/W-20261222-2-0-0-write-safety/current-status.md, agent-workflow/SKILL.md, agent-workflow/references/collaboration-mode.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/init-mode.md, agent-workflow/references/record-mode.md, agent-workflow/references/use-mode.md, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/project\_upgrade\_transaction.py, agent-workflow/scripts/scaffold\_workflow.py, agent-workflow/scripts/task\_context.py, docs/compatibility.md, experiments/frontier/activity\_closeout.py, experiments/frontier/build\_release.py, experiments/frontier/light\_cli.py, experiments/frontier/node\_workflow.py, experiments/frontier/skill/SKILL.md, experiments/frontier/skill/references/network-mode.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/, agent-workflow/scripts/finalize\_transaction.py, agent-workflow/scripts/resume\_context.py, experiments/frontier/test\_legacy\_closeout\_replay.py, experiments/frontier/test\_recoverable\_closeout.py, tests/test\_resume\_context.py, tests/test\_trial\_a\_workflow.py

## 独立使用复验

2026-12-22 对 [7 名子 Agent 的独立使用与修复](progress/003-独立实用验收与修复.md)做最终复核。上文 1,834 项通过、38 项跳过是前一轮结果，以下一次完整运行作为当前实验代码依据。

- 先单跑此前跳过的 38 项。本机创建独立 PostgreSQL 16.15 和 Neo4j Community 5.26.31，随机账号、全新数据目录、仅回环监听。两套后端各 19 项通过。最终全量沿用这个隔离方案，在新的源码副本和全新数据库重新运行。结束后两个进程均正常退出，对应端口无监听。
- 早期 Python 3.8 回归发现接手提示缺少“优先恢复”，已修正。首次带服务的全量运行有 1 项失败，临时复制过程漏带 `.agent-workflow/.capabilities.json`。补齐工作流夹具后复验通过。最后修正单项目报告失败原因后，从启动前就备齐夹具的新副本重跑全量，未删改用例或排除测试。
- Python 3.10.10、psycopg 3.3.6、neo4j 驱动 5.28.6。在隔离用户目录与登记簿执行 `python3.10 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -p experiments.frontier.validation_run --validation-report <临时报告> --tb=short -rs`。47 个测试文件，共 1,930 项通过，0 失败、0 跳过、0 排除，耗时 360.87 秒。
- 取终端独立输出摘要，用当前仓库 `validation_run.read_report` 核验报告、运行前后源码和逐例清单。此前跳过的 38 个 ID 均通过。REG-01 至 REG-07 共 8 条场景映射均命中通过用例。尚未进行实际日常客户端的全部新旧会话配对和跨端试用，未申请发布放行。
- Python 3.8.3 用 `python3 -B -m pytest -p no:cacheprovider -q` 复跑 10 份测试文件的 257 项，全部通过，耗时 205.51 秒。覆盖 `tests/` 中的 `test_trial_a_workflow`、`test_resume_context`、`test_task_context`、`test_finalize_context`，以及 `experiments/frontier/` 中的 `test_recoverable_closeout`、`test_mvp_light`、`test_light_report_output`、`test_legacy_closeout_replay`、`test_registry_backup`、`test_activity_closeout`。系统 Python 3.9.6 的登记与备份专项另通过 50 项。各批次数量不相加。
- 基础包与组合包 `quick_validate.py`、14 个脚本 `py_compile`、构建端和包内 `verify` 均通过。最终组合包再次实跑小店、问卷、多项目与中断场景，另做独立接手与并发验证。包共 97 文件，沿用 1.4.0 和 v7 元数据，来自未提交的实验源码。未安装或发布。

本次全量与组合包的核验标识如下。

- 运行标识 `5c6ebdd53eff462bb5464bc5129087b1`
- 源码与夹具 SHA-256 `835991d82706eebbf690dcf41bc10e962f8944e9a39db034c6be9e3482664ea6`
- 报告 SHA-256 `9a5d2191e749eb3762fed443ffb579715852e1de44eed3b2267ef4096507bc90`
- 组合包清单 SHA-256 `e0aa07841a431a297efdacca4dec98a4181652c5ce9583eccfab920712434b43`

## 收口 2026-12-22T16:15:21+08:00
- 摘要：试用前独立实测已修复报告误写与漏计、登记簿备份恢复、归档和中断接手问题。日常客户端试用待验。
- 测试：7 名子 Agent 参与隔离验证。全量 1930 项通过，零跳过，含 38 项 PostgreSQL 和 Neo4j 测试。Python 3.8 定向 257 项、系统 Python 3.9 专项 50 项通过。独立接手、256 次并发请求与 97 文件组合包复核通过。
- 工作区差异快照（非本轮归属）：.agent-workflow/15-modules/agent-workflow-skill.md, .agent-workflow/30-records/current-status.md, .agent-workflow/30-records/fix-backlog/BUG-14-closeout-activity-replay.md, .agent-workflow/30-records/fix-backlog/README.md, .agent-workflow/30-records/progress-log.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-write-safety/.state.json, .agent-workflow/30-records/work-items/W-20261222-2-0-0-write-safety/current-status.md, agent-workflow/SKILL.md, agent-workflow/references/collaboration-mode.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/init-mode.md, agent-workflow/references/record-mode.md, agent-workflow/references/use-mode.md, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/project\_upgrade\_transaction.py, agent-workflow/scripts/scaffold\_workflow.py, agent-workflow/scripts/task\_context.py, docs/compatibility.md, experiments/frontier/activity\_closeout.py, experiments/frontier/build\_release.py, experiments/frontier/global\_registry.py, experiments/frontier/light\_cli.py, experiments/frontier/light\_report.py, experiments/frontier/mvp\_light.py, experiments/frontier/node\_workflow.py, experiments/frontier/skill/SKILL.md, experiments/frontier/skill/references/network-mode.md, experiments/frontier/test\_mvp\_light.py, experiments/frontier/test\_registry\_backup.py, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/, agent-workflow/scripts/finalize\_transaction.py, agent-workflow/scripts/resume\_context.py, experiments/frontier/test\_legacy\_closeout\_replay.py, experiments/frontier/test\_light\_report\_output.py, experiments/frontier/test\_recoverable\_closeout.py, tests/test\_resume\_context.py, tests/test\_trial\_a\_workflow.py

## 检查点后隔离试用

2026-12-22 使用 `8e8314b` 干净源码的 97 文件组合包。3 个独立会话不继承原对话，分别在临时副本操作。原样例和两次只读接手前后的文件内容、修改时间均一致，隔离登记簿为空。

- 调研首轮接手区分了“仅确认离线查看”和“已明确不能离线编辑”。补充勘误并收口后，同标识重试未改写文件。新会话回查原文，判定乙 1.2 不满足需求、1.3 仍属计划，甲仍待实测。12 月汇总保留两条活动。样例仅更新了工作项，公共状态仍有旧待办，新会话识别了差异。跨端验证时继续关注这一情形。
- 账单先只读核对回执，再用原输入续办并重试。活动数 5 → 6 → 6，核实了新增证据摘要。仅工作项状态文件变化和已完成回执移除。客户笔记、历史进展、验证记录及发票工作项保持不变。
- 将本机 `1.4.0-beta.5` 复制到临时安装根目录。按计划指纹执行更新，核对备份和 97 文件清单，用更新后的副本只读定位调研工作项。随后按回滚计划恢复，93 文件清单通过，逐文件内容与原安装一致。日常安装的内容和修改时间未变。
- 实验包沿用 `1.4.0` 和 `stable` 元数据，仅验证更新机制。正式候选包仍需独立版本、兼容性和更新回滚复验。程序回滚不恢复项目和登记簿数据。真实客户端连续体验、双端交接和异机恢复仍待验。

## 收口 2026-12-22T16:38:46+08:00
- 摘要：Agent 已完成换会话接手、补充勘误、中断续办及安装副本更新回滚试用。日常安装未切换。
- 测试：3 个独立会话参与。调研勘误重试保留两条活动，账单续办与重试为 5 → 6 → 6 条。安装副本更新后 97 文件校验通过，回滚后 93 文件校验通过且与原包内容一致。
- 工作区差异快照（非本轮归属）：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/current-status.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/validation-log.md
