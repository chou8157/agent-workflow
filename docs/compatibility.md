# 兼容与支持边界

## 2.0.0 实验分支 · 试用 B

- DeepSeek Harness（DSH）是客户端。跨端交接不限定模型厂商。验收时分别记录客户端、接入方式、配置的模型标识和实际决策方。固定响应或由另一端代为决策只能验证工具链。实测结论限于参与验证的组合。
- 完整包新增[跨端交接](../experiments/frontier/skill/references/handoff-mode.md)。`light_cli.py handoff` 只读核对指定项目和工作项。`closeout` 配套使用 `--source-package`、`--writers-stopped`、`--expect-handoff` 与 `--access write`，每次交接和重试均核实当前权限。旧命令仍可单端使用，未声明跨端参数的操作不会自动获得新保护。
- 快照绑定解析后的本机项目路径、包内容、v7 结构、公共入口、工作项、父链和近期证据校验结果。它不检查全部业务文件，也无法判断用户在另一个会话中的新授权。手动指定同一可信包，停用旧写入器。一次只允许一方写入，外部不守锁的改动和跨设备并发不在保证范围。
- 受保护收口临时使用 v2 回执，绑定程序内容摘要和本地工作项目录，完成后移除。父链采用非阻塞共享锁，遵守同一协议的父项写入必须与子项提交错开。原单端 v1 回执仍可恢复，组合收口转为跨端续办时先升级回执。续办复核中断前末三条活动的依据。项目结构、活动与原证据格式保持不变。遇到版本冲突只读核对，回到原包恢复，不降级改写回执。跨客户端的工具链结果和真实模型自主协作分别评定。

## 2.0.0 实验分支 · 试用 A

- 基础包与组合包保留 v7。`resume_context.py` 只读定位。组合包 `light_cli.py closeout` 以项目中工作项和显式操作标识协调保存，活动继续写入 `.state.json`。证据全文件校验。重开时 `completion_history` 保留上次完成时间、未知标记、活动引用和原因，旧状态无需回填。
- `.finalize-pending.json` 临时保留收口参数，完成后删除。`resume_context.py --recovery-input W-ID` 仅用于只读复核指定项。旧回执仍须提供原输入。先取升级目录共享锁，再取工作项锁。状态、活动最后共同落盘。单项中断后核对前后摘要再续办。用户原文变化时保留现场。只保证遵守同一协议的本地写入器，未防范绕过锁的恶意改写。旧程序可能忽略中断记录，切换前停写，先在副本试用。
- 分步入口保留旧参数与指纹。恢复时使用同一 `finalize` 输入加 `--recover`。已使用 `closeout` 不另记活动。未带操作标识的旧命令无法在任意 Git 变化后判断实验身份。跨工具和真实会话另验。
- `closeout`、`finalize`、`record` 拒绝在归档项新增事实，仍可核对原操作。`closeout` 和 `set-status` 命令重开完成项须提供原因。直接调用 Python `set_status` 保留旧参数兼容。完成后归档也保留原完成信息，未知日期不推算。
- 证据失效单独列出，其他通过核验的活动继续显示。同日同项按记录顺序展示。分步收口未直接关联活动时提示核对，不自动补记或推算日期。报告输出拒绝链接、其他工作流内部资料与节点身份文件。

## 实验分支的隔离验证范围

本节仅适用于实验源码。正式版和本机安装保持原行为。交付发布核对批准时的字节摘要，历史草稿缺少证明时需重新批准。收口只更新明确标记的摘要。部分入口基线采用新格式，旧版不能可靠识别。登记簿同机自动备份独立于工作空间归档。

`SQLiteRegistry.apply` 写中央登记簿时仍校验预期修订。节点和关系均未变更时返回当前修订，不再递增或生成新快照。依靠空操作推进修订的旧调用方需调整。真实关系变更推进修订，过期写入仍被拒绝。独立 SQLite 网络沿用原规则。

实验版在中央库实际变更时增建 `backup_change_months` 辅助表，仅存 UTC 月份。1.4.0 的旧迁移器会拒绝包含该表的库。旧库只读检查不建表，也不补写历史月份。

试用前停止旧写入器，分别隔离项目和登记簿副本。旧脚本仍可直接访问部分资料，可能绕过新校验。回滚安装只替换程序，不恢复项目、交付物或登记簿。需要退回旧数据时，先保留试用期间的新内容并核对差异，再切回原来的项目和登记簿。下文均为各发行版当时的行为。

## 1.4.0 正式版的升级影响

