# 试用 B 验证记录

## 2026-12-22 交接保护与回归

- 受保护写入与两端独立 HOME 共 20 项。覆盖撤权、重复参数、原端未停写或缺少摘要、包内容不一致、错误目录、未知结构、父项阻塞和解除、取锁前变动、正文或链接异常、按行引用、旧报告、两种方向、五处进程中断及同标识复核。详见[双向试用](progress/001-双向交接与权限复验.md)。
- 系统 Python 3.9.6 和实际 DSH 工具试用使用 99 文件临时组合包，清单 SHA-256 `921e9d4482de2d4e38835a08ac9a0c51345bde7236fb98f775aa953e1166a590`，内容摘要 `6a6301c65bcf1db9e66ea109bc294a15b98e0c7f1dd9fb7b4bc267d27d943c98`。构建端与包内校验、基础包和组合包 `quick_validate.py`、相关脚本编译均通过。原安装 `1.4.0-beta.5` 93 文件校验通过。未发布。
- 先前一轮全量通过后，独立会话暴露原端停写和摘要核对顺序问题。增加两项检查，重新构建并复跑全部测试。Python 3.10.10 在独立源码副本执行 `python3.10 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -p experiments.frontier.validation_run --validation-report <临时报告> --tb=short -rs`。最终 1,950 项通过，0 跳过、0 排除，329.17 秒。其中 38 项调用仅监听本机回环的新建 PostgreSQL 16.15 和 Neo4j Community 5.26.31，结束后服务与端口均已回收。使用当前仓库 `validation_run.read_report` 核对源码和逐项清单。
- 运行标识 `cbaaf5c8498641479208715af40dc9bc`。源码与夹具 SHA-256 `8f3590bd01c72b57155482b2e1c536218e381d16af4def8a755e3b274c7d83fa`。报告 SHA-256 `aaea17ec7b9637fc1480b66f2947e2eba0bac7084913ca43df9b0df1b37736a0`。
- Python 3.8.3 定向复跑 `test_handoff.py`、`test_handoff_journey.py`、`test_resume_context.py` 和 `test_recoverable_closeout.py`，82 项通过。与全量结果不累加。
- 在本机小型合成调研项目上连续 7 轮，单独启进程，含解释器启动。只读定位耗时 243、187、189、225、188、183、187 毫秒，交接核对耗时 334、303、300、417、305、301、305 毫秒。普通收口耗时 267、383、271、266、271、271、360 毫秒，受保护收口耗时 326、335、326、338、329、324、408 毫秒。活动逐次增长，后台另有全量测试。仅说明本机样本的开销，不推断大项目表现或模型响应耗时。

## 收口 2026-12-22T17:19:57+08:00
- 摘要：阶段 3 新增跨端交接核对和受保护收口，复验停写与来源检查、只读拒写和中断恢复。DSH 使用固定离线响应，真实模型自主交接待验。
- 测试：最终全量 1950 项通过、零跳过，含 38 项临时数据库测试。Python 3.8 定向 82 项通过。99 文件组合包校验通过。DSH 六次离线调用核对 59 条工具结果。
- 工作区差异快照（非本轮归属）：.agent-workflow/15-modules/agent-workflow-skill.md, .agent-workflow/30-records/current-status.md, .agent-workflow/30-records/decision-log.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/.state.json, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/current-status.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/validation-log.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/use-mode.md, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/finalize\_transaction.py, agent-workflow/scripts/resume\_context.py, docs/compatibility.md, experiments/frontier/activity\_closeout.py, experiments/frontier/build\_release.py, experiments/frontier/light\_cli.py, experiments/frontier/skill/SKILL.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/progress/finalize-466575c88dde26dc.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/, experiments/frontier/handoff.py, experiments/frontier/skill/references/handoff-mode.md, experiments/frontier/test\_handoff.py, experiments/frontier/test\_handoff\_journey.py

## 2026-12-22 独立盲接和回归复验

