# 验证记录

日期：2026-12-11。范围仅 BUG-03、BUG-04、BUG-08；以下均为实际执行，不沿用前一工作项结果。

当前结论：最终包独立场景验收通过；完整回归 1488 passed / 38 skipped，双解释器定向各 302 passed；后续开发分支 `60cb2d2` 的远端三环境 CI 成功。下方首轮记录保留历史，不能代替后补的无空格 ID 验收；最终结果见本文末尾、[独立场景验收](progress/003-独立场景验收.md)及[开发分支推送](progress/005-开发分支推送.md)。

## 缺陷复现与修复后结果

| 项目 | 修复前实际结果 | 修复后与兼容性对照 |
| --- | --- | --- |
| BUG-03 | “可能的风险已消除”与 SW-203 被生成器误拒；W-alpha-1 生成未拒绝 | 正常文字生成、批准、发布和检查通过；W-alpha-1 与 W-20261201-x 生成/检查均拒绝 |
| BUG-04 | draft 直发未拒绝；真实 approve 后 publish 覆盖 approved_at | draft 及其他非 approved 状态发布拒绝且零写入；批准后发布成功，审批时间保留 |
| BUG-08 | 根别名导致 check 丢失缺文件/旧状态诊断；structure_plan/fix 被根链接误阻断 | 根别名 API/CLI 保留诊断，计划与补缺成功；根以下链接/类型冲突仍阻断且零写入 |

- 最初混合回归修正日期式 ID 的文案断言后，修复前为 5 failed / 1 passed；失败对应两项误拒、W-alpha 漏拦、draft 直发及根别名误报。W-20261201-x 原本就拒绝，作为兼容性对照，不计为新增缺陷。
- #4 时间戳回归在修复前与 draft 回归共 2 failed；修复后同组 2 passed。
- #8 扩展到三类 API 入口及真实根/别名下的内部冲突：修复前 7 failed / 4 passed，直接真实根的冲突保护原本即通过。
- 存量 published 测试独立构造合法内容哈希，避免哈希错误掩盖禁词问题；存量 token 示例仍不触发新增敏感检查，生成/发布侧敏感拦截继续有效。
- phase3 夹具先 approve 再构造损坏、硬链接或目标冲突，确保旧保护用例不会仅因新审批门禁提前失败而虚假通过。

## 自动测试与静态检查

| 命令/环境 | 结果 | 证明范围 |
| --- | --- | --- |
| Python 3.8.3：`python3 -B -m pytest tests/test_delivery_context.py tests/test_check_workflow.py -q --tb=short` | 279 passed，11.51s | 三项缺陷、既有交付生命周期及检查/补缺回归 |
| Python 3.10.10：`python3.10 -B -m pytest tests/test_delivery_context.py tests/test_check_workflow.py -q -p no:cacheprovider --tb=short` | 279 passed，7.81s | 同一行为在另一解释器实际运行 |
| Python 3.8.3：`python3 -B -m pytest tests experiments/frontier -q -rs -p no:cacheprovider --tb=short` | 1465 passed / 38 skipped，338.35s | 基础脚本与 frontier 完整本地回归 |
| `python3 -m py_compile agent-workflow/scripts/check_workflow.py agent-workflow/scripts/delivery_context.py agent-workflow/scripts/scaffold_workflow.py agent-workflow/scripts/task_context.py` | 通过 | Python 3.8 编译兼容 |
| `python3.10 -B /Users/yizhoucp/.codex/skills/.system/skill-creator/scripts/quick_validate.py agent-workflow` | Skill is valid | 基础 skill 结构 |
| `python3 -B agent-workflow/scripts/check_workflow.py . --require-work-items --json` | ok=true，issues=[] | 当前项目工作流结构与字段 |
| `git diff --check` | 通过 | 差异空白检查 |

38 个跳过项：服务环境 2 项；PostgreSQL 与 Neo4j 专用环境各 18 项。跳过不计为通过。本轮没有运行远端三环境 CI、Python 3.10 全量回归或覆盖率采集。

## 独立组合包验证

临时目录：`/private/tmp/agent-workflow-bugs-45Kutn/`；不作为后续接手的必需资料，不将原始输出纳入 progress。

实际命令：

