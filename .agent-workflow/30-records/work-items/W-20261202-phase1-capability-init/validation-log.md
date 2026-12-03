# 第一阶段验证记录

日期：2026-12-02。分支 `fix-phase1-capability-init-20261202`，基点 e80b793，产品源码与方案基线 4b0373e 一致。产品版本仍为 1.2.0、结构 v6；以下为未提交候选的本地结果，不是正式发行或实际安装验收。

## 真实结果

原始输出统一位于 `/private/tmp/agent-workflow-phase1-dev-zu6t26pb`；关键基线与终态输出另存 `progress/evidence/`，不依赖临时探针才能接手。证据哈希及保护检查见 `progress/acceptance-evidence.json`。

| 验证 | 结果 | 证据文件 |
| --- | --- | --- |
| O01 读取先红后绿 | 14 failed、10 passed → 24 passed | a1-red.log、a1-green.log |
| O01/O06 入口与更新 | 63 failed、94 passed → 联合升级用例 203 passed | a2-red.log、a2-green.log |
| O11 与新增初始化契约 | 77 failed、173 passed → 联合集合 296 passed | b-red.log、b-green.log |
| 未修复源码正常对照 | 36 passed、290 deselected | baseline-normal.log |
| 未修复源码回归重放 | 193 failed、70 passed、64 deselected；排除标为新增契约的用例 | baseline-regressions.log、baseline-regressions.xml |
| 定向主链与升级 | 326 passed；之后补充的精确写集和 manifest-only 用例纳入基础/全量 | integration-green.log |
| Python 3.8.3 基础回归 | 356 passed，24.03 秒 | base-suite.log |
| Python 3.8.3 全量回归 | 946 passed、38 skipped，200.36 秒 | full-py38.log |
| Python 3.12.1 全量回归 | 946 passed、38 skipped、1563 warnings，130.18 秒 | full-py312.log |
| 独立组合包三 profile 主链 | 3 passed；仓库外 cwd、无仓库 PYTHONPATH，包自身未改写 | package-phase1-green.log |
| 候选构建及完整性 | 87 发行文件，verified；source=e80b793、dirty=true，结构 v6 | build.json、package-verify.json |
| 独立操作复现三项问题 | 旧版缺 enabled 为 KeyError/退出 1，新版受控退出 2 且零写入；standard+audit 七项能力齐全；profile/custom 保留 | independent-reproduction.json |
| 后移 O04 对照 | 旧版与候选一致：有效 minimum 缺工作项 README，fix 新增 17 个路径且该 README 仍缺失 | deferred-o04.json |

失败数是参数化用例数量，不是独立缺陷数。初始回归命中既有公开入口行为、提示与写入问题，没有以缺少新 helper 的导入失败充当复现。初始化零写入/扩展拒绝和可选快照参数是方案新增契约，另行标注。开发中纠正了两处测试写法：任务必须先 in_progress 再 completed；旧升级 CLI 配置冲突退出 1。这些不算产品缺陷，原状态机与退出码未改。

## 命令与环境

- 定向：`python3 -B -m pytest tests/test_capability_context.py tests/test_versioned_upgrade.py tests/test_unified_upgrade.py -q -p no:cacheprovider`。
- 基础：`python3 -B -m pytest tests -q -p no:cacheprovider`。
- 全量：`<解释器> -B -m pytest tests experiments/frontier -q -rs -p no:cacheprovider --tb=short`。
- 本机 macOS 15.0 arm64；Python 3.8.3/pytest 8.3.5，Python 3.12.1/pytest 8.4.2。3.12 测试依赖只安装在证据目录的 py312 临时虚拟环境。
- 3.12 警告来自未修改构建脚本的 ast.Str 和 tarfile 解包弃用提示；未夹带修复。38 项服务/PostgreSQL/Neo4j 用例因环境缺失跳过，不算通过。
- 五个脚本通过 Python 3.8 编译，缓存写临时目录；四个 CLI help、本次文档链接及 git diff --check 通过。模板结构未改。

## 方案矩阵与保护

