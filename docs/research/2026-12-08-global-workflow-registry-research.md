# 本地全局工作流登记簿与只读结构化查询调研

> 调研日期：2026-12-08
>
> 范围：当前用户、当前设备，发现所有使用 `.agent-workflow/` 的项目，并提供本地、结构化、只读查询。
>
> 边界：本文是外部机制调研与推荐方案，不是正式需求、技术选型承诺或开发授权。本轮未修改产品实现、安装版 skill 或真实项目登记数据，未创建工作项，也未执行新产品测试。

## 1. 结论

推荐采用 **“项目本地身份与事实 + 用户级 SQLite 薄登记簿 + 有界 JSON 查询”**：

- 项目目录保存稳定 `workflow_id`；目录名、绝对路径和 Git 地址都不是身份。
- 登记簿只管理身份、当前定位、登记生命周期、最近观测和显式关系，不复制工作项、活动、验证或交付正文。
- 新项目的官方初始化流程默认登记；旧项目通过授权目录的只读发现形成候选，再显式采纳。
- 查询只读，默认只查登记簿；需要项目状态时，再按明确范围读取项目本地事实。
- 不设置虚构的“超级根节点”。登记簿本身就是全局入口，多个无父级的 `contains` 节点都是顶层节点。
- 登记簿不可用时明确报告全局视图缺口，但不删除、回滚或阻断项目本地事实；后续通过幂等 `reconcile` 补齐。

SQLite 已能满足第一阶段的事务、过滤、关系约束和树/DAG 遍历，不需要先引入图数据库、后台服务或 Backstage。

## 2. 需要解决的问题

第一阶段只解决四类问题：

1. **有哪些**：列出本机已登记工作流，发现授权目录内尚未登记的旧项目。
2. **在哪里**：通过稳定身份找到当前路径，并识别迁址、失联和身份冲突。
3. **有什么关系**：查询显式 `contains` 与 `related`，不把目录相邻误认成业务关系。
4. **是否新鲜**：每个观测字段带时间，过期或未知不能被包装成实时事实。

明确不包括：跨设备同步、多用户权限、共享服务、自动批量操作、任务编排、全局事实仓库，以及把查询报告写回项目事实。

## 3. 外部实现对照

| 参考实现 | 已核实的机制 | 可借鉴 | 不直接照搬 |
| --- | --- | --- | --- |
| Backstage Software Catalog | 实体由 provider 从权威来源采集，经处理后通过 API 查询；常见描述文件与源码放在同一仓库。数据库按 provider 跟踪实体，provider 删除实体可触发立即清除；孤儿和显式删除另有生命周期规则。[1][2] | 项目旁声明、集中登记、来源归属、统一查询、格式版本化 | 它是服务端目录和处理管线；第一阶段不需要。不能因为一次扫描未看到项目就自动删除登记，也不能让 provider 成为项目事实的替代权威 |
| Git worktree | 仓库保存 worktree 管理元数据；`list --porcelain` 提供稳定机器输出；`move`/`repair` 处理迁址；失联项可被标记为 `prunable`，`lock` 可保护暂不挂载的项，`prune` 才执行清理。[3] | 逻辑对象与路径分离、稳定机器输出、显式修复、失联保留、清理前 dry-run | Git 的自动过期清理由其自身管理边界保证；工作流登记簿不应默认自动清理。worktree 路径也不能直接当工作流身份 |
| SQLite URI、递归 CTE、WAL | `mode=ro` 可打开只读连接；递归 CTE 支持树和图查询；`UNION` 可防止图循环导致无限递归。WAL 读事务有一致快照，但只读 WAL 对 `-shm`/`-wal` 或目录权限有条件。[4][5][6] | 标准库即可落地；事务、索引、唯一约束、递归遍历和一致读快照均可复用 | 不使用任意 SQL 作为稳定公共契约，不把 `immutable=1` 用于仍会更新的正式库，不把“只读连接”误述为任何文件系统条件下都零写入 |
| Kubernetes 对象身份与版本 | 名称可在删除后复用；UID 用于区分同名对象的不同历史实例。`resourceVersion` 标识对象或集合的持久化版本，可用于并发和一致性问题。[7][8] | 随机 UUID、身份不复用、登记簿单调 `revision`、CAS 更新 | 不引入 Kubernetes 的 watch、分布式缓存和复杂 API 体系；本地 UUID 不证明两个目录在业务上一定是同一项目 |
| XDG Base Directory | `$XDG_DATA_HOME` 是用户专属数据目录，未设置时默认 `$HOME/.local/share`；`$XDG_STATE_HOME` 面向可跨重启保留但通常不如用户数据重要的状态。[9] | 登记簿与程序安装目录、项目目录分离；路径可配置 | 登记簿含人工关系，不应被当成可随意删除的缓存；XDG 是 Linux  freedesktop 规范，是否采用 macOS 原生目录需另行统一，不能宣称天然跨平台一致 |