- [场景、结论和风险](progress/002-独立盲接与故障复验.md)。本次在原工作项内复核 V06、V07 和 V19。首批针对故障的 6 个新用例在修复前均失败。逐轮修复后，Python 3.8.3 重跑交接、双向旅程、定位和中断套件，102 项通过。定向、实测和全量不累加。
- 最终 99 文件临时组合包内容 SHA-256 `9072b80d9163fe010c17544b46d50feb09cb2bd6ffc152f3732163e630f837bb`，清单 SHA-256 `3f849dd6afc0100aedd6bb3aa3bd4116cb4def3443c56b3b7b7d664cced1d697`。沿用 1.4.0 元数据，源码未提交，非发行包。包内校验、两包 `quick_validate.py`、脚本编译和差异空白检查通过。原日常安装 beta.5 的 93 文件清单验证通过，含清单在内的 94 个文件内容和修改时间均未变化。
- 故障组以系统 Python 3.9.6 独立运行。修复前 38 个场景中 9 个失败，最终 38 个通过，共 813 次命令、44 次强制退出。覆盖回执、进展、摘要、验证、状态、返回前中断及多次恢复。回执冲突不覆盖，旧证据变动保留现场，未完成操作不计为成果。
- 目录、版本与权限对照组以 Python 3.10.10 执行。旧包和最终包各 338 次命令，23 个重点样例中旧包 18 次产生写入，最终包全部拒绝且文件零变化。另一次轮询未及时截获第一个中断，进程正常完成，该批次未计作通过。新副本重试完整通过。旧 v6 和旧程序直接访问仍须区分，跨端保护不替代宿主与原端停写。
- 最终包通过 8 进程同项、兄弟项、不同输入、中断恢复、父链竞写及只读祖先复验。1 万份独立证据重放耗时 2.94 秒，8 次均返回已记录，未重复新增。目录只读且没有父锁时拒绝并保持零变化。另做了两次独立盲接、一次最终包原流程回放和月报回查。具体执行界面和决策主体见上文。
- 最终 Python 3.10.10 独立源码副本执行 `pytest tests experiments/frontier`，1,970 项通过，零跳过、零排除，439.25 秒。含 38 项仅监听回环的新建 PostgreSQL 16.15 和 Neo4j Community 5.26.31 服务测试。两实例已关闭，端口无监听。独立核对 `validation_run.read_report` 的测试清单、逐项结果及当前源码摘要。
- 验证标识 `b5d8c9b7f17e44db97b3b055710247f6`。源码及夹具 SHA-256 `5fd3d86f28806c3e08ca711aa1a431a3c43a1ed46ff451cd951bebc8dfcdbfe8`。报告 SHA-256 `2c68bf06f9aa8a31916e9c8543a762d88b67dc592956a39dd633078c51d5af3b`。

## 收口 2026-12-22T18:11:16+08:00
- 摘要：阶段 3 完成六名子 Agent 隔离试用，修复跨端误写、中断依据漏验、父链竞态及大项目重试超时。真实 DeepSeek 模型自主交接仍待验。
- 测试：全量 1970 项通过，零跳过，含 38 项真实服务测试。Python 3.8 定向 102 项通过。故障 38 个场景通过，23 个错误目标及权限样例全部拒绝且零变化。
- 工作区差异快照（非本轮归属）：.agent-workflow/15-modules/agent-workflow-skill.md, .agent-workflow/30-records/current-status.md, .agent-workflow/30-records/decision-log.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/.state.json, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/current-status.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/validation-log.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/use-mode.md, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/finalize\_transaction.py, agent-workflow/scripts/resume\_context.py, agent-workflow/scripts/task\_context.py, docs/compatibility.md, experiments/frontier/activity\_closeout.py, experiments/frontier/build\_release.py, experiments/frontier/light\_cli.py, experiments/frontier/node\_workflow.py, experiments/frontier/skill/SKILL.md, tests/test\_resume\_context.py, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-a/progress/finalize-466575c88dde26dc.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/, experiments/frontier/handoff.py, experiments/frontier/skill/references/handoff-mode.md, experiments/frontier/test\_handoff.py, experiments/frontier/test\_handoff\_journey.py

## 2026-12-22 实际模型与说明复验

