# 全局工作流登记簿

登记簿只保存项目身份、位置、显式关系和管理历史。工作项、活动及验证由项目本地保存。完整组合包面向本机 macOS/Linux、Python 3.8+。beta.5 沿用 beta.3 起默认开启的用户级自动登记策略。beta.2 默认关闭。

## 只读健康检查

用户仅要求“全局登记簿健康检查”时，无论从哪个目录或会话发起，先用 `doctor` 检查中央库、登记关系、权限和备份。按实际结果列出已查范围、缺口和未查范围。`stale_backup` 比较最新可用备份与当前修订号，不阻断读取。检查失败时保留未检查项，不能推断项目资料完整。

`overview` 和 `query list/show/subtree` 默认会打开所列活动项目的身份文件。只获准查中央库或存在拒读节点时，在这些命令末尾加 `--registry-only`，每一页都保留。此时 `project_reachability=not_checked`，不能推断项目可达。`query locate` 始终访问指定项目根目录下的 `.frontier-node.json`，不能用于拒读节点。

用户另有明确范围时，再按需查询已登记节点、挂载关系或项目记录。查询子树需读完续页并汇总缺口。历史清单盘点、正文校验和日期报告分别给出结论。不要自动扫描新目录、重登、改名或创建备份。

## 初始化和登记

将完整包路径记为 `SKILL_ROOT`。默认中央目录为 `~/.agent-workflow/global-registry/`；可使用环境变量 `AGENT_WORKFLOW_REGISTRY_HOME`，命令参数 `--registry-home PATH` 优先。测试必须同时隔离 HOME 和中央目录。不要把中央库放进项目 Git、技能安装目录或共享报告。

```bash
REGISTRY="$SKILL_ROOT/scripts/frontier/global_registry_cli.py"
python3 -B "$REGISTRY" policy show
python3 -B "$REGISTRY" policy exclude "$PROJECT"
python3 -B "$REGISTRY" policy include "$PROJECT"
python3 -B "$REGISTRY" overview --registry-only
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json register "$PROJECT" --name "项目展示名"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json reconcile "$PROJECT"
```

首次合格写入可在干净的用户目录初始化中央，也可显式 `init`。发现孤儿库、缺库或损坏时停止并提示待补。新建、启用能力、工作项创建及状态变更、收口、活动追加和单项目统一升级提交后会尝试登记。查询、空操作、直接 `apply-safe` 与批量升级不登记。中央失败保留本地成果，后续成功写入或 `reconcile` 重试。基础脚本缺组合模块时仅警告。

`policy off` 关闭自动登记，`policy on` 恢复，单次写入可设置 `AGENT_WORKFLOW_AUTO_REGISTER=0`。排除和关闭保留原关系，策略写在用户目录 `policy.json`。新中央锚点仅含 `schema_version` 和 `node_id`，自动登记不更改 `.capabilities.json`。旧锚点兼容读取。机器路径、中央配置、排除清单、备份及事务日志不得进入公共项目资料。

`.frontier-node.json` 的 node_id 就是 workflow_id。同身份同路径幂等。独立网络不会自动切换。注销后先用 `register` 预览保留关系，确认后加 `--confirm-revive REVISION` 重登。补账、迁址和自动登记不会复活墓碑。

## 发现和迁址

仅在明确授权后扫描主目录。扫描不打开候选的外部关系库，中央不可用时 `central_status` 为 `unknown`。选定后使用 `adopt PROJECT ...` 逐项登记，单独检查失败项。自动登记、采纳、新增中央关系、换父及迁移要求 v7 且没有未完成的升级事务。

```bash
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json scan "$ROOT" --max-depth 5 --max-nodes 1000
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json repair "$MOVED_PROJECT"
```

扫描仅在明确 roots 内访问，不跟随符号链接；预算按访问目录数计算，包括没有项目的目录。结果区分未启用、已启用或已有锚点但漏登记、冲突和已登记；不写身份或中央。中央不可用时仍返回本地候选及缺口，revision 为 null。目录名、Git 地址和历史路径均不能替代锚点。

