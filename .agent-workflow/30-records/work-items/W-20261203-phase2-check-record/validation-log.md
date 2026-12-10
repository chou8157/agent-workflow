# 验证记录

## 2026-12-03 开工前核查

- Git：分支为 `fix-phase1-capability-init-20261202`，HEAD 为 `8ff643c`，开始时工作区干净；未创建/切换分支，未改产品实现。
- 安装版 `check_workflow.py --require-work-items --json` 返回 `ok=true`、`issues=[]`。
- GitHub Actions：本轮重新读取 run `47032988319`，绑定当前 HEAD，仍为 attempt 1/completed/cancelled；两个 Ubuntu job 的回归步骤均 failure，macOS job cancelled，包构建未执行。详见 [CI 预检证据（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)。
- 本机未安装 gh，GH_TOKEN/GITHUB_TOKEN 未配置；前轮已经验证公开日志 API 为 403、网页要求登录。本轮未重复读取受限日志，已请求用户提供失败摘要或已下载日志的本地路径。不能推断失败是本阶段代码、既有缺陷或环境问题。

## 2026-12-03 2A 修复前独立复核

- 环境：本机 Python 3.8.3，`python3 -B`，导入当前开发分支源码；全部操作发生在自动清理的临时样例，无实际用户项目写入。
- 正常对照共 4 组：minimum、standard、advanced 的严格检查；合法任务的状态读取和严格检查。均无 Issue，前后路径、内容和文件 mtime 快照一致。
- O04：minimum 删除 `30-records/work-items/README.md` 后，checker 声明可修；执行直接 API `fix_low_risk` 后入口仍缺失，新增 17 个路径（目录与文件合计），已存在路径保持。与第一阶段记录的缺陷现象一致。
- O07：分别设置 updated_at=not-a-date、parent=12、title 为空、created_at=[]；checker 均无 Issue，task_context.read_state 均拒绝。每次检查/读取前后快照一致。
- 可支持结论：2A 的 O04/O07 在第一阶段最终提交上仍真实存在，已列正常入口可用；不能解释 CI 失败，也不表示第二阶段修复已经完成。本次未新增正式 pytest 回归，未执行第二阶段全量、独立包或远端验收。
- 证据：[基线复核（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)，包含源码哈希、能力清单、真实新增路径和错误信息。

## 2026-12-03 2A 独立验收

- 测试位于 tests/test_check_workflow.py，共 61 例；同一用例在 HEAD 8ff643c 的隔离归档副本上为 42 failed、19 passed。失败包含缺陷回归和方案明确的新增契约，不能全部称作旧 Bug；正常读取、合法日期、迁移主链等对照通过。原始日志见 `progress/2a-baseline.log`（历史文件，已清理）。
- 测试编写时曾遗漏 planned→in_progress 的前置转换，最初 6 例在样例准备阶段失败，不计为缺陷证据；修正后在未修复 HEAD 副本重新执行，日志中均命中实际断言。
- 当前候选执行 tests/test_check_workflow.py、test_task_context.py、test_versioned_upgrade.py、test_capability_context.py：389 passed（Python 3.8.3），见 `progress/2a-regression.log`（历史文件，已清理）。旧测试中“缺清单时 fix 初始化”按定稿的新兼容契约改为零写入。
- 独立 CLI 重建 O04：minimum 删除任务入口后执行 fix+strict，只新增 .agent-workflow/30-records/work-items/README.md，全部既有文件字节保持，复查 ok=true。
- 证明：检查和补缺共享路径/类型/动作；精确能力范围、健康/重复调用不写；中性状态骨架、不沿链接/类型冲突写入；checker 与权威读取一致；已启用任务缺状态提醒，原迁移/合法历史主链保持。
- 不证明：补回真实丢失事实、任意旧文案都可迁移、多写者或断电原子性、远端 CI 已恢复。2A 完成后进入 2B，阶段整体验收尚未执行。

## 2026-12-03 2B 定向与独立验证

