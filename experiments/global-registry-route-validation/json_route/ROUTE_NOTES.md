# 路线 B：本地身份 + JSON 中央登记簿实测说明

## 结论

本目录已实现隔离原型，`CONTROL/registry.json` 是唯一中央权威，项目身份和本地事实仍保存在项目内。专项 20 项、公共黑盒 `json_route` 9 项均实际通过；公共 8 进程用例也在共享测试修正 `Barrier.wait()` 序号 0 的误判后通过。

该结果证明当前原型满足统一实验契约，不代表已完成稳定版接入或生产验收。

## 公共 API 对齐

- `discover` 返回契约要求的 `items`，同时保留额外字段 `candidates`。
- `repair(project, roots=None)` 可直接按契约单参数调用，默认只扫描项目父目录；额外 `roots` 用于显式扩大扫描范围。
- `subtree` 返回 `items`，同时保留兼容专项断言的 `nodes`。
- `backup(destination, roots)` 的 `destination` 是单个备份文件；另有显式 `restore` 接口。
- 列表项提供 `current_path`、`reachability`；位置冲突通过 `gaps` 报告，查询不修改权威文件。

## 实际命令与结果

环境：Darwin 24.0.0 arm64，Python 3.8.3，pytest 8.3.5。所有文件和进程实验均使用 pytest 临时目录。

专项测试：

```bash
python3 -m pytest experiments/global-registry-route-validation/json_route/test_route.py -q -s
```

```text
20 passed in 4.24s
JSON_ROUTE_100 {"build_seconds": 1.577776, "projects": 100, "registry_bytes": 34537, "registry_revision": 101, "ten_query_seconds": 0.373889}
```

公共黑盒：

```bash
python3 -m pytest experiments/global-registry-route-validation/tests/test_routes.py -k json_route -q
```

```text
9 passed, 18 deselected in 0.79s
```

## 契约场景与实测证据

| 场景 | 实际验证与结果 |
| --- | --- |
| 初始化、发现、登记 | 重复创建不改变身份、登记簿字节或 revision；发现只读，旧项目必须显式登记。 |
| 迁址与身份冲突 | 覆盖正常迁址、工具外迁址、同身份双路径、同路径不同身份、独立副本新身份。 |
| 图与只读查询 | 覆盖多父 `contains` DAG、自环/环拒绝、`related` 环、稳定分页、revision 变化、节点/深度预算和 visited 去重；查询前后登记簿字节及 mtime 不变。 |
| 真实进程并发 | 8 个 `spawn` 进程创建不同项目，最终 9 个项目（含种子项目）、revision 10，无身份或登记丢失；6 个进程竞争同一项目，最终只有一个身份和一条登记。 |
| SIGKILL | 在 `os.replace` 前杀进程，旧登记簿和 revision 保持，之后可重试；在替换后杀进程，重读确认新 revision 和边已生效，不盲目重试。 |
| 持久化故障 | 文件 `fsync` 或 `os.replace` 失败时旧权威保持且临时文件清理；目录 `fsync` 失败抛出 `CommitUncertainError`，重读确认已提交结果。 |
| CAS | 注入一次 revision 冲突后锁内重读并重试，最终只提交一次，revision 从 3 到 4。 |
| 显式故障与本地自治 | 登记簿缺失、空文件、损坏、schema 错误、权限失败、锁冲突均显式报错，不静默重建；这些中央故障下本地事实仍可写入。 |
| 备份恢复 | 备份到指定文件，恢复后项目身份、边、revision 与原件一致；默认拒绝覆盖，`replace=True` 才替换；篡改备份会触发 SHA-256 摘要错误。 |
| 100 项目微基准 | 顺序创建 100 个项目耗时 1.577776 秒；连续 10 次全量分页查询耗时 0.373889 秒；最终文件 34,537 字节、revision 101。 |

性能数字仅是本机、该数据形状下的微基准，不是生产性能承诺，也未测试大规模并发读写。

## 实现成本

- `route.py` 708 行，`test_route.py` 469 行，`__init__.py` 5 行，共 1,182 行；说明文档不计入实现规模。
- 运行时代码只使用 Python 标准库；测试依赖现有 pytest。
- 原型已经包含锁、重读/CAS、原子替换、schema/图校验、分页、备份恢复和故障语义，正式接入的主要工作在调用方与运维流程，而不是再增加登记簿格式。

## 项目接入影响

- 项目创建和旧项目登记入口需要创建或读取 `.agent-workflow/registry-identity.json`；现有项目通过发现后显式采纳，不能批量静默迁移。
- 需要确定中央 `CONTROL` 的部署位置、权限、备份和恢复责任人，并保证所有写入方使用同一锁与 revision 协议。
- 创建、登记、迁址修复、归档和关系维护入口需要接入该 Route，并处理冲突、锁超时和提交不确定错误。
- 全局列表和子树查询入口需要透传稳定游标、预算截断及 `gaps`，不能把冲突项目静默当作正常结果。
- 本地事实仍由项目自己保存，中央登记簿不复制业务事实；中央不可用时本地写入可继续。

因此接入面涉及项目生命周期、全局查询和备份运维，但不需改变本地事实的所有权。实际稳定版修改文件和兼容策略应在接入阶段按现有调用链单独核对。

## 限制

- 仅支持 POSIX 本机文件系统；`fcntl.flock` 方案未验证 Windows 或网络文件系统。所有写入方必须遵守锁，外部直接改写不受保护。
- 每次变更重写整个 JSON；单次写入随登记簿大小增长，连续批量创建还包含重复序列化成本。当前原型不适合直接推断为高并发或超大规模方案。
- SIGKILL 和函数故障注入只证明软件断点行为，不等同于真实断电、整盘故障或跨设备验证。
- 默认 `repair(project)` 只扫描项目父目录；工具外迁到其他地方时，需要显式提供授权 `roots`，否则可能无法发现目标或副本冲突。
- 本目录是实验实现，未修改稳定版、安装版或其他路线，也未进行提交、推送和发布。