```sh
python3 -B experiments/frontier/build_release.py build --output /private/tmp/agent-workflow-bugs-45Kutn/package
python3 -B /private/tmp/agent-workflow-bugs-45Kutn/package/scripts/release_package.py verify /private/tmp/agent-workflow-bugs-45Kutn/package
python3 -B /private/tmp/agent-workflow-bugs-45Kutn/package_smoke.py /private/tmp/agent-workflow-bugs-45Kutn/package /private/tmp/agent-workflow-bugs-45Kutn/smoke-projects
python3.10 -B /Users/yizhoucp/.codex/skills/.system/skill-creator/scripts/quick_validate.py /private/tmp/agent-workflow-bugs-45Kutn/package
```

- 组合包为 92 文件、产品版本 1.3.0、模板 v7；构建来源 HEAD 为 `76f5a52f8c6201af5b0e504ff1e35ba42ab5d02d` 加本轮未提交改动，`dirty=true`。这是临时验证包，不是正式发布。
- 从仓库外 cwd 运行，子进程移除仓库 PYTHONPATH；API 导入位置断言为组合包 scripts。
- 包外实测：普通内容生成；draft 直发拒绝且零写入；approve → publish → check；真实审批时间保留；内部 ID/敏感内容生成拒绝；根别名 check/plan/fix/CLI；根以下符号链接阻断且项目/外部资料零改写。
- 包在运行前、运行后均通过 92 文件完整性校验；组合 skill 结构通过。

## 验证边界

- 保留 API/CLI 签名、返回形状、退出码及原有多文件写入协议；没有声称具备事务原子性。
- #3 未收紧检查侧 SENSITIVE；普通文字放行不替代人工确认内容。
- #4 只补审批状态门禁与时间来源；批准不与正文哈希绑定，不证明存在真实人工审核，不修直接编辑已批准正文的问题。
- #8 只解除项目根别名误报，真实不安全路径的阻断与诊断短路保持。
- #9、#5+#6、#7a/#7b、#10a/#10b 未实施；#5+#6 建议下一独立工作项优先安排，不等于已立项。
- 未修改外部项目原件，未提交、推送、合并、安装或发布。

## 收口复核

- 通过当前安装版脚本将工作项设为 completed，并完成一次 finalize；本地活动为 `activity-f01954abd461a6e6c934b394`，证据引用 `progress/002-本地修复与验证.md` 第 7–10 行。
- 收口后再次执行源码工作流严格检查，ok=true / issues=[]；`git diff --check` 通过。对本轮修改/新增 Markdown 的 63 个相对链接逐一核对，均存在；机器状态 completed，活动记录 1 条。
- 最终 Git 状态仅包含本轮两份脚本、两份测试、使用说明/兼容文档和工作流记录；未改动索引，未生成本轮 commit。


## 收口 2026-12-11T14:15:22+08:00
- 摘要：完成 BUG-03、BUG-04、BUG-08 本地修复与验证；普通规则统一、发布须先批准、根别名 API 一致；未提交、推送、合并、安装或发布。
- 测试：Python 3.8.3 完整回归：1465 passed / 38 skipped；命令与边界见 validation-log.md; Python 3.8.3 / 3.10.10 定向回归各 279 passed；独立 92 文件组合包场景、完整性、skill 结构、编译和工作流检查通过
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/fix-backlog/BUG-03-forbidden-words-mismatch.md, .agent-workflow/30-records/fix-backlog/BUG-04-publish-gate-missing.md, .agent-workflow/30-records/fix-backlog/BUG-08-symlink-root-inconsistency.md, .agent-workflow/30-records/fix-backlog/README.md, agent-workflow/references/delivery-mode.md, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/delivery\_context.py, docs/compatibility.md, tests/test\_check\_workflow.py, tests/test\_delivery\_context.py, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/


## 补充独立验收与最终回归（2026-12-11）

用户要求增加真实实验与独立场景验收后，工作项重新进入 in_progress；三个子 Agent 分别检查 #3、#4、#8，主 Agent 负责临时安装/更新/回退及交叉复核。详细场景、包身份、失败原因和边界见 [验收报告](progress/003-独立场景验收.md)。

### 首轮失败与修复