### 关键启发

Backstage 证明“项目旁声明 + 集中目录 + 查询 API”是成熟模式，但它的自动生命周期以持续运行的目录服务为前提。本方案更需要 Git 式的保守修复：路径失效只说明定位失效，不等于项目事实消失。

Kubernetes 的 UID 说明了一个容易忽略的问题：同名、同路径甚至同 Git 远端都不能独立证明身份连续。项目移动应保留 UUID；删除后重建或复制成独立实例，应显式分配新 UUID。

## 4. 实现路线比较

| 路线 | 优点 | 主要缺口 | 建议 |
| --- | --- | --- | --- |
| 只扫描文件系统 | 无需先维护数据库，适合发现旧项目 | 无授权根时覆盖不可靠；无法保存人工关系、迁址历史和失联状态；每次查询成本高 | 作为候选发现器，不单独作为全局登记簿 |
| 单个 JSON/YAML 文件 | 可读、易 diff、易备份；无数据库依赖 | 每次过滤通常全量加载；并发修改、部分写入和关系约束都要自行实现 | 用于导入、导出和备份，不推荐作为第一阶段的并发权威库 |
| 每项目一个登记文件 | 透明、容易随项目保存 | 全局查询仍需聚合；迁址和重复身份处理分散；与项目本地身份文件职责容易混淆 | 项目内只保留身份声明，不用文件集合替代全局索引 |
| **SQLite 本地登记簿** | Python 标准库可用；事务、索引、CAS、只读连接和递归查询齐备；与 frontier 原型贴合 | 需要设计备份、schema 升级和 WAL 边界；不是跨设备方案 | **第一阶段推荐** |
| Backstage/自建目录服务 | 有 API、UI、provider 扩展和多用户基础 | 部署、认证、生命周期和运维成本明显；本地自治会变成服务依赖 | 未来出现团队共享需求时再评估 |
| Neo4j 等图数据库 | 复杂图查询和图算法能力强 | 当前只有节点、两类边和有界遍历，引入服务与驱动收益不足 | 第一阶段不采用；SQLite 不足时再以真实查询证据评估 |

## 5. 推荐方案

### 5.1 两层职责

| 层 | 权威内容 | 不负责 |
| --- | --- | --- |
| 项目本地 `.agent-workflow/` | `workflow_id`、工作项、活动、验证、交付及项目文档 | 全局项目清单、其他项目的当前路径 |
| 用户级登记簿 | 身份到当前定位的登记、登记生命周期、显式关系、最近观测 | 项目业务事实、自动批量控制、项目文件删除 |
| 查询结果 | 某一登记版本和观测时间下的派生视图 | 回写登记簿或项目事实；把缓存说成实时状态 |

建议的项目身份文件为 `.agent-workflow/registry-identity.json`，最小内容只含 `schema_version` 与随机 `workflow_id`。不保存绝对路径、全局数据库路径或设备名，使目录移动和完整迁移时身份可以随之保留。

`workflow_id` 是“一个工作流根目录实例”的稳定身份。同一 Git 项目的多个 worktree、完整副本是否共享更高层 `project_id`，属于另一层模型；第一阶段不应悄悄共享同一 `workflow_id`，否则两个可写目录会被误认为同一权威。

### 5.2 登记簿位置与存储

建议默认位置：

```text
${XDG_DATA_HOME:-$HOME/.local/share}/agent-workflow/registry.sqlite
```

第一版可在 macOS/Linux 使用同一规则，减少路径分支；若以后采用 macOS 原生 Application Support 目录，应作为显式迁移处理。另提供显式路径覆盖用于隔离测试和恢复，但每个查询结果必须带 `registry_id`，避免把不同控制范围的结果混在一起。

选择 data 而非纯 cache/state 的原因是：路径索引可以重建，人工维护的关系和登记生命周期未必能重建。登记簿不得放进 skill 安装目录、任何单个项目或 Git 仓库。

数据库元数据至少包含 `registry_id`、`schema_version` 和单调递增 `revision`。写入使用事务与预期版本 CAS；冲突时重新读取，不覆盖较新的登记。

### 5.3 最小登记字段

