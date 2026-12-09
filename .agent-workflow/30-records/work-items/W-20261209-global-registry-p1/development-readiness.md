# 全局工作流登记簿 P1 开发前准备

日期：2026-12-09  
状态：准备基线已冻结；已授权先归档 main、创建独立实验分支，正式实施在新分支推进。未验收草稿及后续确认见第 10 节。

## 1. 权威输入与开工边界

- 需求与验收以 `docs/research/2026-12-08-global-workflow-registry-route-selection.md` 为权威，本文件只把方案落成可执行约束，不另起方案。
- P1 固定为默认关闭的 `global-registry` 能力、11 个对外功能点、3 个既有流程接入点、25 个手工维护产品文件和 V01–V12 十二组验收。
- 复用 `.frontier-node.json` 的 `node_id`，全局 API 称 `workflow_id`；不新增第二份锚点。SQLite 是唯一中央权威，扫描只发现，JSON 只导出或用于停写迁移。
- 本地工作项、活动、状态和验证仍是项目自己的事实源。`record`、`finalize`、`task_context` 不增加中央写入。
- 当前基线：`main`、HEAD `686f788`、源码版本 `1.3.0`、Python `3.8.3`。现有未提交调研和实验文件全部保留，不回滚、不混入实现提交。
- 准备基线形成时未修改运行或测试代码，未创建分支、提交、推送、发布、迁移真实项目或同步工作区外安装；此后的操作状态见第 10 节及工作项进展，不将该历史结论当作实时工作树状态。

已执行的修改前基线：

| 范围 | 实际结果 | 证明边界 |
| --- | --- | --- |
| `tests/` 稳定脚本 | `609 passed in 69.17s` | 当前 Python 3.8.3 下现有稳定脚本基线可复现 |
| frontier 的 node/file/sqlite/storage 四个测试文件 | `179 passed, 2 skipped in 93.95s` | 本地 file/SQLite 基础通过；跳过未启用的 PostgreSQL/Neo4j 服务场景 |

## 2. 对外接口冻结

### 2.1 命令与通用参数

完整包内入口为 `scripts/frontier/global_registry_cli.py`，源码对应 `experiments/frontier/global_registry_cli.py`。默认人类输出为中文，结构化命令支持 `--json`。

```text
global_registry_cli.py [--registry-home PATH] [--json] init
global_registry_cli.py [--registry-home PATH] [--json] register <project> [--name NAME]
global_registry_cli.py [--registry-home PATH] [--json] scan <root>... [--max-depth N] [--max-nodes N]
global_registry_cli.py [--registry-home PATH] [--json] reconcile <project>...
global_registry_cli.py [--registry-home PATH] [--json] repair <project>
global_registry_cli.py [--registry-home PATH] [--json] unregister <workflow_id> [--reason TEXT]
global_registry_cli.py [--registry-home PATH] [--json] relation <add|remove|list> ...
global_registry_cli.py [--registry-home PATH] [--json] query <list|show|subtree> ...
global_registry_cli.py [--registry-home PATH] [--json] doctor
global_registry_cli.py [--registry-home PATH] [--json] <backup|restore|export> ...
```

- 默认中央目录为 `~/.agent-workflow/global-registry/`；`--registry-home` 优先，测试可用 `AGENT_WORKFLOW_REGISTRY_HOME` 指向临时目录。
- 测试必须同时隔离 HOME 和中央目录，禁止落到真实用户登记簿。扫描不跟随符号链接，roots 只能来自显式参数，不自动扩展到磁盘或父目录。
- P1 列表默认最多 100 项；子树默认最多 100 节点、3 层。扫描也有显式深度和访问节点预算，超限必须可见。
- `scan` 不写项目、锚点或中央库；`reconcile` 只补已启用或已有锚点项目，未启用项目只能显式 `register` 采纳。
- `reconcile` 不自动复活墓碑；只有用户再次显式 `register` 才能重新登记。弱身份、目录名、Git 地址和路径历史不能自动确认身份或迁址。
- `query`、`scan`、`doctor` 默认不写权威事实。观测时间放在结果中，不为了刷新状态而回写。

### 2.2 JSON 与退出码

结构化结果使用固定 envelope，业务数据放在 `data`，调用方不解析中文文本：

```json
{
  "schema": "aw-global-registry-result/1",
  "command": "query.list",
  "status": "ok | partial | error",
  "registry_id": "... 或 null",
  "revision": 1,
  "data": {},
  "warnings": [],
  "truncated": false,
  "gaps": []
}
```