- 首轮内容验收 73 条记录中 21 条不符合预期，归于同一个 Unicode 单词边界问题：中文紧邻日期式 ID 在旧生成器会拒绝，首轮候选却能全链发布。其他两组在首轮范围内通过。
- 新增回归在未修正的首轮实现上实际得到 18 failed / 20 passed / 193 deselected；共享正则增加 re.ASCII 后，同组并入定向测试全部转绿。没有通过修改验收断言掩盖产品失败。
- 三份内容实验脚本只替换候选路径，在 Python 3.8.3/3.10.10 复验；主 Agent 已逐文件确认其他脚本内容不变。首轮证据和候选包均保留。

### 最终源码检查

| 实际命令或检查 | 结果 |
| --- | --- |
| Python 3.8.3：`python3 -B -m pytest tests/test_delivery_context.py tests/test_check_workflow.py -q -p no:cacheprovider --tb=short` | 302 passed，13.96s |
| Python 3.10.10：相同定向命令 | 302 passed，7.66s |
| Python 3.8.3：`python3 -B -m pytest tests experiments/frontier -q -rs -p no:cacheprovider --tb=short` | 1488 passed / 38 skipped，357.70s |
| Python 3.8 编译四个基础脚本，pycache 指向系统临时目录 | 通过 |
| 基础 skill 与最终组合包 `quick_validate.py` | 均 Skill is valid |
| 最终组合包 `release_package.py verify` | 92 文件 verified，运行前后内容一致 |

完整回归原始输出为系统临时目录中的 `full-regression-v2.log`。38 个跳过项仍为服务环境 2 项、PostgreSQL 与 Neo4j 各 18 项；这些是服务存储集成测试，不计为通过。本次三个修复点的独立实验没有环境跳过。没有运行远端 CI、Python 3.10 全量回归或覆盖率采集。

### 最终包真实实验

| 范围 | Python 3.8.3 | Python 3.10.10 |
| --- | --- | --- |
| #3 内容 | 71 条候选检查通过 + 2 条旧版对照符合预期；232 CLI | 同左 |
| #4 审批 | 8 组验收通过 + 1 组边界观察符合预期；68 CLI | 同左 |
| #8 路径 | 17 组场景通过；39 CLI | 同左 |
| 临时安装/更新/回退 | 10 组通过；43 CLI | 同左 |

每组另含文件、元数据、哈希或 API 断言；不把命令数量等同于独立场景数量。内容/审批/路径三个 Agent 均复验最终包，结论没有借用旧候选。主 Agent 核查关键原始 JSON、真实审批时间与正文文件，以及脚本未改断言的对照。

安装实验使用临时 skills-root，基线包括正式 1.3.0 复制件与本地 v1.2.0 标签导出构建包；真实安装只读。实测同版本不同内容被拒绝，1.2.0 → 候选 1.3.0 更新及回退成功、历史项目保留、重复执行幂等。首次实验脚本误把包错误退出码设为 1，依既有 CLI 契约更正为 2 后在新目录重跑；不是产品缺陷，也不计为缺陷修复证据。

审批正文绑定、元数据防篡改、#9 故障补偿、#5+#6 项目恢复、跨平台/真实断电等未获此验收保证。当前候选仍是未发布的 1.3.0 内容；正式安装前须准备新版本并验收最终发行资产，不强制覆盖同版本不同内容。

## 收口 2026-12-11T14:39:24+08:00
- 摘要：完成 BUG-03/04/08 最终包独立场景验收；修复中文紧邻 ID 漏检，双解释器内容、审批、路径及临时安装更新回退通过；未提交或修改真实安装发布。
- 测试：最终源码 Python 3.8.3 全量 1488 passed / 38 skipped，Python 3.8.3 与 3.10.10 定向各 302 passed。; 三个独立 Agent 已复验同一最终 92 文件包；主 Agent 双解释器各 10 组临时安装更新回退通过；证据与未证明边界见 progress/003-独立场景验收.md。
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/fix-backlog/BUG-03-forbidden-words-mismatch.md, .agent-workflow/30-records/fix-backlog/BUG-04-publish-gate-missing.md, .agent-workflow/30-records/fix-backlog/BUG-08-symlink-root-inconsistency.md, .agent-workflow/30-records/fix-backlog/README.md, agent-workflow/references/delivery-mode.md, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/delivery\_context.py, docs/compatibility.md, tests/test\_check\_workflow.py, tests/test\_delivery\_context.py, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/


### 补充验收收口复核