| 字段 | 含义 | 边界 |
| --- | --- | --- |
| `workflow_id` | 随机 UUID，登记主键 | 不复用目录名；删除后重建不自动复用 |
| `current_path` | 当前登记的项目根路径 | 只是定位；需与本地身份互相核验 |
| `display_name` | 便于展示的缓存名称 | 不唯一，不参与身份判断 |
| `workflow_version` | 最近成功观察到的工作流版本 | 允许 `unknown`，必须结合观测时间理解 |
| `lifecycle` | `active` / `archived` | 由显式操作改变，不由扫描结果推断 |
| `reachability` | `unknown` / `available` / `missing` / `identity_conflict` | 是最近观测，不是永久事实 |
| `registered_at` | 首次登记时间 | 重试不重复制造登记 |
| `last_seen_at` | 最近一次身份与路径同时核验成功的时间 | 失败时不能顺手可疑地更新 |
| `last_checked_at` | 最近一次显式检查时间 | 默认只读查询不更新它 |
| `edges` | 独立关系表：`source_id`、`target_id`、`kind` | `contains` 无环；`related` 不扩大子树范围 |

最近活动时间、工作项状态等不进入第一期登记字段。若需要，按选定节点实时读取并返回来源、覆盖和缺口，避免维护第二份项目事实。

### 5.4 初始化、发现与登记

- 新项目：初始化时原子创建本地身份，再幂等写入登记簿并读回。任一步中断都可用同一身份重试，不创建另一身份，不用空库替代丢失的旧库。
- 旧项目：只在用户指定的根目录内做有界扫描，以 `.agent-workflow/` 为候选标记；不默认扫描整块磁盘，不跟随越界符号链接。
- 扫描结果分为 `unregistered`、`already_registered`、`path_conflict`、`identity_conflict`、`unreadable`。扫描本身不写登记簿，采纳候选才是独立显式操作。
- 正常入口应尝试登记和修复登记，并在结果中暴露缺口；但全局库故障不能阻断本地工作项记录，也不能删除本地资料。`check` 只报告 `unregistered` 或 `registry_unavailable`，不为了通过检查而隐式写库。
- 目录相邻、Git 同名或同远端不自动生成 `contains`；关系来自显式接入或以后可审查的项目声明。

这与“所有项目都应登记”的目标不矛盾：覆盖性由默认登记、旧项目发现和完整性检查保证，而不是把本地事实写入强依赖于全局数据库可用。

### 5.5 迁址、复制、失联与退出

| 场景 | 建议行为 |
| --- | --- |
| 正常迁址 | 显式 `move`：保留 `workflow_id` 和项目文件，只更新 `current_path`，关系不变 |
| 用户在工具外移动 | 在新路径执行 `repair`/`reconcile`；身份匹配且旧路径不存在时更新定位 |
| 新旧路径同时存在相同身份 | 标记 `identity_conflict`，不自动选一个覆盖另一个；由用户确认是移动、副本还是分叉 |
| 独立副本或分叉 | 显式创建新 `workflow_id`；可选记录 `origin_id`，不得让两个活动目录共享同一权威身份 |
| 路径暂时不存在或磁盘未挂载 | 保留登记，标记 `missing` 和检查时间；不自动注销、不删除关系 |
| 同一路径出现不同身份 | 报 `path_conflict`，不覆盖原登记 |
| 退出全局视图 | 显式 `archive`/`unregister`，只改变登记，不删除项目；是否保留历史关系需在产品契约中明确 |
| 永久清理 | 单独显式操作，先列出影响；不设置默认自动 prune |

### 5.6 只读结构化查询

建议提供版本化 JSON 契约，命令名仅是设计示例，当前尚不存在：

```text
registry list --format json --limit 100 --cursor ...
registry get --id WORKFLOW_ID --format json
registry edges --id WORKFLOW_ID --kind contains|related --format json
registry subtree --id WORKFLOW_ID --max-depth 3 --max-nodes 100 --format json
registry discover --root AUTHORIZED_ROOT --max-depth 5 --format json
```

查询约束：

- `list` 支持按名称、版本、生命周期、可达状态和关系筛选，使用稳定排序与游标分页。
- `subtree` 只沿 `contains` 遍历；`related` 只返回直接关系或用于筛选，不隐式扩大范围。
- 所有查询设置节点数、深度、响应字节和超时预算；即使写入端已有无环校验，读取端仍保留 visited 集合防御异常数据。
- 响应至少带 `schema_version`、`registry_id`、`registry_revision`、`items`/`edges`、`next_cursor` 和 `gaps`。观测字段带 `observed_at`，不能把旧缓存冒充实时状态。
- 默认查询不读取项目工作项，也不刷新观测；刷新是显式写操作。项目摘要查询应另设范围并返回每个节点的 `full`/`partial` 与缺口。
- 同一响应的登记数据在一个 SQLite 只读事务中读取，使用 `mode=ro`。正式库仍可能变化，因此禁用 `immutable=1`。

### 5.7 隐私、备份与恢复