- tests/test_finalize_context.py 与 test_light_report.py 新增场景在未修改的 HEAD 8ff643c 副本执行：21 failed、14 passed，原始日志见 `progress/2b-baseline.log`（历史文件，已清理）。包含 O23 路径回归、报告 self 呈现问题与可选 scope 新参数契约；旧版普通 marker 识别可用，部分失败仅来自 Git index mtime 的只读约束，不能声称旧版本来不能去重。
- 开发过程中修正两项测试前提：聚合原始证据包含每次读取时刻，正常对照改为稳定业务事实/覆盖比较；light_cli 的 subtree 报告要求显式日期窗口，包内用例补齐日期。均不是产品缺陷，不计入先红后绿证据。
- 定向集合曾为 97 passed、1 failed（上述包测试缺日期参数）；补齐参数后包主链和模板资源补充用例为 3 passed。最终完整集合另列。
- 独立调用旧版真实 finalize CLI 生成 ordinary/unicode/rename 三类 marker，再用新版重放同摘要：全部 recorded=false、已有文件哈希保持；新摘要全部 recorded=true。见 `progress/2b-independent-cases.json`（历史文件，已清理）。
- R06-01：工作流文件纳入 Git 的隔离仓库，旧版和候选双次 finalize 都为 true/true，既有重复问题仍存在；本轮未改变工作归属或重试协议，不承诺全局幂等。
- O27 正常 self 未接入、已接入有子节点、关系库损坏均不调用 registry_factory；两个 renderer 的原始 result 保持，真实版本 0 不丢失，缺失显示未提供。全量及日期窗口均覆盖。

## 2026-12-03 阶段最终结果

| 验证 | 实际结果 | 证据 |
| --- | --- | --- |
| 基础集合 tests | 433 passed，45.05 秒 | `progress/base-suite.log`（历史文件，已清理） |
| Python 3.8.3 完整集合 | 1040 passed、38 skipped，237.60 秒 | `progress/full-py38.log`（历史文件，已清理） |
| Python 3.12.1 完整集合 | 1040 passed、38 skipped、1587 warnings，137.11 秒 | `progress/full-py312.log`（历史文件，已清理） |
| 独立组合包主链 | 包内 check→fix→task→finalize→record→self/subtree 通过；仓库外 cwd、无 PYTHONPATH、包文件哈希不变 | test_release_package.py，包含在两套完整集合内 |
| 候选构建与完整性 | 87 文件，包内 CLI verify 退出 0 / verified；未提交候选 | `progress/candidate-package.json`（历史文件，已清理） |
| 编译与帮助 | Python 3.8 编译 6 个相关脚本通过，缓存临时存放；check/finalize/light_report 帮助通过 | 本轮真实命令；`acceptance-evidence.json`（历史文件，已清理） |

- 全量命令：`<解释器> -B -m pytest tests experiments/frontier -q -rs -p no:cacheprovider --tb=short`，设置 PYTHONDONTWRITEBYTECODE=1。
- Python 3.12 系统环境缺 pytest，初次调用未开始测试；随后使用第一阶段已有临时 py312 环境（Python 3.12.1 / pytest 8.4.2）执行上表结果，未向系统环境安装依赖。Python 3.8.3 / pytest 8.3.5。
- 本机 macOS 结果不代表 Ubuntu 或 CI macOS runner 结果。38 项跳过为服务环境及 PostgreSQL/Neo4j 专用环境缺失；3.12 警告来自已有构建 ast.Str/tarfile 弃用提示，本轮未改对应实现。
- 相对第一阶段全量新增 94 个用例：checker 63、finalize 14、报告 16、组合包 1。是用例数差异，不是独立缺陷数或覆盖率。未采集行/分支覆盖率。

## 定稿矩阵与证明边界

| 方案 | 实际覆盖 | 不证明 |
| --- | --- | --- |
| T201 | minimum 缺入口/版本，standard 缺 delivery，advanced 缺 audit；API/CLI 真实补写与复查 | 深检所有模块内部文件 |
| T202 | 三 profile、API 精确能力及 empty enabled；独立新增路径集合，清单原字节保持 | 支持任意未知能力协议 |
| T203 | 已完成任务、自定义证据、现有文件和相邻资料哈希保持；健康/重复操作及 Git 查询比 mtime | 多写者、断电、多文件事务保证 |
| T204 | 四个中性 YAML 字段均待补充；已有状态不改、strict 通过 | 丢失业务进展已恢复 |
| T205 | 类型冲突、链接祖先/悬空链接、缺模板/模板类型错误、旧/未知/缺版本/无清单；副本走已有升级链 | 中途 I/O 自动回滚、所有历史目录可自动恢复 |
| T206 | 第一阶段清单保护与 enable/upgrade 相关回归重跑 | 配置格式或依赖规则已扩展 |
| T207 | 7 类字段值、JSON 根类型/坏 JSON/编码、权威读取错误；合法 null/未知历史日期/时区/扩展字段 | 业务状态或父子关系本身真实 |
| T208 | 有无清单、启用/未启用、README 有无、default/strict/API/CLI；混合缺口仅补结构、缺状态仍警告 | 任务已迁移、任意旧文案都可迁移 |
| T209 | planned/completed/blocked 旧正文预检→副本迁移→check→show/set-status；原冲突/缺理由回归重跑 | 可以猜未知日期或任意旧文字 |
| T210 | 真实 Git 中文、首尾空格、换行、引号、字面箭头、反引号/反斜杠、rename/copy、删除、未跟踪目录，quotePath true/false | Windows/非 UTF-8 字节名兼容；文件属于本轮工作 |
| T211 | 普通指纹固定 e9115df76fa5f6f7；旧 CLI 普通/中文/rename marker 重放不多记，新摘要/测试/路径仍可记 | 全局幂等；R06-01 双次 true/true 仍存在，查询假设稳定单写者 |
| T212 | self 未接入/有子项目/坏关系库不访问 registry_factory；subtree 真版本/0/缺失；日期与非日期 renderer、原结果只读 | O17 报告输出保护已实现 |
| T213 | 独立组合包主链、self/subtree、真实 Git 中文收口，源码外 cwd、无 PYTHONPATH、verify 前后哈希一致 | 实际安装或正式发布已更新 |
| T214 | 基础和两套完整集合、编译、CLI help；文档/工作流检查随收口执行 | 未重跑的远端矩阵、跳过专用环境通过 |

