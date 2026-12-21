# 3B 实施、独立对照与审查

日期：2026-12-03；未修复基线 b26caa4；继续 fix-phase1-capability-init-20261202。

## 基线与测试误报

- 最初 57 failed / 51 passed 不作为采用基线：其中 SQLite 首次读取创建 WAL/SHM 的数据库自身行为被误计为报告写入，另有来源别名测试引用不存在的夹具 README。
- 先让 SQLite 完成一次正常 aggregate，固定辅助文件后的快照；来源别名改为实际存在且会读取的工作项 `.state.json`。原始日志全部保留，未清洗失败。
- 采用 `3b-baseline-final.log`（历史文件，已清理）：同一报告集合 **45 failed / 63 passed**。失败包括 file/log 冲突、保存时机和新增硬链接拒绝契约；不等于 45 个独立漏洞。硬链接原子替换本身不会截断原文件，拒绝属于防误用约束。
- 第一轮修复联合交付及两个报告测试 **291 passed**；补充最终写前变化、辅助文件实际目标、离线/缺身份等后 **329 passed**。最终集合以整体回归记录为准。

## 实现和兼容

- `_outside` 保护 source-root、已读 sources、file 数据和锁、log 整个专用目录及四个资料文件实际目标、SQLite 数据与三个辅助路径。核对路径及已存在文件身份，不连接数据库或扫描额外目录。
- `write_report` 保留两个位置参数；业务入口传 source_root/registry/sources。创建目录前预检，仍使用同目录 mkstemp → flush/fsync → replace → finally 清理，replace 前复核原始请求路径和保护上下文。
- light_report CLI 仍只有 output/stdout、默认 subtree；light_cli report 具有 self/subtree 及 output/save/stdout。没有为测试增加不存在的 CLI 参数。
- `--save` 在创建独立临时目录前补全上下文检查。self 不连接关系库；缺 backend 的合法旧身份按 file，不改写身份。
- file/SQLite 相邻输出、正常输出别名、已有报告替换、旧二参数 API、无身份/损坏身份/离线关系库、服务逻辑定位值均有正常对照。

## 独立操作证据

`3b-independent-results.json`（历史文件，已清理）（从原始 stdout 提取，命令元数据另存 `3b-independent.json`（历史文件，已清理））使用仓库外 cwd、无 PYTHONPATH、临时夹具和真实子进程，对照旧版与当前源码：

| 场景 | 旧版 | 当前源码 |
| --- | --- | --- |
| light_report 输出到 file 数据、log snapshot | 退出 0，目标改变 | 退出 2，目标不变 |
| light_cli self 输出到 file 锁、log 锁 | 退出 0，目标改变 | 退出 2，目标不变 |
| light_cli subtree 输出到 SQLite 数据 | 退出 2，目标不变 | 退出 2，目标不变 |
| light_cli self 输出符号链接指向 SQLite | 退出 2，目标不变 | 退出 2，目标不变 |
| 以上每组正常外部报告 | 全部退出 0 | 全部退出 0 |

各组节点正文哈希不变。这证明给定输入及本机环境的输出保护，不证明真实服务、所有文件系统或竞争时序。

## 审查发现及修正

- checker 对导航 README 的旁置 JSON 使用 exists 会漏掉悬空链接；补例先失败，改为同时检查链接后通过。目录链诊断路径统一保留 `.agent-workflow/` 前缀。
- 归档正文只移动不改字节，保留其硬链接正常用途；仍拒绝要改写的 JSON 多硬链接。与发布只读草稿元数据的兼容约束一致。
- 首版 O17 将 abspath 的词法折叠用于实际解析，误处理“符号链接/../文件”；补例失败后改回 Path.resolve 的实际路径语义。file/log locator 保持其 store 的 abspath 约定，SQLite 保持 resolve 约定。该失败属于本轮实现审查发现，不计入旧版缺陷数。
- 初次组合包测试遗漏新项目节点 init，三例失败；补齐夹具后，API 探针未带 -B 生成缓存导致包哈希失败。探针按执行约束加 -B 后三后端 **3 passed**，产品及构建协议未为夹具错误扩改。

## 限制

未修改 node_workflow、任何 store、状态格式、审批规则或版本。输出复查只阻断测试注入的可见变化，不保证检查后竞争窗口、断电或来源事实时效。辅助路径保护不代表已验证锁被覆盖的并发后果。未知外部资料仍无法自动识别；服务数据库测试与远端 CI 另列缺口。