- T01/T02/T07：14 类配置错误覆盖 read/list/enable/write/scaffold/check/fix/upgrade；拒绝发生在写前，未来 version 不降写；旧缺 version、空 enabled 保留。Issue/JSON 与退出码沿原契约。
- T03/T05/T06：四类配置写入者保留未拥有字段；读取/重复操作比内容、mtime、目录与链接身份；CLI 追加和 API 精确集合分别验证。
- T04：三个 profile × 九个能力，另含默认、重复和组合参数；能力集合及路径预期使用独立字面量。
- T08/T09/T10：任务、活动、正文、相邻资料保留；新增路径有独立白名单。无清单/v5/残缺/仅清单/空集合和缺依赖沿原升级政策，未知历史日期不补造。
- T11/T12/T13：独立组合包主链及异常配置、基础和全量均执行；两种本机解释器通过。Ubuntu 与远端 CI、真实项目未验，不声称完整发布矩阵通过。
- 实际安装 88 个文件、10 个历史工作项的 138 个文件哈希不变；全部既有分支引用不变。仅四个运行脚本修改，锁、事务、任务格式、依赖图、模板和 VERSION 保持。

## 已知限制

- **已解决（已测本地场景）：** O01/O06/O11；R06-04 的 profile 与 enabled 差异按已确认的标签语义验证。
- **仍存在：** O04 有效配置补缺缺陷，独立对照确认候选与基线一致，留第二阶段 2A。
- **未覆盖／后移：** O23 旧指纹兼容未验证；R06-01/R06-02 收口幂等与归属、O02 审批、O10 事务未专项验收，不能称修好。并发、断电、外部私有调用者和真实用户项目不在本轮证明范围。
- 普通重复初始化不再补缺，外部脚本须按用途改走 enable 或检查/升级。保留 overwrite 不代表允许自动用于项目升级。

## 覆盖与结论边界（2026-12-03 补充）

本节按用户要求，将已核对的测试覆盖及证据解释补入记录。验收执行日期仍为 2026-12-02；本次是文档补充，未重新运行产品测试，也未新增功能验收结论。以下判断以本记录的原始输出、测试断言和 [验收证据](progress/acceptance-evidence.json) 为依据。

### 通过数字应如何理解

- Python 3.8.3、3.12.1 各为 **946 passed、38 skipped**：已执行的用例全部通过，跳过的用例不算通过。
- 两个解释器运行同一套测试，不能相加成 1892 种不同场景。946 包括既有回归和参数化用例，不代表 946 个独立功能或已修复缺陷。
- 定向、基础、全量及独立包验证存在用例重叠，不能累加为独立覆盖数量。
- 未运行代码覆盖率统计，不能给出行覆盖率或分支覆盖率；通过数除以用例总数也不是代码覆盖率。
- Python 3.12.1 的 1563 条警告来自构建相关弃用提示，属于通过但有警告，不是无警告验收。

### 测了什么，以及能支持什么结论

| 测试内容 | 覆盖入口与场景 | 能支持的结论 |
| --- | --- | --- |
| 错误配置处理 | read/list/enable/write/scaffold/check/fix/upgrade；缺 enabled、根对象或字段类型错误、未知能力、坏 JSON/UTF-8、不支持的 version 等 14 类输入 | 已列错误受控拒绝，提示、退出码和 Issue/JSON 形状符合约定；拒绝前后文件、目录及链接状态不变 |
| 配置无损更新 | enable、直接 write_state、显式 overwrite、升级；profile、inferred_from、中文嵌套自定义字段、null、version 存在或缺省 | 各入口按约定保留非本次负责的字段；合法旧格式保持兼容，未来版本不降写；无变化的 enable/write 不重写清单 |
| 初始化能力组合 | 3 种 profile × 9 种能力，另含默认、重复、多能力组合；CLI 和 Python API 分别验证 | CLI 按预设追加能力及依赖；API 非空 capabilities 保持精确集合加依赖，None/空列表仍按 profile |
| 初始化边界 | 新目录、仅 AGENTS、空工作流目录、重复请求、扩展请求、旧目录/残留目录、文件类型冲突、根/清单链接及断链、shared 和显式 overwrite | 正常入口保持；已初始化的重复请求零写入，扩展请求引导 enable；已列冲突写前拒绝。仅有清单时返回已初始化，不代表结构完整 |
| 正常使用主链 | 三种 profile 的初始化→创建任务→记录样例活动→完成任务→enable→默认/严格检查→旧/统一升级计划 | 已列本地链路可衔接；已有正文、任务、activity_records 和相邻资料保持，新增路径受独立白名单约束 |
| 旧项目与升级兼容 | v5、无清单、缺 version、空 enabled、缺依赖、API 精确 delivery、残缺目录及仅清单 | 已列旧形态仍按既有升级政策处理；保留用户正文、元数据和未知历史日期，不以补造事实换取通过 |
| 独立组合包 | 仓库外 cwd、移除仓库 PYTHONPATH；三个 profile 主链和异常配置；87 个发行文件完整性校验 | 本地候选包可脱离源码仓库导入并运行已测链路；包内容完整，运行过程未改写包自身 |
| 其他既有模块回归 | tests 与 experiments/frontier 中实际执行的既有测试 | 既有测试覆盖的行为未发现退化；不等于所有模块都完成了全面专项验收 |