本版与 1.4.0-beta.5 使用相同运行逻辑和 v7 模板。下方保留各预览版当时的差异。升级自 1.3.0 时，以本节和[使用指南](usage.md)为准。

- **v6 项目**仍可读取，检查会提示升级。更新程序即可触发产物检查。含旧日志的工作项会出现 `progress_artifact_forbidden` 并可能无法收口或追加活动。先在副本预检并按授权治理原件，结构升级单独执行。
- **v7 项目**在符合条件的本地写入成功后默认尝试登记。用户可关闭该策略。查询不自动登记，已完成迁移的项目无需重复切换。旧客户端不支持新中央身份，回滚程序不会撤销数据迁移。
- **交付发布**要求先批准草稿。普通收口无需审批。批准后修改正文仍可能沿用原审批，修改后请重新生成并批准。收口可能替换代码围栏里以 `- 最近收口：` 开头的手写示例，请保留副本并检查变更。详见 [BUG-13](../.agent-workflow/30-records/fix-backlog/BUG-13-approval-content-binding.md) 和 [BUG-15](../.agent-workflow/30-records/fix-backlog/BUG-15-finalize-overwrites-example.md)。

以下表格记录 1.2.0 至 1.3.0 已确认的兼容边界及后续变化。保持原调用入口和正常数据流程，不保证检查诊断集合、提示正文及所有异常输入的可观察结果永远不变。

## CLI 与退出码

路径均相对于完整发行包。参数以相应 `--help` 为准；JSON 应按字段读取，不解析中文提示文字。下表为已实现的正常及受控失败分支，不包含所有未捕获 I/O 异常。

| 入口 | 保持的用途与边界 | 退出码 |
| --- | --- | --- |
| scripts/scaffold_workflow.py | 新项目初始化，默认 minimum；CLI 的额外能力追加到 profile；已有项目扩能力用 enable | 成功 0；参数/预检拒绝通常 2 |
| scripts/capability_context.py | 列表、profile、启用能力；保留有效旧清单和扩展字段 | 成功 0；受控失败 2 |
| scripts/check_workflow.py | 按已启用能力检查；--json、--fix-low-risk、--require-work-items 保留 | 无问题 0；存在 warning/error 1；无效根/参数 2 |
| scripts/task_context.py | 创建、列表、查询、状态、迁移预检和迁移 | 正常 0；捕获的操作失败 2 |
| scripts/upgrade_workflow.py | status/plan/apply-safe；保留旧项目资料 | can_apply 为真 0、假 1；捕获失败 2；是否完成须另看状态与待审项 |
| scripts/unified_upgrade.py | 工具/项目分别计划和执行，指纹绑定范围 | complete 0、pending 2、blocked 3、failed 4；recover recovered/unchanged 为 0，否则 4 |
| scripts/delivery_context.py | generate/check/approve/publish/withdraw/archive | 正常 0；检查或受控操作失败 1；参数错误 2 |
| scripts/finalize_context.py | 对指定工作项记录本次事实及验证 | 正常 0；不提供所有异常的统一业务错误码 |
| scripts/frontier/light_cli.py、light_report.py | 本地活动与 self/subtree 汇总，保留来源与缺口 | 报告 full 0，partial/失败 2；partial 仍可能已生成报告 |
| scripts/release_package.py | verify/install/update-plan/update/recover/rollback-plan/rollback；源码另有 build/check-release | 正常命令执行 0，捕获失败 2；计划是否可执行仍须检查返回字段 |

## Python 调用与格式

这些是本轮明确回归的兼容调用，不把“模块中所有无下划线函数”都当作已承诺的独立 SDK，也不撤回以前明确提供的调用。

| 调用或格式 | 保持内容 / 新增能力 |
| --- | --- |
| scaffold_project(project, overwrite=False, profile="minimum", capabilities=None) | 非空 capabilities 为精确集合加依赖；None/空列表仍按 profile，不能与 CLI 追加语义混同 |
| task_context.read_state / validate_state / 工作项查询 | .state.json 为生命周期权威；缺状态仍可由旧文本读取，合法未知日期不补造 |
| delivery_context.write_artifact 及生命周期调用 | 正常名称、调用形状和元数据保留；危险路径、链接、身份冲突和缺来源写前拒绝 |
| light_report.write_report(report, destination) | 旧双参数保留；可选关键字 source_root、registry、sources 提供来源保护。旧双参数不等于自动发现并保护所有来源 |
| mvp_light.render_markdown(result)、render_activity_window(result, start_date, end_date) | 原调用保留，新增 scope="subtree"；显示文字可变化，不作为机器协议 |
| .capabilities.json | 已有文件必须含合法 enabled；可省略 version，存在时仅支持整数 1；扩展元数据保留，未知版本不降写 |
| .state.json / activity_records | 原字段、状态枚举、日期/未知日期语义保留；扩展字段保留。JSON 字段顺序和排版不是语义契约 |
| check JSON / Issue | ok、project、issues 以及 code/path/severity/message/auto_fixable 形状保持；诊断种类可增加，不能按固定 issues 数量判断兼容 |
| 安装 manifest / 升级协议 | manifest v1、来源与内容摘要、计划指纹、备份/恢复/回滚入口保持；不手工修改生成清单 |

