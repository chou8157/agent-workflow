# 验证记录

## 2026-12-09：准备归档与分支隔离

- 工作流结构检查：`python3 -B agent-workflow/scripts/check_workflow.py . --require-work-items --json` 返回 `ok=true`、`issues=[]`。
- main 白名单：归档提交 `3e8f33d` 共 78 文件；不含 `experiments/frontier/global_registry.py` 和 `global_registry_cli.py`，没有修改既有运行模块。
- 远端验证：`git ls-remote --heads origin main` 读回 `3e8f33d41277c1c00e61aed60a9bea4c71bdd665`。
- 空白检查：旧 tracked 差异检查无诊断；完整暂存检查另发现 3 处 Markdown 硬换行空格，确认后保留，没有将该命令记为通过。
- 早期草稿探针失败：`sqlite3.OperationalError: Safety level may not be changed inside a transaction`；本次未继续执行草稿或修复代码。
- V01–V12：全部待实施后正式验证；归档、分支操作和历史原型结果均不替代验收。

## 2026-12-09：实际分支隔离核对

- main/a0c4569 推送及远端 SHA 读回一致；创建 `feat-global-registry-p1-20261209` 的基点相同。
- 暂时切回 main，工作树干净、两份全局模块草稿不存在；与原始基线 `686f788` 的既有产品目录及 VERSION 比较无差异。
- 返回实验分支后，两份草稿与隔离前 SHA-256 完全一致，且被 `46df242` 管理；本轮没有继续修改功能内容。
- 两份草稿的差异空白检查报告各一处末尾额外空行，随未验收 checkpoint 原样保留。
- 补充审查记录的暂存空白检查通过，安装版工作流检查 `ok=true`、`issues=[]`。正式验收仍未运行。
- main/a0c4569 的 GitHub Actions run `48245091824` 最终查询为 `completed/success`，关键字段保存于 `progress/main-preparation-ci.json`（历史文件，已清理）；实验分支未推送，没有对应远端 CI，P1 验收仍待执行。

## 2026-12-09：P1 实施与正式验收

### 阶段门禁

- 阶段 1 独立存储与 CLI：`python3 -B -m pytest experiments/frontier/test_global_registry.py experiments/frontier/test_global_registry_cli.py -q`，`32 passed`。覆盖 init/register/scan/reconcile/repair/unregister/relation/query/doctor/backup/restore/export、身份迁址、副本冲突、预算、并发、SIGKILL、墓碑和恢复。
- 阶段 2 接入：`python3 -B -m pytest tests/test_global_registry_integration.py tests/test_capability_context.py tests/test_check_workflow.py tests/test_unified_upgrade.py -q`，`358 passed`。覆盖 V01 默认关闭、V02 新建非阻断登记、V03 显式启用/统一升级补账/墓碑不复活。
- 阶段 3 完整包与副本：`python3 -B -m pytest experiments/frontier/test_release_package.py -q`，`22 passed`。覆盖组合包、临时安装、升级回滚和本仓库工作流副本闭环。
- 旧接口兼容：`python3 -B -m pytest experiments/frontier/test_sqlite_store.py experiments/frontier/test_node_workflow.py experiments/frontier/test_light_cli.py -q`，`173 passed, 2 skipped`。

### 全量矩阵

- Python 3.8.3：`python3 -B -m pytest tests experiments/frontier -q`，`1382 passed, 38 skipped`。
- Python 3.10.10：`python3.10 -B -m pytest tests experiments/frontier -q`，`1382 passed, 38 skipped`。
- 38 个跳过项来自既有 PostgreSQL/Neo4j 等服务环境，不是本次本地 file/SQLite 失败。
- Python 3.12 本机存在但未安装 pytest；Docker daemon 未运行，Linux/3.12 验证未执行，见对应 progress 文件。

### 其他检查

- `quick_validate.py agent-workflow`：`Skill is valid!`。
- `py_compile`：本次修改的脚本与 frontier 模块通过。
- `check_workflow.py . --require-work-items --json`：`ok=true`、`issues=[]`。
- `git diff --check`：通过。
- main 对照验证：三个 profile 的旧/新脚手架、能力启用、列表和检查入口，文件哈希、输出和退出码一致，中央登记簿未创建。

### 边界

- 功能只在实验分支实现，未提交、未推送、未安装同步、未发布、未迁移真实项目原件。
- P1 未覆盖真实断电、网络文件系统、跨设备同步、多用户服务和生产环境；旧独立 frontier 网络保持原样。
- 最终定向回归（包含全局、旧 SQLite、node/light CLI、三个接入点）：`python3 -B -m pytest ... -q`，`563 passed, 2 skipped`，见 `progress/final-targeted-python38.log`（历史文件，已清理）。
- 最后一次全量回归（包含代码调整后完整 `tests/` 与 `experiments/frontier/`）：`python3 -B -m pytest tests experiments/frontier -q`，`1384 passed, 38 skipped`，见 `progress/full-python38-final.log`（历史文件，已清理）。