主要用例位于 [能力与初始化测试](../../../../tests/test_capability_context.py)、[版本升级测试](../../../../tests/test_versioned_upgrade.py)、[统一升级测试](../../../../tests/test_unified_upgrade.py)及[组合包测试](../../../../experiments/frontier/test_release_package.py)。

### 证据强度与正常对照

- **缺陷先红后绿：** 同一回归先在未修复源码触发原问题，修复后通过；最终在旧源码重放得到 193 failed、70 passed、64 deselected，排除了新增契约。这些数量表示测试场景，不是独立缺陷数。
- **正常对照：** 36 项正常用例在旧源码通过，再用于约束修复；重复初始化零写入、扩展拒绝等已批准行为变化单列为新增契约，不冒充旧版缺陷。
- **独立操作复现：** 除测试断言外，另用临时项目重建外部操作。缺 enabled 从 KeyError/退出 1 变为带路径和字段提示的受控退出 2；standard+audit 从丢失部分预设能力变为七项齐全；enable 保留 profile/custom。见 [独立复现证据](progress/evidence/independent-reproduction.json)。
- **验证实际副作用：** 不只断言返回成功，还比较文件内容、mtime、目录/链接状态及允许新增路径；能力集合和路径预期独立列出，不调用待测实现生成答案。

### 没证明什么，以及明确缺口

1. **环境缺口：** 38 项跳过中，36 项需要 PostgreSQL/Neo4j 专用环境，2 项服务环境未启用。Ubuntu、远端 CI 未验，本机 macOS 15.0 不等于 CI macOS 14 验收。跳过原因见 [Python 3.8 全量日志](progress/evidence/full-py38.log)和 [Python 3.12 全量日志](progress/evidence/full-py312.log)。
2. **真实使用缺口：** 测试操作临时项目或副本，未迁移真实用户项目，未将候选安装到实际 skill，未发布或进行生产验收；未验证真实 Agent/模型按自然语言使用 skill 的理解与操作效果。
3. **故障与并发缺口：** 写前预检不等于完整事务；没有证明初始化/enable 在中途 I/O 失败、并发写入、检查后路径被替换或断电恢复时均安全。全量中既有锁/故障测试不能扩大解释为这两个入口的完整事务保证。
4. **外部兼容缺口：** 未扫描所有外部私有调用者。原来依赖重复初始化补缺或扩能力的脚本须改用 enable 或检查/升级，这是已批准的行为变化；显式 overwrite 仍不能自动用作项目升级。
5. **覆盖深度缺口：** 没有代码覆盖率数据，没有全部输入组合穷举，也没有全面路径安全、全新性能或压力专项验收；已测场景不能外推为所有输入和规模均可靠。
6. **后移专题：** O23 旧指纹兼容未验证；R06-01/R06-02 收口幂等与归属、O02 审批、O10 多文件事务没有完成本阶段专项修复验收，第二、三阶段其他问题也未因此解决。

**O04 是明确仍存在的问题，而非仅未测试：** 有效 minimum 项目删除工作项 README 后执行 fix，旧版和候选都新增 17 个路径，却仍未补回该 README，见 [O04 对照证据](progress/evidence/deferred-o04.json)。该问题留第二阶段 2A；全量通过表示已执行测试的断言通过，不代表所有已知问题消失。