- `revision` 是所读中央快照的版本；无可用中央快照时为 `null`，不能编造。
- `truncated` 和 `gaps` 始终存在；扫描候选、冲突、未启用和漏登记必须分栏。
- 退出码固定：`0` 完整成功，`1` 已形成带缺口/冲突的部分结果，`2` 用法错误、权威不可用或未形成可用结果。
- 操作结果 JSON 写 stdout，诊断写 stderr。参数解析错误沿用 CLI 的用法错误行为，不承诺额外错误 envelope。

## 3. 中央存储与兼容约束

### 3.1 文件与故障语义

```text
<registry-home>/
  config.json
  registry.sqlite3
  backups/
  exports/
  quarantine/
```

- 新建目录权限 `0700`，配置、数据库、备份和导出文件 `0600`；既有权限异常由 `doctor` 报告，不擅自 chmod 用户文件。
- 显式 `init` 才创建新中央。无配置且无数据库才是“从未初始化”；配置存在但数据库丢失时拒绝静默创建空库。
- `registry_id`、全局 schema、SQLite 完整性或配置不匹配时拒绝写入并保留现场；恢复前保护目标，损坏文件进入 quarantine。
- 中央故障在 scaffold、能力启用和升级挂接点转换为可见警告，不阻断已经完成的本地操作，也不伪报登记成功。

### 3.2 SQLite v1 兼容超集

- 保留现有 `meta/nodes/edges` 的基础 v1 读契约和事务语义，新增全局 `registry_id`、路径历史、生命周期、墓碑和时间戳。旧 `snapshot()/apply()` 的可读性与 CAS 必须由 V01/V11 实测，不能只靠 schema 推断。
- 全局写入在同一 `BEGIN IMMEDIATE` 事务中维护基础节点/边和扩展事实；每次成功写入递增 revision。禁止 SQLite 与 JSON 在线双写。
- 活动项目的规范化路径唯一；路径历史只追加。`contains` 底层保留多父 DAG 和禁环，P1 操作界面只允许单父；`related` 可成环但不展开子树；membership 不单独存储。
- 注销只写墓碑并撤销成员资格，不硬删节点、关系或历史。墓碑不能进入旧汇总的活动项目投影，但仍可由全局 `show/doctor/export/restore` 追溯。
- 全局数据库安装 SQLite `DELETE` 保护，拒绝通过旧 `SQLiteRegistry.apply(remove_nodes=...)` 或 `node_workflow.leave()` 硬删节点；旧 `leave` 应返回明确 partial/error 并回滚中央事务。普通独立 frontier 数据库不安装该保护，原行为不变。
- 旧 `light_cli.connect/join/restore_membership` 不作为全局登记写入入口，文档统一导向新 CLI。兼容测试覆盖旧读取/事务和防硬删，不承诺旧写入口能维护全局扩展事实。

## 4. 三个接入点与检查边界

| 接入点 | 精确挂接 | 兼容约束 |
| --- | --- | --- |
| 新建 scaffold | 本地文件和能力清单创建完成后、`scaffold_project()` 返回前调用登记 | 保留 `(written, warnings)`；登记异常只追加 warnings。延迟加载 frontier 模块，基础脚本单独运行不得因缺少组合包而失败 |
| 显式能力启用 | `capability_context.enable()` 写完本地能力状态后，仅当新增能力含 `global-registry` 时登记 | 原返回值仍是新增能力列表；可增加可选 warnings 收集参数，CLI 输出警告，旧调用方不受影响 |
| 统一升级 | `project_upgrade_transaction.apply()` 成功返回后，在 `unified_upgrade.apply_plan()` 中对已启用项目幂等补登记 | 中央写入不参加本地事务回滚；结果增加可选登记警告字段，不改变原有本地升级状态及退出码 |

`check_workflow.py` 只增加能力识别和本地锚点缺口检查，不访问中央库、不自动创建身份，`--fix-low-risk` 也不补登记。能力定义需同时更新 scaffold 与 checker；`minimum/standard/advanced` 默认集合保持不变。

直接 `upgrade_workflow.py apply-safe` 已确定只做本地升级，之后显式 `reconcile`，见第 9 节范围决策。

## 5. 25 文件实施预算

以下是允许修改的上限，不是已发生 diff。新增测试只放正式套件，不修改三路线原型来冒充正式结果。