## 2026-12-09：收尾前证据复核

- 复核对象为实验分支 `feat-global-registry-p1-20261209` / HEAD `1a4932a` 的未提交实现；本轮没有修改产品代码。
- 相对 main 核对受管差异和未跟踪产品文件：与冻结清单完全一致，共 25 文件，无超出或遗漏。按文件路径排序，对每个文件计算 SHA-256，再将 `路径:哈希` 以换行连接并计算 SHA-256，得到 `a5f5729feec6d663f00b8e40a92c8a6ce3dcfd6479f69d8b3e279e8e7a85f2c3`。
- 当前版本关键复测命令：`python3 -B -m pytest experiments/frontier/test_global_registry.py experiments/frontier/test_global_registry_cli.py tests/test_global_registry_integration.py experiments/frontier/test_sqlite_store.py experiments/frontier/test_node_workflow.py experiments/frontier/test_light_cli.py experiments/frontier/test_release_package.py -q`。
- 实际结果：`241 passed, 2 skipped in 165.03s`，退出码 0；两项是未启用的 PostgreSQL/Neo4j 服务场景。计数包含既有回归，不能解释为 241 个新增功能或独立故障。

### V01–V12 对照

下表均对应正式测试源码及上述复测；V11 的全部套件另结合完整回归结果。未将路线原型或 main 准备基点 CI 当作功能验收。

| 验收组 | 已核对的实现行为和测试证据 | 证明边界 |
| --- | --- | --- |
| V01 | integration 的三个 profile 默认关闭；既有 main 对照含 12 次入口调用，文件哈希、输出、退出码相同 | 已测默认入口兼容，不承诺未知私有调用 |
| V02 | integration 的新建登记、重复操作、中央未初始化/丢失/空库/损坏/锁定及缺组合模块 | 本地创建成功且登记失败警告可见 |
| V03 | 显式启用、旧独立网络保持、只读计划、直接 apply-safe、本地提交后登记、本地失败不登记、墓碑不复活 | 只覆盖冻结的三个接入点；不迁移旧网络 |
| V04 | core 的移动/改名/普通内容变化、副本竞争及旧位置不可访问 | 身份和关系保持；不可判断时拒绝迁址 |
| V05 | core/CLI 的未启用与漏登记分栏、同 ID 双路径/同路径双 ID、符号链接和扫描预算 | 扫描不写身份、关系或中央事实；不推断弱身份 |
| V06 | core/sqlite 的 contains 禁环与单父、底层 DAG、related 环、membership、注销保留关系 | 注销不传播到其他项目；旧写入口边界保持 |
| V07 | core 的 105 项查询、100 项/节点及 3 层上限、排序、gaps/truncated、revision/文件哈希 | 只读事实保持；哈希比较排除 SQLite WAL/SHM 控制文件 |
| V08 | core 的三个场景各启动 8 个真实进程：独立项目、同路径、同身份副本 | 本机进程并发不丢登记、不产生双活动路径 |
| V09 | core/CLI 的缺失/损坏/身份与 schema 不符/锁竞争、提交前后真实 SIGKILL | 事务回滚或提交结果可补账；不等于物理断电验证 |
| V10 | 锚点重建、关系与墓碑备份恢复、双丢失不可恢复、坏备份拒绝、恢复中断保护 | 未靠扫描虚构历史；仅本机临时数据 |
| V11 | SQLite 旧读取/CAS/删除保护、node/light CLI 的旧 leave partial 和普通库行为；完整稳定/frontier 套件 | 服务环境跳过，当前分支远端 CI 未运行 |
| V12 | `test_global_registry_package_real_project_copy_and_update_rollback` 及包套件：组合构建/校验、临时首次安装、本仓库实际工作流副本启用/迁址/查询/恢复、临时更新和回滚 | 更新目标是临时源码改版构建的候选；没有升级真实安装，也未验证其他业务项目原件 |

CLI 的 `test_cli_all_eleven_functions_and_partial_exit` 对应 init、register、scan、reconcile、repair、unregister、relation、query、doctor、backup/restore、export 全部 11 功能点，并核对 JSON envelope 与 0/1/2 退出码。

### 辅助检查与限制

- 工作流严格检查 `ok=true, issues=[]`；改动 Python 模块编译通过；`git diff --check` 通过；现有三条活动的证据行哈希均匹配。
- skill 校验最初误用仓库内不存在的脚本路径；改为系统 skill-creator 路径后，Python 3.8 缺少 PyYAML。按项目规范使用 `python3.10 -B /Users/yizhoucp/.codex/skills/.system/skill-creator/scripts/quick_validate.py agent-workflow`，结果 `Skill is valid!`，退出码 0。前两次不能记为通过，也不是产品运行失败。
- Python 3.12 缺 pytest 的历史失败、Linux/Docker 未执行以及本分支未运行远端 CI 均继续保留；未采集行/分支覆盖率，不能宣称所有环境或边界已验。
- 本轮只保留可读的复核摘要，不新增原始日志、JSON 或临时脚本到工作流；PF-003 仍待修复，历史文件保持原样。