本地第二阶段实现与验收通过。CI 既有试跑路径/macOS runner、R06-01/R06-02、第三阶段保护仍单独列项，不能据此宣布全平台发布完成或所有真实项目兼容。原始失败、样例前提修正与最终通过分别保留，详见 progress/003-phase2-acceptance.md。

## 收口 2026-12-03T13:24:02+08:00
- 摘要：第二阶段 O04/O07/O23/O27/A03 完成本地实施与验收；保留远端 CI、专用环境与后移问题边界
- 测试：基础 433 passed；Python 3.8.3 和 3.12.1 全量各 1040 passed、38 skipped；87 文件组合候选包 verified
- 变更文件：.agent-workflow/10-project/architecture.md, .agent-workflow/30-records/current-status.md, agent-workflow/SKILL.md, agent-workflow/references/check-mode.md, agent-workflow/references/finalize-mode.md, agent-workflow/scripts/check_workflow.py, agent-workflow/scripts/finalize_context.py, docs/plans/1.2.0-phase-2-check-and-record-plan.md, experiments/frontier/light_report.py, experiments/frontier/mvp_light.py, experiments/frontier/test_light_cli.py, experiments/frontier/test_light_report.py, experiments/frontier/test_release_package.py, tests/test_capability_context.py, tests/test_finalize_context.py, .agent-workflow/30-records/work-items/W-20261203-phase2-check-record/, tests/test_check_workflow.py

## 收口 2026-12-03T14:18:54+08:00
- 摘要：第二阶段实现已提交 6f0b4d7，验收证据与工作流资料完成归档核查；未推送，CI 缺口保留
- 测试：本轮核对实现提交与已审查快照一致，4 个运行文件与 7 份原始日志哈希一致; 原有 11 个工作项的 159 个受管文件不变，仅开发分支引用变化; 安装版与候选版严格工作流检查均 ok=true；29 条本地链接有效；git diff --check 通过；未重跑全量测试
- 变更文件：.agent-workflow/10-project/architecture.md, .agent-workflow/30-records/current-status.md, docs/plans/1.2.0-phase-2-check-and-record-plan.md, .agent-workflow/30-records/work-items/W-20261203-phase2-check-record/

## checkpoint 暂存检查补充（2026-12-03）

- 暂存 31 个文档及证据文件后，全量 git diff --cached --check 检出 3 份原始 pytest 日志共 35 处行尾空格。日志按原样保留，原验收哈希不变；排除这三个精确日志路径后其余暂存文件检查通过。此为原始日志格式提示，不是新增产品测试失败。
- 两条活动记录的行范围证据哈希有效；原有 11 个工作项和历史验收原始文件保持。

## 原始产物治理说明

2026-12-10 按用户授权清理本工作项 14 个原始输出/临时产物。以上命令、结论、验收边界与阶段 Markdown 继续保留；原始文件名明确标为历史，原文件链接改为摘要说明。此处不再提供原日志逐字节复核，也不表示重新执行过历史测试。

历史变更清单和命令中的路径只说明当时发生的操作；正文中“已归档”等措辞为当时状态。清理明细、备份与历史映射见 [PF-003 治理工作项](../W-20261210-progress-artifact-governance/README.md)。