## 1.3.0 的明确升级影响

1. 已启用 work-items、任务缺状态的同一项目，旧版默认检查可能为 0，新版为 1。原因是新增默认迁移诊断；旧任务仍可读、检查不写入。依赖旧成功结果的流水线可能变红，须审阅 migration-check/升级计划，不能把非零全部忽略。
2. 无清单、旧版本或缺版本项目的低风险补缺收紧。旧说明较宽泛，新版明确区分补缺与升级，不复制新版本标记宣称完成。依赖旧补缺范围的脚本须改走升级计划。
3. 报告覆盖来源/关系库、交付链接/危险名称及冲突资料以前可能被接受，现在拒绝；为其选择独立目标，不静默修正用户资料。

1.3.0 是用户确认的次版本发布决策，反映兼容能力增强及三阶段改进。它不消除以上行为变化，也不是“所有旧自动化完全兼容”的证明。v1.2.0 文档已要求有效能力清单、状态迁移预检和保留资料，但没有精确冻结所有诊断结果；本次将这些边界集中说明。若外部调用依赖被改变的旧行为，应按具体契约评估，不能事后仅以“内部实现”否认影响。

## 1.3.0 验证与当时未覆盖范围

发行验收须包含两解释器完整回归、三环境 CI、独立组合包和真实 1.2.0 包更新/重复/回滚，并记录项目文件前后哈希。当前实测证据见 [1.3.0 发布工作项](../.agent-workflow/30-records/work-items/W-20261203-release-1-3-0/README.md)。

不承诺所有外部私有调用、全部操作系统/Python 版本、真实生产、任意断电竞态均已验证；未采集行/分支覆盖率。PostgreSQL/Neo4j 及服务节点环境的跳过项单列。审批与正文绑定/草稿直发、多文件事务/崩溃恢复、归档替代引用、收口幂等与归属在 1.3.0 发布时属于后移项；其中草稿直发和限定范围内的重复收口已在 beta.2 修复，具体边界见下文，其余限制继续保留。

## 1.4.0-beta.5 试用反馈修复

- 保留 v7、中央库和项目身份，已迁移的工作集无需再次切换。历史归档例外仅适用于 `evidence/upgrade-suggestions` 下可识别的旧建议结构。混入真实工作流或链接仍会被拒绝。
- 迁移可从工作集根名称表继承名称与别名。已登记项目仅在报告中补充展示。中央名与目录名或节点 ID 相同时按默认名处理，无法区分用户有意设置的同名。名称表上限为 1 MiB，冲突、链接需要人工核对。
- `doctor` 只核验中央层。`overview` 和 `query list/show/subtree` 的 `--registry-only` 模式返回 `project_reachability=not_checked`。该模式的 `next_offset` 含前缀，子树游标绑定模式。续页原样传递标识并保持查询选项，跨版本升级后从首页重新查询。
- 报告退出码仍以节点读取为准。日期缺失时即使退出码为 0，整体仍可能是 `partial`。拒读、失联或超出预算时保留缺口。发起目录需获准读取身份，拒读不自动扩展至其他独立查询。

## 1.4.0-beta.4 实验预发的登记簿加固