移动并改普通内容不改变身份。repair 要求锚点相同且原定位已经不存在；原路径仍存在时视为副本冲突，不自动选权威。独立副本应先按明确身份处理流程处理其锚点；扫描不会重新发号。多 worktree 不在 P1 范围内。

## 关系、查询和注销

已知目录时用 `query locate "$PROJECT"` 核对稳定 ID 与中央位置。遇独立网络时按下文先预览整库。登记、补账、迁址及新增关系遇未完成的项目升级或锁竞争时停止，先处理相应事务。

`overview` 默认显示 100 项，续查时将返回的 `next_offset` 原样传给 `--offset`，并保留 `--revision`。仅查中央库的续页值带 `registry-only-` 前缀，不要自行改成数字。版本变化后从第一页重查。`rename ID NAME` 修改展示名。`relation reparent CHILD OLD_PARENT NEW_PARENT` 在一次事务内核对并换父。解除 `contains` 后两个项目仍在册。

```bash
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json relation add contains "$PARENT_ID" "$CHILD_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json relation add related "$A_ID" "$B_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json relation list "$A_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json relation remove related "$A_ID" "$B_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json query list --registry-only
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json query show "$WORKFLOW_ID" --registry-only
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json query subtree "$WORKFLOW_ID" --registry-only
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json unregister "$WORKFLOW_ID" --reason "停止登记"
```

contains 底层为 DAG、禁止环；P1 新增操作限单父。related 对称、允许环、不扩展子树。membership 由 active 状态派生，不单独存储。注销只写墓碑，不删除项目或其他节点；show、relation list 和导出仍能追溯保留的关系。活动列表、子树及旧 SQLite 汇总投影排除墓碑。

列表最多 100 项。普通子树查询限 100 节点、3 层。与报告共用按层级和稳定 ID 选取的规则。获准扩大范围后可用 `query subtree "$WORKFLOW_ID" --page-size 100 --max-nodes 201 --max-depth 10 --registry-only`，每页最多 100 项。包含边随子节点出现一次。

- `data.next_cursor` 有值就还有下一页，即使 `status=ok` 且 `truncated=false`。在原授权内保留范围和页大小，用返回值更新 `--cursor`。版本变化后从首页重查。
- `data.selected_count` 是本次范围选中的总数。读到末页后，合并各页并按身份去重。只有节点数与 `data.total` 一致、未截断且各页 `gaps` 均为空，才能报告子树完整覆盖。`truncated=true` 表示节点数或深度受限，扩大范围须有授权。

`--json` 使用 `aw-global-registry-result/1`，始终包含 command/status/registry_id/revision/data/warnings/truncated/gaps。退出码 0 表示本次命令或当前页成功，1 表示有警告、缺口或部分结果，2 表示失败或无可用结果。JSON 写 stdout，错误诊断写 stderr，参数解析错误沿用用法提示。多项目 reconcile 分别返回成功项与失败缺口，不承诺跨项目事务。revision 来自已读取快照，不可用时为 null。观测时间与可达缺口不回写，SQLite 读取可能建立 WAL/SHM 控制副文件。

## 迁移一套独立 SQLite 网络

用户明确授权读取来源库后，用 `migrate plan --source "$SOURCE"` 只读列出整库。仅在得到各路径授权后逐项增加 `--project`。其他根、孤立节点和跨树关联均在核对范围内。file/log 继续沿用原网络。需要升级时按[升级模式](upgrade-mode.md)独立执行，之后重新预览。下例适用于仅有两个节点的旧库。

```bash
python3 -B "$REGISTRY" --json migrate plan --source "$SOURCE" --project "$FIRST" --project "$SECOND"
python3 -B "$REGISTRY" --json migrate apply --source "$SOURCE" --project "$FIRST" --project "$SECOND" --plan-fingerprint "$FINGERPRINT" --writers-stopped
python3 -B "$REGISTRY" --json migrate status --transaction "$TRANSACTION"
```

确认 `can_apply`、完整范围和新指纹，并停止所有旧客户端及手工写入后才能执行第二条。先备份两库和原始配置，再导入关系、转换锚点、核验并封存旧库。旧客户端无法识别 `.aw-migration` 标记，切换后不得恢复旧写入。只读核对父级范围和原活动证据。

