# 全局工作流登记簿

登记簿只回答项目身份、当前路径和显式关系。工作项、活动和验证仍由项目本地保存；日常 record/finalize 不写中央。能力默认关闭，minimum/standard/advanced 不自动启用。P1 用于本机 macOS/Linux、Python 3.8+。

## 初始化和登记

将完整包路径记为 `SKILL_ROOT`。默认中央目录为 `~/.agent-workflow/global-registry/`；可使用环境变量 `AGENT_WORKFLOW_REGISTRY_HOME`，命令参数 `--registry-home PATH` 优先。测试必须同时隔离 HOME 和中央目录。不要把中央库放进项目 Git、技能安装目录或共享报告。

```bash
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json init
python3 -B "$SKILL_ROOT/scripts/scaffold_workflow.py" "$PROJECT" --capability global-registry
python3 -B "$SKILL_ROOT/scripts/capability_context.py" "$EXISTING_PROJECT" enable global-registry
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json register "$PROJECT" --name "项目展示名"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json reconcile "$PROJECT"
```

只有 init 创建新中央；已存在配置、孤儿库、空库或损坏库均不覆盖。新建、显式启用及统一升级提交后会尝试登记；失败保留本地成果与待补锚点，并产生可见警告。基础脚本缺少组合模块时也只警告。重复 enable 不重试；使用 reconcile。直接 apply-safe 不触发中央操作。

`.frontier-node.json` 的 node_id 就是 workflow_id。目录名不用于认定身份。登记同身份同路径幂等；复用已有独立 file/log/SQLite 网络的项目会被拒绝自动换库，继续使用原网络，合并迁移另行安排。显式 register 可以重新登记墓碑，reconcile 和 repair 不可以。

## 发现和迁址

```bash
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json scan "$ROOT" --max-depth 5 --max-nodes 1000
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json repair "$MOVED_PROJECT"
```

扫描仅在明确 roots 内访问，不跟随符号链接；预算按访问目录数计算，包括没有项目的目录。结果区分未启用、已启用或已有锚点但漏登记、冲突和已登记；不写身份或中央。中央不可用时仍返回本地候选及缺口，revision 为 null。目录名、Git 地址和历史路径均不能替代锚点。

移动并改普通内容不改变身份。repair 要求锚点相同且原定位已经不存在；原路径仍存在时视为副本冲突，不自动选权威。独立副本应先按明确身份处理流程处理其锚点；扫描不会重新发号。多 worktree 不在 P1 范围内。

## 关系、查询和注销

```bash
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json relation add contains "$PARENT_ID" "$CHILD_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json relation add related "$A_ID" "$B_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json relation list "$A_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json relation remove related "$A_ID" "$B_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json query list
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json query show "$WORKFLOW_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json query subtree "$WORKFLOW_ID"
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json unregister "$WORKFLOW_ID" --reason "停止登记"
```

contains 底层为 DAG、禁止环；P1 新增操作限单父。related 对称、允许环、不扩展子树。membership 由 active 状态派生，不单独存储。注销只写墓碑，不删除项目或其他节点；show、relation list 和导出仍能追溯保留的关系。活动列表、子树及旧 SQLite 汇总投影排除墓碑。

列表最多 100 项，子树最多 100 节点、3 层；可以调低预算，超限会带 truncated/gaps。查询按稳定顺序输出，观测时间与可达缺口只在结果中，不回写。SQLite 读取可能建立 WAL/SHM 控制副文件，这不属于登记事实更新。

`--json` 使用 `aw-global-registry-result/1` envelope：command/status/registry_id/revision/data/warnings/truncated/gaps 始终存在。revision 来自已读取快照；不可用时为 null。退出码 0 为完整成功，1 为带缺口的部分结果，2 为失败或无可用结果。JSON 写 stdout，错误诊断写 stderr；参数解析错误沿用用法提示。多项目 reconcile 分别执行并返回成功项与失败缺口，不承诺跨项目事务。

## 诊断、备份和恢复

```bash
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json doctor
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json backup
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json export
python3 -B "$SKILL_ROOT/scripts/frontier/global_registry_cli.py" --json restore "$SQLITE_BACKUP"
```

新建中央目录为 0700，配置/库/备份/导出为 0600；doctor 报告既有权限异常，不自动 chmod。备份是 SQLite 一致性快照，JSON 是带身份、版本、路径历史、墓碑事件和关系的只读导出，P1 不提供 JSON 导入或旧网络迁移。

恢复前停止旧版本和手工 SQL 写入。当前包的全局及旧 SQLite 入口共享恢复锁；恢复核对 registry_id、schema、完整性和外键，把原配置/数据库/WAL/SHM 留在 quarantine，再切换。健康目标的 revision 单调递增；损坏/丢失目标的原 revision 无法证明，只能基于备份及恢复记录继续。恢复中断时 `.restore-pending.json` 会阻止新写入，保留现场，核对原备份后重新 restore。不要手工删除该标记绕过保护。

配置存在但数据库丢失时不静默重建，可从匹配备份恢复。整个中央丢失时，显式 init 后 reconcile 只能从锚点补身份和当前路径；旧人工关系、墓碑、历史时间不能重建。项目与中央双丢失且无备份时不可恢复。备份默认使用唯一文件名保留，需用户按自身保留策略清理，不自动删除历史。

回退程序前停写并保存备份/导出。旧 connect/join/restore_membership 不作为全局写入口；旧 leave 在全局库返回 partial 并禁用本地关联，中央删除回滚，真正注销用 unregister。旧独立网络保持原行为。P1 不承诺真实断电、网络文件系统、跨设备、多用户或远程同步。