### 可采用的验收结论

第一阶段 O01/O06/O11 在已列本地场景中修复成立，正常对照和既有回归未发现退化，证据足以支持第一阶段本地验收及后续阶段安排。结论仅适用于本开发分支的未提交候选，不能据此宣称整个产品无缺陷、所有外部调用和环境均兼容、真实项目已验收，或可无条件发布；本次补记不启动后续阶段。

## Git checkpoint 核验（2026-12-03）

- 用户授权第一阶段本地 checkpoint，实现提交为 `f7f15c0352ae6e61aa09c1229956fbff127013f9`。前文“未提交候选”保留其验收时的历史语境；本节更新 Git 保存状态，不改变测试结论。
- 本次核对：12 个实现、测试及说明文件和 12 份原始证据均与 acceptance-evidence.json 中的 SHA-256 一致；实现提交的路径集合及内容与白名单一致。
- 提交前 git diff --check、实现暂存区 git diff --cached --check 均通过；安装版工作流严格检查返回 ok=true、issues=[]。
- 实现提交后核对：27 份此前带入资料内容未变、未进入提交；其他分支、标签及远程跟踪引用未变。完整核验清单见 [Git checkpoint 证据](progress/git-checkpoint-evidence.json)。
- 本次没有改动产品实现，未重新执行 pytest、构建或发行验收。既有测试结果仍来自 2026-12-02；checkpoint 不代表已推送、已合并、已安装或已发布，也不代表未提交的既有工作流资料已归档。
- 原始 baseline-regressions.xml 含 67 行尾随空白，为保留原始输出及已有哈希不作清理；记录暂存区的文本差异检查排除这一份原始 JUnit XML，其余文件照常检查。

## 工作流资料归档核验（2026-12-03）

- 按追加授权将本地 main 的升级提交承接到当前分支，合并点 `86d795a` 的双亲为 `43aeabc`、`4b0373e`。操作前备份、操作后恢复原 27 份资料，全部哈希一致；随后只更新本轮交付记录。
- 12 个产品相关文件和 12 份原始验收证据仍与 acceptance-evidence.json 一致；原有其他文件和分支/标签引用保护通过。四份规划正文与原哈希一致，产品实现没有新增修改。
- 安装版严格工作流检查 `ok=true`、`issues=[]`；13 份待归档 Markdown 的 94 处本地链接、代码围栏和折叠结构检查通过；`git diff --check` 通过。
- 本次没有重跑本地产品测试，远端推送和 CI 待实际结果。详细核验见 [归档核验清单](progress/workflow-git-delivery-evidence.json)；前文“未提交/未推送”等保留对应历史时点，不代表本轮追加授权后的最终状态。

## 远端 CI 核对（2026-12-03）

- 当前开发分支已推送，精确提交为 `557b602178352d351e3cb854457c9aec0492719e`；原 27 份资料全部受管，推送前工作区干净，远程 main 读回仍为 `e80b793`。Git 交付完成不等于远端验收通过。
- Actions run `47032062008` 已结束，整体 conclusion 为 cancelled。Ubuntu 22.04/Python 3.8、Ubuntu 24.04/Python 3.12 均通过发行输入检查，但回归步骤 failure/退出 1；构建、包核验和产物保存被跳过。
- macOS 14/Python 3.12 在执行测试前取消，平台诊断为 `The configuration 'macos-14-arm64-us-default' is not supported`。不能把取消、跳过或本机通过当作该环境通过。
- 公开日志下载 API 返回 403，网页要求登录，当前浏览器服务不可用。尚无具体失败用例、断言和数量，不能声称是产品回归或只是环境误差。原 2026-12-02 的本地结果仍有效，但不足以覆盖远端失败。
- 已保存 run、job、step 和平台 annotations，见 [远端 CI 证据](progress/remote-ci-evidence.json)。该证据只对应 `557b602`；本轮后续仅提交结果记录，再次触发的 CI 须按新提交单独核对。下一步先取得失败日志并核查，第二阶段仍未开始。
