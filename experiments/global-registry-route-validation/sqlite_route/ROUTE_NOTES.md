# 路线 C 实验记录：本地身份 + SQLite 中央登记簿

日期：2026-12-08。范围仅限 `sqlite_route/`；没有修改共享契约、其他路线、frontier、稳定版或安装版，也没有访问真实外部项目。

## 实现与故障边界

- `Route` 完整实现统一接口。项目根 `.agent-workflow/registry-identity.json` 保存随机 UUID；`local-facts.jsonl` 只追加本地事实，不访问中央库。
- `CONTROL/registry.sqlite` 是内容、身份、关系和 revision 的唯一中央权威。`.registry-initialized` 只防止已初始化实例在数据库缺失时被静默重建，`.registry-init.lock` 只串行化首次初始化；两者不保存项目或关系副本。
- 写事务使用 `BEGIN IMMEDIATE`、`synchronous=FULL`、WAL、身份/路径唯一约束和外键。只有实际变化才增加 revision；重复创建和重复加边保持幂等。
- `contains` 写入时检查自环和环，允许多父 DAG；读取再以 visited 去重。`related` 可成环且不展开。
- `list/subtree` 使用 URI `mode=ro` 和读事务；分页由路径、UUID 和 revision 构成稳定游标。查询不刷新观测，也不改权威字节。
- 未初始化 control 的 `discover/list` 返回 revision 0 的空中央视图，不创建数据库。一旦完成初始化，数据库缺失、空文件、损坏、权限或锁冲突均显式失败；本地事实写入仍可完成。
- 迁址只在旧路径不存在时更新；同身份双活动路径、同路径不同身份均拒绝。归档保留节点和关系。
- 备份使用 SQLite 标准库在线 backup API。恢复测试把备份复制到新的 control，逐行核对 meta、项目、关系、revision 和 `integrity_check`。

## 实际命令与结果

| 命令 | 实际结果 | 覆盖内容 |
| --- | --- | --- |
| `cd experiments/global-registry-route-validation/sqlite_route && python3 -m pytest test_route.py -q` | **14 passed in 3.58s** | 全部专项场景 |
| `python3 -m pytest experiments/global-registry-route-validation/tests/test_routes.py -q -k sqlite_route` | **9 passed in 1.08s**。此前唯一失败来自公共 worker 把 `Barrier.wait()` 的合法序号 0 误判为失败；主流程修复后已复跑通过 | 公共黑盒契约，含真实 8 进程 |
| `python3 -m pytest experiments/global-registry-route-validation/tests/test_fusion.py -q -k sqlite` | **2 passed in 0.08s** | 扫描发现 + SQLite 单一写入；停写后的 JSON → SQLite 迁移隔离 |
| `python3 experiments/global-registry-route-validation/benchmark.py sqlite_route --projects 100 --repeat 20 --output /private/tmp/sqlite-route-benchmark.json` | **exit 0** | 100 项目、99 条 contains 边、20 次重复 list/subtree 和备份 |
| `python3 -m py_compile .../route.py .../test_route.py` | **exit 0** | Python 3.8 语法编译 |
| `git diff --check -- experiments/global-registry-route-validation/sqlite_route` | **exit 0** | 空白错误检查 |

专项中的 14 项包含参数化后的真实场景：8 个 spawn 进程创建不同项目后保留 8 个 UUID、revision=9；8 个进程竞争同一项目后只有 1 个 UUID、1 条中央记录、revision=2。提交前真实 SIGKILL 保留旧快照并可重试；提交后 SIGKILL 先重读确认结果，再做幂等调用。缺失、空文件、损坏、chmod 0 和真实 SQLite 写锁均单独执行。备份测试同时运行独立写者进程。

## 100 项目实测

环境：本机 macOS、Python 3.8.3、SQLite 3.31.1、x86_64；全部数据位于临时目录。

| 指标 | 实测值 |
| --- | ---: |
| 创建 100 项目并写入 99 条边 | 0.513445 s |
| 全量 list，20 次平均 / 最小 / 最大 | 19.832 / 18.633 / 24.574 ms |
| 100 节点 subtree，20 次平均 / 最小 / 最大 | 23.210 / 19.184 / 44.085 ms |
| 在线备份 | 55.031 ms |
| 中央 control 文件总量（不含备份） | 122,880 bytes |
| 备份文件 | 90,112 bytes |
| 本地身份文件合计 | 11,000 bytes |
| 实现规模（route.py + `__init__.py`） | 633 行 |
| 专项测试规模 | 408 行 |

这是单本机微基准，不是生产 SLO。每次查询还扫描调用方提供的 roots 来生成冲突 gaps，因此耗时随目录扫描规模增长；没有把结果缓存伪装成实时事实。

## 实现成本与项目接入影响

实现成本为**中等偏高**：无第三方运行依赖，但需要长期维护事务、故障恢复、游标兼容、图约束和迁移测试。原型与专项合计约千行，明显高于只读扫描；主要成本来自可靠性而不是 SQLite 建表本身。

若后续获批接入稳定版，需要新增项目身份生成/保留规则、初始化与旧项目显式登记入口、迁址修复命令、全局查询 CLI、归档和备份恢复流程，并在创建/升级/记录入口接入登记钩子。现有项目必须走 discover → register，不能批量静默改身份。登记簿不可用时本地记录继续工作，但全局视图要明确报告缺口。

本实验本身只新增隔离文件，对当前稳定功能、真实项目和安装版的运行影响为**零**；上述接入影响是未来实施范围，不是已经完成的改动。

## 限制与产品化前决策

- 当前同身份双路径按冲突处理，不能直接表达同一工作流同时存在多个 git worktree；若需要并行 worktree，应增加 checkout 实体或分组键，不能放宽身份唯一约束。
- WAL 和强杀验证只覆盖单机本地文件系统；不支持把数据库直接放网络共享盘，也未证明真实断电、整盘损坏或跨设备一致性。
- `reachable` 是显式写入时的观测，不是永久实时状态；只读查询只通过 roots 扫描补充冲突和扫描缺口。
- 调用方传入 roots 即为扫描范围，原型没有用户级授权白名单、后台服务、跨机器同步、超级根节点或图数据库。
- 整个 control 目录同时丢失后，原型无法区分“全新实例”和“权威灾损”；产品化需要配置记录和恢复流程，不能依赖目录是否还存在判断灾难。
- 恢复目前是显式文件恢复实验，不是稳定的一键恢复 API；上线前需补充停写、目标保护、校验和回滚流程。
