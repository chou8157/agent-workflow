# 三路线统一实验契约（原型）

本目录只用于隔离实验，不是稳定产品接口。三条路线分别位于 `scan_route/`、`json_route/`、`sqlite_route/`。每个路线实现 `route.py` 中的 `Route` 类，使用 Python 标准库；测试可以使用现有 pytest。

## 统一对象与身份

- 项目根下 `.agent-workflow/registry-identity.json` 至少含 `schema_version: 1` 和随机 UUID 字符串 `workflow_id`。
- 项目本地事实写入 `.agent-workflow/local-facts.jsonl`，不得由全局查询改写。
- 扫描路线把生命周期和出边保存在各项目身份文件中，没有中央权威登记簿；可以生成派生视图，但缓存不得成为权威。
- JSON 路线使用 `CONTROL/registry.json` 作为唯一中央权威，必须有跨进程锁、原子替换、schema 校验和单调 revision。
- SQLite 路线使用 `CONTROL/registry.sqlite` 作为唯一中央权威，必须有事务、唯一约束、WAL、只读查询和单调 revision。
- 中央登记簿只存身份、定位、展示名、版本、生命周期、可达观测和显式关系，不复制项目事实。
- `contains` 允许无环多父 DAG，禁止自环和环；`related` 可成环，不参与子树展开。

## Route 公共接口

所有路径参数均接受 `pathlib.Path`。错误应显式抛出 `ValueError`/`OSError`，不得静默覆盖或重建已有权威。

```python
Route(control_dir)
create_project(project, workflow_id=None) -> dict
register(project) -> dict
discover(roots, max_depth=5) -> dict
repair(project) -> dict
add_edge(source_id, target_id, kind, roots) -> dict
archive(workflow_id, roots) -> dict
list(roots, limit=100, cursor=None) -> dict
subtree(workflow_id, roots, max_depth=3, max_nodes=100) -> dict
local_write(project, text) -> dict
backup(destination, roots) -> dict
```

语义：

- `create_project` 幂等创建本地身份；中央路线同时登记。已有身份不得改变。
- `register` 是旧项目候选的显式采纳，可补缺身份；`discover` 本身不得修改任何身份或中央登记。
- `repair` 根据本地身份修复迁址。相同身份同时出现在多个活动路径时必须报告冲突，不能任选一个。
- `list` 返回 `schema_version`、`registry_id`、`registry_revision`、`items`、`next_cursor`、`gaps`。中央路线 revision 为整数；扫描路线使用确定性的视图内容摘要。分页排序稳定，limit 有上限。
- `subtree` 只沿 `contains`，返回去重节点、边、截断或冲突 `gaps`；即使写入端校验无环，读取仍用 visited 防御。
- 默认 `list`/`subtree` 不修改任何权威文件，也不刷新观测。
- `local_write` 在登记簿不存在、损坏或不可用时仍能保存当前项目本地事实。
- `backup` 必须生成一致性备份或明确标记扫描路线只能导出派生视图，不能声称恢复分布式项目原件。

## 必须实测的场景

1. 初始化、重复初始化、旧项目发现和显式登记。
2. 正常迁址、工具外迁址、同身份双路径、同路径不同身份、独立副本新身份。
3. 多父 DAG、环拒绝、related 环、分页、稳定排序、节点/深度预算和查询只读。
4. 至少 8 个真实并发进程创建不同项目，最终不得丢登记；同身份竞争不得产生双身份。
5. 在原子替换或事务提交前实际杀死写入进程，旧权威保持可读且可重试；提交后结果不确定时必须重读，不盲重试。
6. 登记簿缺失、空文件、损坏、权限/锁冲突时显式报错，不自动创建空权威；本地事实写入仍可完成。
7. 中央路线备份后恢复并核对身份、边和 revision；扫描路线验证导出内容并明确恢复缺口。
8. 至少 100 个项目的批量构建与重复查询实测，记录耗时、文件大小、实现规模和限制；不得把微基准当作生产性能承诺。

## 实验边界

只允许操作 pytest 临时目录或 `/private/tmp` 的专属实验目录。不得读取或写入真实外部项目，不修改稳定版、安装版和 `experiments/frontier/`。故障注入证明软件内断点行为，不等同于真实断电、整盘故障或跨设备验证。