首次迁移仍要求资料检查通过。已中断事务按原计划和实际锚点核验，进度计数仅供参考。按 `data.state` 判断结果，`completed` 表示迁移已完成，`rolled_back` 表示已回退。两者都可能因历史资料警告返回 `partial` 和退出码 1。单独核对 `warnings` 和留存授权，无需因警告重试迁移。

中断时保留 `migrations/` 和维护标记。`migrate status` 默认查询待处理事务，`idle` 表示当前没有待处理的迁移。核对某次迁移的结果需指定 `--transaction`。继续停写，核对后选择 `migrate resume --transaction "$TRANSACTION" --writers-stopped` 续办，或在切换完成前使用 `migrate rollback` 和相同参数撤销本次增量。配置、身份、备份或库内容漂移时停止处理。开放后禁止自动回退。维护期可继续本地记录和 `self` 查询，子树汇总需等待恢复。

## 诊断、备份和恢复

登记簿变更默认在本机 `backups/automatic/` 生成私有 SQLite 快照。首次使用时说明位置、占用和关闭方式。含全部定位、名称、关系、历史和注销信息，不含项目文件，不自动上传。`doctor` 只读列出当前覆盖、损坏和占用。首次写入之前可用 `backup-policy retry` 为现有库建立恢复点。

- `backup-policy show` 查看设置。`off` 或 `on` 调整普通自动备份，`cleanup-off` 或 `cleanup-on` 单独调整轮换。两者默认开启，独立于自动登记。查询和无实际变化的操作不生成快照。
- 普通副本保留最近 10 份、UTC 前 30 个自然日每天最后一份和前 12 个完整月每月最后一份有效副本，合并去重。新快照核验完成后才处理本库清单内的普通副本。手动备份、保护副本、迁移资料、恢复隔离目录和来源不明的文件单独保留。
- 中央库在实际变更的同一事务中记录 UTC 月份，关闭普通备份时仍保留月份记录。`doctor` 能提示前 12 个完整月中有变更但没有可用自动恢复点的月份。当月先看 `automatic.covered`。旧库没有记录的月份不推断。
- 注销前后分别保护，迁移或恢复前保留原库和现场，成功后单独保护新库。提交成功后备份失败时业务仍有效，按提示单独执行 `backup-policy retry` 或 `backup-policy protect`，不要重放业务。提交后崩溃可能留有缺口，重启后先核对 `doctor`。迁移刚解除维护时中断，可按事务号 `resume` 核验当前修订并补做保护。历史修订已被后续变更取代时不重建旧快照。首次自动生成普通副本时会提示位置、占用和关闭方式。
- 恢复会将整库切到所选时间点，后续登记与关系可能从当前视图消失。先确认差异和授权，核对备份来源、代次与修订。恢复不还原项目目录。本机副本无法防止整机丢失。

```bash
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json doctor
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json backup
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json export
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json restore "$SQLITE_BACKUP"
```

新建中央目录为 0700，配置、库、备份和导出为 0600。doctor 报告既有权限异常，不自动 chmod。备份是 SQLite 一致性快照，JSON 仅作只读导出。

恢复前停止旧版本和手工 SQL 写入。当前包的全局及旧 SQLite 入口共享恢复锁；恢复核对 registry_id、schema、完整性和外键，把原配置/数据库/WAL/SHM 留在 quarantine，再切换。健康目标的 revision 单调递增；损坏/丢失目标的原 revision 无法证明，只能基于备份及恢复记录继续。恢复中断时 `.restore-pending.json` 会阻止新写入，保留现场，核对原备份后重新 restore。不要手工删除该标记绕过保护。

配置存在但数据库丢失时不静默重建，可从匹配备份恢复。整个中央丢失时，显式 init 后 reconcile 只能从锚点补身份和当前路径；旧人工关系、墓碑、历史时间不能重建。项目与中央双丢失且无备份时不可恢复。手动备份使用唯一文件名，保留至用户自行处理。

回退程序前停写并保存备份和导出。中央项目执行旧 leave 时返回 partial，保留身份及关系，真正注销用 unregister。旧独立网络保持原行为。未覆盖真实断电、网络文件系统、跨设备、多用户或远程同步。