- 新迁移准入和既有事务恢复分别判断。资料到期警告不会单独阻断已确认的跨日续办或回退，但身份冲突、中央库或锚点漂移、备份损坏以及开放写入后的回退仍会拒绝。
- 项目预检改为按动作读取共享项目事实，分别报告结构更新、可登记、可切换、资料合规和报告完整性。自动登记、显式登记、补账、关联、批量升级和整库迁移继续使用各自的前置条件。
- 首次接入提供稳定 ID 定位、授权范围内的只读盘点和独立库整库预览。缺少范围、用途或期限时停止相应写入，不扩大扫描，也不为历史资料补造授权。
- 登记簿的 `query subtree` 保留默认范围，支持分页和受控范围扩展。调用方必须按 `data.next_cursor` 续页并累计各页缺口，不能根据单页 `truncated` 或提示文字判断完整覆盖。
- 迁移 JSON 的自动化结果应按 `data.state`、警告 `code` 和事务明细判断。迁移完成或已回退时，资料到期警告仍可使本次命令返回 1。此时单独核对留存授权，不重试已结束的事务。
- beta.4 保持原 CLI 入口、JSON 顶层结构、退出码和 v7 项目规则。以上边界来自本地隔离验证，尚未证明真实外部项目、生产环境、硬件断电、网络文件系统、多机并发和专用服务环境。

## 1.4.0-beta.3 实验预发的登记簿变更

- beta.2 仍按下节执行。beta.3 组合包改用默认开启的用户策略。新建、启用能力、创建工作项、状态变更、收口和活动追加成功后只尝试登记当前项目。检查、查询和批量结构升级不会触发登记。原单项目统一升级保留提交后回调。
- 结构仍为 v7。自动登记、批量采纳、新增中央关系、换父和独立 SQLite 迁移均要求 v7，拒绝未完成的项目事务。v6 可发现、预览、显式管理原登记和沿用旧网络。未知或未来版本需单独核对。旧版客户端不能解析省略库路径的新锚点，切换前停止旧客户端。
- 新建中央锚点只含 `schema_version`、`node_id`。本机中央库按身份和规范位置定位，读取旧锚点不会重写。单父限制包含注销后保留的关系。独立网络仍按原协议汇总。注销后命令行重登先预览，再用 `--confirm-revive` 传入已确认的版本。
- 当前包的旧 `leave` 对中央项目返回 `partial`，不再禁用本地关联，身份及关系不变。`migrate status` 不带事务号且中央正常、无待处理迁移时返回 `idle`，历史结果按事务号查询。
- 登记 CLI 延续 `aw-global-registry-result/1` 和 0/1/2 退出码。升级 CLI 新增 `batch-plan` 和 `batch-apply`，沿用 0/2/3/4。恢复命令会拒绝覆盖归属不明的内容，旧日志缺少目标摘要时可能需要人工核对。详见[升级](../agent-workflow/references/upgrade-mode.md)及[迁移](../experiments/frontier/skill/references/registry-mode.md)。

## 1.4.0-beta.2 预览：全局登记簿 P1

- `global-registry` 依赖 core，三个 profile 均默认关闭；该版本同时提供结构 v7 的产物治理规则。新建、启用、升级提交后才尝试登记。未启用项目没有新身份或中央访问；check/fix 仅核对本地锚点。
- `scaffold_project()` 保留 `(written, warnings)`；`enable()` 保留新增能力列表，可传 `warnings=[]` 收集登记警告；统一升级仅在需要时增加 `results.registration_warnings`。中央失败不改变本地成功或既有退出码。
- 全局 CLI 的 JSON schema 为 `aw-global-registry-result/1`，退出码 0/1/2 分别表示完整成功/部分结果/失败；这与旧 light CLI 的 partial=2 不同。只读结果带 snapshot revision，不可用时为 null。
- SQLite 扩展保留 meta/nodes/edges 的基础 v1 读取与 CAS。全局库的旧快照仅投影 active 节点及其边；DELETE 触发器拒绝硬删，失败回滚事务。旧写入口不承诺维护新增历史字段，正式写操作使用新 CLI。
- 旧 node_workflow.leave 在全局库保留 partial 语义：中央删除回滚，本地 network_enabled=false 且保留退出备份；它不等于 unregister。普通独立 frontier 库的删除和退出行为保持。
- 完整包新增两个运行模块与 registry-mode.md，基础源码独立运行缺少模块时只给可见警告。Python 3.8+ 标准库，无新第三方运行依赖；macOS/Linux 使用 fcntl 本机锁。
- 全局维护锁覆盖当前包的 global/SQLite 入口。恢复前停止旧版本、原始 SQL 及其他不参与锁协议的程序。恢复保存原配置/数据库及 WAL/SHM，未完成标记阻止继续写入；健康目标 revision 不回退，损坏目标的未知历史 revision 不作保证。
- 旧独立网络、JSON 导入、多 worktree、多父操作界面、后台扫描、跨设备与常驻服务不进入 P1。关闭能力不删除锚点/历史；回退旧程序前停写、备份，不强行降写未知 schema。