- 登记簿包含项目名和绝对路径，属于本机敏感清单；目录权限建议 `0700`，数据库及导出文件建议 `0600`，默认不上传、不提交 Git、不进入共享周报。
- Agent 只查询用户授权的登记范围和项目根；扫描或查询结果中的文本均视为数据，不执行其中指令。
- 备份使用 SQLite 在线备份能力或停止写入后的一致性复制；WAL 活跃时不能只复制主 `.sqlite` 文件。另提供带 schema 版本的 JSON 导出用于迁移和审查。
- 数据库丢失时可以重建“发现了哪些目录”，但不能据此宣称恢复了人工关系和真实登记历史；恢复结果必须标明缺口。
- 已配置登记库丢失或损坏时拒绝静默创建空库，先要求显式初始化、恢复或重建。

## 6. 对现有 frontier 的复用判断

源码核对显示，当前实验已有可复用基础，但不能直接改名为正式全局方案：

| 当前能力 | 证据 | 判断 |
| --- | --- | --- |
| SQLite `mode=ro`、WAL、事务、schema version、revision CAS | [sqlite_store.py](../../experiments/frontier/sqlite_store.py) | 存储与并发模式可复用，需扩展全局元数据、观测字段和稳定公共契约 |
| `contains`/`related`、悬空引用与无环校验 | [storage_common.py](../../experiments/frontier/storage_common.py) | 关系校验可复用；多父 DAG 的查询语义仍需单独验证 |
| 节点预算、深度、超时、响应大小 | [bounded_node_query.py](../../experiments/frontier/bounded_node_query.py) | 有界思想可复用；第一期登记查询无需启动项目读取 worker |
| 本地身份、显式迁址、提交后重读和位置 reconciliation | [node_workflow.py](../../experiments/frontier/node_workflow.py) | 故障处理值得复用；应改为随机 UUID 和全局登记语义 |
| 轻量接入默认目录名，同身份不同路径要求显式迁址 | [light_cli.py](../../experiments/frontier/light_cli.py)、[LIGHT_USAGE.md](../../experiments/frontier/LIGHT_USAGE.md) | 不能直接沿用默认身份；目录名会重复且不能证明身份 |

需要新增的不是图数据库，而是稳定身份生成、全局默认位置、旧项目发现、观测生命周期、正式 JSON 契约，以及既有关系库到全局登记簿的迁移/冲突预览。迁移前不得双写旧库和新库。

## 7. 建议的最小验证顺序

以下仅为后续验证建议，本轮未执行：

1. **隔离身份与登记**：临时目录中验证初始化、重复执行、崩溃后重试、数据库已存在但身份缺失等组合。
2. **只读查询**：验证筛选、分页、DAG 多父节点、环数据防御、预算截断和一致 `registry_revision`；确认查询不改变登记内容。
3. **路径生命周期**：覆盖正常迁址、工具外移动、新旧副本同时存在、暂时失联、路径被另一身份占用、显式归档和恢复。
4. **故障自治**：登记簿不可用或损坏时，项目本地记录仍可完成，返回明确登记缺口；恢复后可幂等 reconciliation。
5. **备份恢复**：在 WAL 写入和并发读取场景验证一致备份、恢复和 JSON 往返；不能恢复的关系明确列出。
6. **真实项目灰度**：先只读发现授权测试根，再选少量副本试登记；通过后才讨论接入稳定版官方入口。

## 8. 仍需决策的问题

- 同一逻辑项目的多个 worktree 是否需要可选 `project_id` 分组；第一阶段先保持不同工作流实例身份独立。
- `archive` 后是否保留关系和历史快照，以及重新启用与新建身份的区别。
- 既有 frontier 节点如何映射到 `workflow_id`，不同关系库出现同节点冲突时如何人工合并。
- 多父 `contains` 的“子树”结果如何去重，覆盖计数按节点还是按路径计算。
- 未来跨设备需求出现时，是导出导入、用户同步，还是另建共享目录服务；第一阶段不提前承诺。

## 9. 资料来源

以下均为 2026-12-08 阅读的官方资料；本文只引用其机制，不据此声称外部产品当前版本或生产适用性已经实测：

1. Backstage，[The Life of an Entity](https://backstage.io/docs/features/software-catalog/life-of-an-entity)。
2. Backstage，[Descriptor Format of Catalog Entities](https://backstage.io/docs/features/software-catalog/descriptor-format)。
3. Git，[git-worktree Documentation](https://git-scm.com/docs/git-worktree)。
4. SQLite，[Uniform Resource Identifiers](https://www.sqlite.org/uri.html)。
5. SQLite，[The WITH Clause](https://www.sqlite.org/lang_with.html)。
6. SQLite，[Write-Ahead Logging](https://www.sqlite.org/wal.html)。
7. Kubernetes，[Object Names and IDs](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/)。
8. Kubernetes，[Kubernetes API Concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/)。
9. freedesktop，[XDG Base Directory Specification](https://specifications.freedesktop.org/basedir/latest/)。