- 使用当前安装版 task_context 将工作项设为 completed，再运行 finalize；新增活动 `activity-9a8d5d16e0db4d17919f22eb`，证据为 `progress/003-独立场景验收.md` 第 7–10 行。首轮活动及其证据保留。
- 收口后源码工作流严格检查 `ok=true / issues=[]`，`git diff --check` 通过；本轮涉及的 20 份 Markdown、73 个相对链接核对无断链。
- 权威状态 completed，活动 2 条。Git 改动路径仍限于本工作项、两份产品脚本、两份测试、说明文档及公共看板/状态；未生成本轮提交或执行实际安装发布。


## Git checkpoint 核验（2026-12-11）

- 当前分支和基线、暂存前索引均已核对；25 个文件逐项白名单暂存，未混入其他工作项或临时原始产物。
- 提交前 `build_release.py build` 对最终候选返回 unchanged，92 文件 manifest 与验收包一致；源码工作流严格检查 `ok=true / issues=[]`。
- `git diff --cached --check` 初次发现两份新记录末尾空行，清理后通过；既有活动证据行保持。
- 实际生成修复提交 `982a20dd9cfa13f9cd89b3f45a21ac7dffd20e7a`；提交后工作树首次核对干净。本轮未修改产品代码或测试，未重新执行前轮测试；随后只补记 Git 状态和本地活动。
- 详细范围与交付边界见 [Git checkpoint](progress/004-Git-checkpoint.md)。

## 收口 2026-12-11T14:56:37+08:00
- 摘要：完成 BUG-03/04/08 本地 Git checkpoint，修复提交 982a20d；验收记录保持，未推送、合并、安装或发布。
- 测试：提交前重建最终候选返回 unchanged；92 文件 manifest 与已验收包一致，工作流严格检查及暂存差异检查通过。; 本轮产品代码与测试未变，复用此前 1488 passed / 38 skipped 及双解释器各 302 passed，不作为本轮重新执行。
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/README.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/code-state.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/current-status.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/validation-log.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/work-item.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/progress/004-Git-checkpoint.md
- 交接记录收口后严格检查通过；9 份记录改动的 45 个相对链接有效，3 条活动的引用行哈希核对一致，工作项保持 completed。新增活动为 `activity-f5c3d1bd8507adfea33268c1`。

## 开发分支远端验证（2026-12-11）

- `git ls-remote` 实时核对远端基点 `76f5a52`，祖先检查通过；正常快进推送后读回完整 SHA `60cb2d22df00f2d2775794f839c943bfab154294`，与当时本地 HEAD 一致。
- GitHub API 核验运行 `48738021613` 的 head_sha 为上述提交、status=completed、conclusion=success；三个 job 及其发行输入检查、完整回归、候选包构建核验与保存步骤均成功。
- 实际环境：Ubuntu 22.04 / Python 3.8、Ubuntu 24.04 / Python 3.12、macOS 15 / Python 3.12。证明当前推送内容通过配置的跨平台回归及组合构建，不代表专用服务环境或正式安装已经验收。
- 本轮未修改产品代码/测试，未重跑本地全量；远端响应未提供逐项测试数量，不将本地 1488/38 数量冒充远端统计。原始 JSON 仅保存在系统临时目录。
- 本次交接记录的后续文档提交会单独核对远端及 CI，详细事实与边界见 [开发分支推送](progress/005-开发分支推送.md)。

## 收口 2026-12-11T15:49:19+08:00
- 摘要：完成 BUG-03/04/08 开发分支推送，修复 982a20d 与记录 60cb2d2 已交付，60cb2d2 三环境 CI 成功；未合并、安装或发布。
- 测试：git ls-remote 读回远端 60cb2d22df00f2d2775794f839c943bfab154294，与当时本地 HEAD 一致；正常快进推送。; GitHub Actions 48738021613 对应 60cb2d2，三环境发行输入、完整回归、组合包构建与核验、产物保存全部 success；未重跑本地全量。
- 收口后源码工作流严格检查 ok=true / issues=[]，差异空白检查通过；本次 9 个记录路径的 50 个相对链接有效，4 条活动引用行哈希一致，状态保持 completed。新增活动 `activity-d190289005566218a5e12e43` 引用推送记录第 7–10 行。
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/README.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/code-state.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/current-status.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/validation-log.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/work-item.md, .agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/progress/005-开发分支推送.md