## 1.4.0-beta.2 预览：PF-003 产物治理与结构 v7

- 新建模板为 v7；v1–v6 项目可经明确升级采用新规则，旧文档只生成建议、原始文件不自动删除。计划新增 `artifact_issues`；存在治理缺口时 `runtime_ready=false`。
- 检查递归拒绝 progress 非 Markdown、不安全路径和无效 evidence 授权清单；诊断 `auto_fixable=false`，`--fix-low-risk` 不清理历史。
- finalize 在写入和重复收口前检查目标工作项；无效产物引发 ValueError，尚不承诺抵抗恶意并发替换文件。活动 CLI 失败退出 2；底层 append_activity 也执行相同门禁。
- 新活动只接受 Markdown 证据，旧 JSON 活动证据仍可只读汇总；不改变状态格式、活动 ID、哈希协议或日期语义，不自动重写外部项目历史。
- evidence 是用户明确请求后的可选目录，不在新工作项默认创建；每个文件须有精确授权、用途、期限、敏感性和哈希。检查不能验证用户授权文字的真实性，执行 Agent 必须回到实际指令确认。
- 1.3.0 的发行模板为 v6，beta.2 为 v7。更新程序后检查、收口和活动写入会执行新门禁，不能把全局登记簿默认关闭理解为所有规则默认关闭；项目结构升级仍需显式计划和执行。

## 1.4.0-beta.2 预览：日常任务协作与收尾可靠性

- 基础与组合入口接入同一 `references/collaboration-mode.md`。按目标调用七类能力，结合上下文、否定和已有授权决定行为；不增加固定阶段、项目模板目录或状态字段，结构保持 v7。发布不会自动更新实际安装。
- `finalize(project, item_id, summary, tests=None)`、CLI 参数、返回结构保持；首次仍用旧指纹，旧 marker 保留原兼容查询。新记录使用请求标识和写后工作区快照重放去重，相同文件列表上出现新内容时另存，不覆盖旧记录。
- 全仓文件列表改称“工作区差异快照（非本轮归属）”。它不证明哪些文件由本轮 Agent 修改；本轮清单须结合实际操作说明，未增加自动归属推断或文件参数。
- 读取完整未跟踪路径、工作树内容和索引对象会增加本地读取成本；只对有变化的普通文件读内容，链接只读目标字符串，不跟随。已跟踪路径的父目录变为链接或普通文件时，旧子路径按工作树缺失处理，不读取外部目标；仓库目录名自带的末尾换行保留。单写者和稳定工作区前提不变；不覆盖 Git 忽略文件、子模块内部内容、并发写入与事务恢复。
- 没有 Git 时按输入去重；旧记录缺少快照时只能沿用旧算法。新记录写入中断的 pending 状态须先人工核对，不当作成功或自动重写。真实重复实验若输入与工作区完全相同，需要在摘要/测试中表达新事实，不能靠工作区推断事件身份。
- 静态结构、CLI 回归与自然语言会话验证分别记录；样例通过不等于所有表达都能可靠触发。

## 1.4.0-beta.2 预览：交付判定与项目根别名修复

- 生成、发布和 published 检查复用同一普通禁词及工作项 ID 正则；“可能”、`SW-203`、`AW-20` 不再误拒，`W-alpha-1` 等内部 ID 在生成/发布时也会拒绝。生成/发布侧敏感规则保留，存量检查不新增 `SENSITIVE` 判定。
- `publish_artifact(project, artifact_id)` 及 CLI 参数、返回形状和退出码保持；仅 `approved` 可以发布，原先直接发布 draft 的调用须先 `approve`。不新增 force，`approved_at` 只由 approve 写入，publish 保留审批时间。
- `check_project`、`structure_plan`、`fix_low_risk` 的 API 入口先解析项目根，根别名与 CLI 一致。根以下符号链接仍拒绝；真实不安全路径导致的阻断和诊断短路行为保持。
- 以上变化已纳入 `1.4.0-beta.2` 实验预发；审批与正文绑定、多文件事务、supersede 中断恢复仍未解决。详见 [缺陷修复工作项](../.agent-workflow/30-records/work-items/W-20261211-delivery-governance-bugs/README.md)。

beta.2 的发行提交、三环境 CI、下载资产和隔离更新/回滚证据见[发布验证记录](../.agent-workflow/30-records/work-items/W-20261211-release-1-4-0-beta-2/validation-log.md)。这些验证不替代长期试用、外部项目迁移或生产验收。