- [七次真实 DSH 会话与双向复验](progress/003-实际模型双向交接.md)。第一轮四次，共 126 个工具结果，含 4 次读取失败及 1 次命令参数错误，具体原因和恢复过程见进展。书展中断后续办任务保留原进展，仅更新状态并移除回执。说明调整后 3 次共 88 个工具结果，未见工具失败或命令错误退出。撤权前后两次分别核对 24 个文件均无变化。
- `fd82bf9` 干净源码构建的组合包内容摘要与前次全量试验一致。第一轮定向运行 `test_handoff.py`、`test_handoff_journey.py`、`test_recoverable_closeout.py` 和 `test_resume_context.py`，102 项通过。隔离 HOME 起初找不到 pytest，补充本机已安装的依赖路径后运行。
- 更新说明后用 `build_release.py build --output <临时目录>` 重新构建。新旧运行文件仅 `references/use-mode.md` 有差异，另更新构建元数据和清单。99 文件包内校验及基础包、组合包 `quick_validate.py` 均通过。内容摘要 `6770c319cf49ae42742c7f779ca01f7a009372d541f23cb88be82a79d901cdfc`，清单 SHA-256 `a4209f62a6acb1bd2894c4fa1b02367a0ff7eef0e729a6257d54045cdb3a1e82`。实验包仍沿用 1.4.0 元数据，未发布。
- 在独立副本运行 `python3.10 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -p experiments.frontier.validation_run --validation-report <临时报告> --tb=short -rs`。1,970 项通过，零跳过、零排除，338.18 秒。含 38 项使用临时 PostgreSQL 16.15 与 Neo4j 5.26.31 的测试。两实例仅监听回环地址，已关停并核实端口无监听。已用 `validation_run.read_report` 对照当前源码、夹具及逐项结果。
- 运行标识 `a33880fb421245ff9304c6bff813773e`。源码与夹具 SHA-256 `9fc4ba6de8b18c84c3a92f3304ca406e5846323bf65edb3f1642f0104f93f026`。报告 SHA-256 `272aeb6a7fedc2294aba362a9d440ad4320956ab989d95642413ebc553f202e1`。

## 收口 2026-12-22T18:57:29+08:00
- 摘要：阶段 3 试用 B 完成。Codex 与使用桌面默认模型配置的 DSH 在手动接入下通过 L2 双向交接。已澄清客户端与模型边界，改进接手说明。
- 测试：共运行 7 个 DSH 实际模型会话。末轮标准模板 3 个会话共 88 次工具调用通过。撤权回读零写入，中断续办未重记。新包 99 文件校验通过，全量 1970 项通过，零跳过、零排除。
- 工作区差异快照（非本轮归属）：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/decision-log.md, .agent-workflow/30-records/progress-log.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/.state.json, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/current-status.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/validation-log.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/work-item.md, agent-workflow/references/use-mode.md, docs/compatibility.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/progress/003-实际模型双向交接.md

## 2026-12-22 多模型补充验收

- [多模型对照与连续交接](progress/004-多模型对照与连续交接.md)记录 24 次 DSH 实际会话。20 次沿用包内容摘要 `6770c319cf49ae42742c7f779ca01f7a009372d541f23cb88be82a79d901cdfc`，另外 4 次复测使用 `201acfc8acb03229253c4d0e9543651c6f8fe6ba9b690b54b7f604d46098210a`。两次校验均为 99 文件。实际 DSH 默认配置及认证文件大小和修改时间未变。
- 基础与组合入口 `quick_validate.py`、相关脚本编译通过。Python 3.10 隔离 HOME 首次找不到用户安装的 pytest，使用项目自带隔离夹具后执行 `python3.10 -B -m pytest tests experiments/frontier/test_{handoff,handoff_journey,release_package,activity_closeout,recoverable_closeout,legacy_closeout_replay}.py -q -p no:cacheprovider --tb=short -rs`，1,027 项通过，181.28 秒。与上轮全量不累加。未复跑其余实验和数据库套件。

## 收口 2026-12-22T20:49:28+08:00
- 摘要：阶段 3 补验完成。四个 DSH 模型通过同题业务核对和连续交接。修订临时文件权限与交接摘要说明，定向复测通过，宿主路径隔离仍需独立保障。
- 测试：24 次实际会话含修订后 4 次复测。独立复核练习项目 9 项测试、40,320 种排列与 4 条活动。仓库基础和相关实验套件 1,027 项通过。详见进展 004。
- 工作区差异快照（非本轮归属）：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/decision-log.md, .agent-workflow/30-records/progress-log.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/.state.json, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/current-status.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/validation-log.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/work-item.md, agent-workflow/SKILL.md, agent-workflow/assets/templates/work-item/progress/README.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/record-mode.md, agent-workflow/references/use-mode.md, agent-workflow/scripts/artifact\_policy.py, docs/compatibility.md, experiments/frontier/skill/SKILL.md, experiments/frontier/skill/references/handoff-mode.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/progress/003-实际模型双向交接.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/progress/004-多模型对照与连续交接.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/progress/finalize-a2a8a19a36e3a161.md, .agent-workflow/30-records/work-items/W-20261222-2-0-0-trial-b/risk-log.md