| # | 文件 | 预定改动 |
| ---: | --- | --- |
| 1 | `experiments/frontier/global_registry.py` | 新增中央配置、存储扩展、登记/扫描/查询/恢复核心 |
| 2 | `experiments/frontier/global_registry_cli.py` | 新增中文 CLI、JSON envelope 和退出码 |
| 3 | `experiments/frontier/skill/references/registry-mode.md` | 新增用户心智模型、命令、故障和隐私说明 |
| 4 | `experiments/frontier/test_global_registry.py` | 新增核心、并发、故障和恢复测试 |
| 5 | `experiments/frontier/test_global_registry_cli.py` | 新增 CLI/JSON/退出码黑盒测试 |
| 6 | `tests/test_global_registry_integration.py` | 新增三个接入点和默认关闭对照测试 |
| 7 | `agent-workflow/scripts/scaffold_workflow.py` | 能力定义及创建后非阻断登记 |
| 8 | `agent-workflow/scripts/capability_context.py` | 显式启用后登记及可选警告收集 |
| 9 | `agent-workflow/scripts/check_workflow.py` | 能力识别和本地锚点只读检查 |
| 10 | `agent-workflow/scripts/unified_upgrade.py` | 本地事务提交后的补登记 hook |
| 11 | `experiments/frontier/sqlite_store.py` | v1 兼容超集、活动投影及全局防硬删支持 |
| 12 | `experiments/frontier/build_release.py` | 两个新运行模块进入组合包 |
| 13 | `tests/test_capability_context.py` | 启用成功、失败警告和旧返回契约 |
| 14 | `tests/test_check_workflow.py` | 未启用零影响、锚点缺口和 fix 不写身份 |
| 15 | `tests/test_unified_upgrade.py` | 提交后补登记、失败不反向破坏升级 |
| 16 | `experiments/frontier/test_sqlite_store.py` | 旧 v1 读取/CAS、扩展、墓碑和触发器 |
| 17 | `experiments/frontier/test_node_workflow.py` | 全局库 leave 防硬删及普通库行为不变 |
| 18 | `experiments/frontier/test_light_cli.py` | 旧 CLI 兼容、全局写入口边界和普通网络回归 |
| 19 | `experiments/frontier/test_release_package.py` | 新模块、文档和完整包运行验证 |
| 20 | `experiments/frontier/skill/SKILL.md` | 增加可选能力入口，不改变默认模式 |
| 21 | `experiments/frontier/skill/references/network-mode.md` | 区分旧网络、全局登记和 leave/unregister |
| 22 | `agent-workflow/references/capability-mode.md` | 能力定义、默认关闭和显式启用说明 |
| 23 | `docs/compatibility.md` | Python/SQLite/旧网络/回滚兼容边界 |
| 24 | `docs/usage.md` | 用户命令和三层登记策略 |
| 25 | `CHANGELOG.md` | 记录实际交付，未实现前不写完成结论 |

以下文件只读复用，P1 不修改：`experiments/frontier/node_workflow.py`、`light_cli.py`、`storage_common.py`、项目模板及 `upgrade_workflow.py`。若必须突破，先记录阻断原因、调用影响和新增验证，重新评审预算，不用复制逻辑规避范围。

## 6. V01–V12 验收入口

| 验证组 | 主要测试落点与必须保留的证据 |
| --- | --- |
| V01 默认兼容 | integration、capability/check、sqlite/light CLI；未启用前后文件快照、旧返回/JSON/退出码对照 |
| V02 新建登记 | integration + CLI；重复登记、中央缺失/损坏/锁冲突时 scaffold 成功且警告可见 |
| V03 历史策略 | integration + unified upgrade；显式启用才写锚点、提交后补账、未升级零写入、墓碑不复活 |
| V04 身份 T1d | core + CLI；移动、改名、改普通内容后 ID/关系不变；独立副本冲突不冒认 |
| V05 扫描冲突 | core + CLI；两栏候选、零自动写入、同 ID 双路径、同路径双 ID、弱身份和扫描预算 |
| V06 关系语义 | core + sqlite；contains 禁环/单父界面/底层 DAG、related 环、membership、注销不扩散 |
| V07 只读查询 | core + CLI；稳定排序、100 项/100 节点/3 层预算、truncated/gaps、查询前后 revision 与文件哈希 |
| V08 并发 | core 真实进程测试；至少 8 进程不丢数据，同身份/同路径竞争不产生双权威 |
| V09 故障语义 | core + CLI；缺失、空库、损坏、锁冲突、提交前后 SIGKILL，本地操作不中断 |
| V10 T3b 与恢复 | core + CLI；锚点补身份/路径，人工关系/墓碑只能备份恢复，双丢失无备份明确不可恢复 |
| V11 现有回归 | 第 13–19 项及完整稳定/frontier 矩阵；旧 leave 防硬删、普通网络不变、服务跳过项单列 |
| V12 发行与副本 | release package + integration 和独立副本记录；完整包构建/校验/首次安装/更新/回滚，真实项目副本闭环 |