### 当前版本 Python 3.10 完整回归与收尾结论

- 完整命令：`python3.10 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -rs`。通过 `TemporaryDirectory` 隔离 HOME 和中央目录；`PYTHONDONTWRITEBYTECODE=1`，`PYTHONUSERBASE` 指向原有测试依赖位置，仅使用已安装依赖。
- 实际结果：`1384 passed, 38 skipped in 201.69s`，退出码 0；其中 2 项是 node_workflow 服务环境测试，36 项是 PostgreSQL/Neo4j 专用测试。没有失败，也没有将跳过计入通过。
- 首次隔离 HOME 时 pytest 所在用户依赖目录不可见，命令在测试收集前退出；补充原有 `PYTHONUSERBASE` 后执行上述完整回归。未安装或更新任何依赖，首次启动失败不计产品失败或已执行测试。
- 本轮 3.10 结果对应当前实现，补齐此前 1382 项与最终 1384 项之间的证据差异；3.8 的 1384 passed / 38 skipped 为已有最终全量证据，本轮另复测关键 241 项，不冒称本轮重新运行过 3.8 全量。
- 判断：冻结范围内的本地技术验收通过，可进入本地开发收尾。当前生命周期仍为 `in_progress`，待用户确认收尾与最终效果；不将此判断扩大为跨平台发行验收或合并授权。

## 2026-12-09：用户确认后的本地收尾

- 用户明确指示“进入收尾”；安装版 `task_context.py set-status` 已将本工作项置为 `completed`，完成时间为 `2026-12-09T17:45:52+08:00`。本次完成仅指 P1 本地开发与技术验收。
- 收尾检查：安装版 `check_workflow.py . --require-work-items --json` 返回 `ok=true, issues=[]`；`git diff --check`、本轮文档链接/结构和此前四条活动证据哈希检查均通过。
- 收尾前后文件摘要核对仅发现预期的状态与交接记录变化，产品代码、PF-003 和历史原始产物未变，HEAD 与 main ref 均保持。未新增功能测试结果，沿用上述当前实现验收证据。
- 正式实现提交、实验分支推送、合并、安装同步及发布均未执行；未验证环境与实际使用效果边界保持。收尾说明见 `progress/005-本地开发收尾.md`。

### checkpoint 证据保存边界

- 本次 checkpoint 只提交可读的实现、测试源码、用户文档和工作流摘要；测试原始输出及机器辅助结果仍保留在本地 `progress/`，不纳入 Git。
- 被排除的临时文件包括 `.log`、`.txt` 和辅助 `.json`，共 14 个；它们不是长期验收记录，也未因本次 checkpoint 删除、迁移或修改 `.gitignore`。
- 长期可追溯证据以本文件的命令、结果、V01–V12 对照、正式测试源码和提交内容为准；PF-003 已单独登记，后续另立修复方案。

## 2026-12-10：本地 Git checkpoint

- 用户明确授权“进入 Git checkpoint”；2026-12-09 已提交 `fa9f77b`（仅 PF-003 记录），2026-12-10 已提交 `fb0a372`（25 个冻结产品文件和 7 个必要工作流记录）。
- 已使用 NUL 分隔路径核对两笔提交的精确白名单，`git diff --cached --check` 通过；14 个原始日志、文本和辅助 JSON 保持未跟踪且内容未变，未删除、迁移或改写忽略规则。
- `fb0a372` 中 25 个产品文件与收尾验收的逐文件 SHA-256 一致，组合摘要仍为 `a5f5729feec6d663f00b8e40a92c8a6ce3dcfd6479f69d8b3e279e8e7a85f2c3`；本轮只做 Git 交付及记录，未修改产品或重复运行功能测试。
- 提交后安装版工作流严格检查返回 `ok=true, issues=[]`，此前 5 条活动证据行哈希均匹配；工作项保持 `completed`，原完成时间不变。
- 本地 main 仍为 `a0c45691a2bfc890ed91d5c84022549a63082914`；实验分支没有 upstream。本次未查询远端，未推送、合并、安装同步、发布或迁移真实项目原件，原有未验证边界继续保留。

## 原始产物治理说明

2026-12-10 按用户授权清理本工作项 15 个原始输出/临时产物。以上命令、结论、验收边界与阶段 Markdown 继续保留；原始文件名明确标为历史，原文件链接改为摘要说明。此处不再提供原日志逐字节复核，也不表示重新执行过历史测试。

历史变更清单和命令中的路径只说明当时发生的操作；正文中“已归档”等措辞为当时状态。清理明细、备份与历史映射见 [PF-003 治理工作项](../W-20261210-progress-artifact-governance/README.md)。
