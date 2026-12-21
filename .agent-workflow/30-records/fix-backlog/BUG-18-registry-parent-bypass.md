# BUG-18 全局库兼容接入命令可增加第二个父级

| 定级 | 状态 | 发现及复现版本 | 修复版本 | 认领工作项 |
| --- | --- | --- | --- | --- |
| 必须修 | 已随版本发布 | 1.4.0-beta.2 | 1.4.0-beta.3（预发布） | `W-20261215-global-registry-evolution` |

## 问题与复现

在隔离 HOME 和临时中央库显式登记 A、B、C。通过全局 `relation add contains` 建 A → C，再尝试 B → C。全局入口拒绝第二个父级。改用同包 `light_cli.py connect --project C --parent B`，再执行 `relation list` 和 `doctor`。

预期全局库的两条用户入口均拒绝第二父级，原关系不变。实际兼容入口成功，C 可被两个父级汇总，诊断未报告此情况。仅针对全局库的单父操作约定，独立网络原有图模型不在此缺陷范围内。

## 根因与修复约束

[全局关系入口](../../../experiments/frontier/global_registry.py)在 `add_relation` 检查单父。[兼容入口](../../../experiments/frontier/light_cli.py)经 `node_workflow.join` 调用 [SQLiteRegistry.apply](../../../experiments/frontier/sqlite_store.py)，通用图校验允许无环多父。建议中央关系变更统一验证，拒绝时不得提前改项目配置。新增诊断保留已有多父边，交由用户处理。已发行旧程序需另行停写。

## 验收标准

- 对同一全局库分别覆盖全局及兼容命令、并发争抢和底层变更。第二父级写入失败，原边、锚点及 revision 不变。重复同一条边幂等。
- 存量多父有诊断，解除指定关系后可恢复正常。`related`、注销保留边及旧独立网络不回归。

## 认领记录

2026-12-15 由 [W-20261215-global-registry-evolution](../work-items/W-20261215-global-registry-evolution/work-item.md) 认领，验收组 B1。尚未开始修复。

## 验证记录

2026-12-16 本项已随 [1.4.0-beta.3 预发布](../work-items/W-20261215-global-registry-evolution/progress/005-beta3预发布与下载核验.md)，发行提交 `52f6e9a`。

2026-12-15 开发分支隔离验证通过。全局关系、兼容接入、节点加入、SQLite 及竞争写入均拒绝第二父级。原有多父可诊断并显式解除。旧独立网络回归通过。[验证范围](../work-items/W-20261215-global-registry-evolution/validation-log.md)。尚未发布。

2026-12-15 源码和安装包 CLI 分别复现。全局入口返回错误，兼容命令成功，关系数 1 → 2，revision 5 → 6，`doctor` 返回 `ok` 且 `gaps` 为空。[复现范围](../work-items/W-20261215-global-registry-evolution/validation-log.md)仅证明现状，修复未验收。