每组保存命令、隔离输入、原始结果和未覆盖边界。正式结果不得引用原型 `262 passed, 2 skipped` 代替；通过数包含重叠场景时不得解释为同等数量的独立故障。

## 7. 阶段门禁与完成定义

1. **存储与独立 CLI**：只改第 1、2、4、5、11、16–18 项，临时目录完成 V04–V10；未通过前不接 scaffold 或真实项目。
2. **可选能力与接入**：完成 V01–V03，未启用对照组必须通过；任何中央故障都不能破坏本地创建、启用或升级结果。
3. **兼容、完整包和副本**：完成 V11–V12，验证 Python 3.8+、组合包清单和仓库外运行；真实项目只用副本。
4. **P1 完成**：25 文件预算未被未经评审的突破，11 个功能点和 12 组验收均有正式证据，文档与实际行为一致。

Git checkpoint、推送、版本准备、公开发布、真实项目原件迁移和 `/Users/yizhoucp/.codex/skills/agent-workflow` 安装同步分别授权，不属于“开始开发”的隐含授权。

## 8. 回滚与恢复边界

- 默认关闭能力可停止新接入，不删除锚点、墓碑或中央历史。回退旧程序前停止写入并备份/导出；旧程序不认识新 schema 时不得强行降写。
- 中央丢失时可从锚点显式补身份和当前路径；扫描不能恢复人工关系、墓碑和真实登记历史。
- 从备份恢复前核对 `registry_id`、全局 schema 和 SQLite 完整性，并保护当前目标。项目与中央同时丢失且无备份时报告不可恢复。
- 开发回滚只处理本工作项新增改动，保护已有 dirty/untracked 文件，不使用全量 reset/clean。

## 9. 已确认的范围决策

用户已于 2026-12-09 确认以下两项推荐边界，开发前不再有待澄清的范围分叉。

### 9.1 旧 frontier 独立网络不进入 P1 迁移

已有独立 file/log/SQLite 网络继续原样使用；启用全局能力时提示后续可单独迁移，不自动换库、不双写。若以后要求合并已有独立网络，需要新增迁移预览、停写、冲突映射、核对和回滚，并重新评审文件与验证预算。

### 9.2 哪个升级入口自动补登记

只有统一事务升级自动补登记；直接 `upgrade_workflow.py apply-safe` 保持本地操作，之后显式 `reconcile`。P1 不修改 `upgrade_workflow.py` 和 `tests/test_versioned_upgrade.py`，不扩大 V03 的失败语义和兼容验证。

至此，能力名、默认关闭、存储形态、旧网络边界、升级入口、命令、文件预算、验收集合和接入顺序均已可直接作为开发输入，无需再次讨论选型。

## 10. 审查确认与实验分支边界（2026-12-09）

- 用户已接受兼容边界：旧 `SQLiteRegistry.snapshot()/apply()` 的读取/CAS 按 V01/V11 实测；全局库禁止硬删，旧写入口不承诺维护全局扩展事实，正式写入使用新 CLI。不得由此放宽新入口的原子一致性要求。
- 旧 `node_workflow.leave()` 在全局 DELETE 保护拒绝时，保持当前 `partial` 行为：中央事务回滚、节点及关系保留，本地身份被禁用并保留退出备份。它不代表成功注销；真正注销走 `unregister`。P1 不扩大到修改该生产文件。
- 会话中曾产生 `experiments/frontier/global_registry.py`、`global_registry_cli.py` 两个未验收草稿，初始化探针失败于 `sqlite3.OperationalError: Safety level may not be changed inside a transaction`。没有正式 V01–V12 结果，草稿不能作为已实现能力或合入 main 的依据。
- 用户随后要求先完成审查与准备；本次进一步明确授权：先把方案、调研、隔离原型和准备记录归档推送 main，再从更新后的 main 创建 `feat-global-registry-p1-20261209`，后续实现、测试及开发状态只在该实验分支维护。
- main 的准备归档提交为 `3e8f33d`，已推送并实时读回确认；两个实现草稿不在该提交中。分支建立前的补充审查记录随 main 保存，实际分支基点以创建后的 `code-state.md` 为准。
- 两个草稿在实验分支单独保存为未验收 checkpoint，保护其原始内容；合并前必须完成 11 功能点、V01–V12 及用户最终效果确认，再取得合并授权。失败实验不要求合并或删除分支。
- 本轮授权不含安装同步、公开发布、真实项目原件迁移或功能合入 main。开发预算及阶段门禁仍以第 5–7 节为准。
