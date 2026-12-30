# BUG-20 无关历史证据到期阻断整库迁移续办与回退

| 定级 | 状态 | 发现及复现版本 | 修复版本 | 认领工作项 |
| --- | --- | --- | --- | --- |
| 必须修 | 已随版本发布 | 1.4.0-beta.3 | 1.4.0-beta.4（预发布），1.4.0（正式） | W-20261217-global-registry-hardening |

## 问题与复现

在隔离环境构造可迁移的独立 SQLite 网络和中央库。项目内另有不属于迁移写集的历史资料，逐文件清单在模拟当日有效。

1. `migrate plan` 可执行。确认停写并按指纹执行，在仍可撤销的维护阶段中断，保存事务号和文件摘要。
2. 保持两库、目录、锚点、配置、原件和清单不变，仅在测试中模拟次日。分别尝试同一事务的 `migrate resume` 和 `migrate rollback`。
3. 两条路径均因项目就绪状态变化而停止，维护标记仍在。模拟日期仍在有效期内的对照可正常回退。不要对真实项目调时、改期限或手动解锁。

## 根因与约束

[`_finish` 与 `_verify`](../../../experiments/frontier/registry_migration.py)在恢复期间重复检查[批量计划](../../../agent-workflow/scripts/unified_upgrade.py)的 `ready`。历史资料的有效期随日期变化，足以改变判定。锁、事务凭据和内容摘要没有发生相应变化。该现象影响的是独立 SQLite 迁移恢复，与已交付的 #5、#6 单项目升级恢复分开跟踪。

## 验收标准

- 用 beta.3 遗留事务及新事务覆盖跨日、恢复再中断、部分锚点已切换。只有无关证据自然到期时，可安全续办或在允许的阶段回退。保留过期提示，不改原件、不补授权。
- 事务归属、用户修改、备份、库内容、路径或锚点不可信时仍停止。恢复后核对关系、绑定、维护标记及已授权的汇总范围。开放后仍禁止自动整库回退。

## 认领记录

2026-12-17 列入[下一轮建议 H1](../work-items/W-20261217-global-registry-hardening/work-item.md)，待确认开发范围。

2026-12-17 由 `W-20261217-global-registry-hardening` 认领，先在隔离环境核验跨日恢复与漂移保护。

## 验证记录

已核对[隔离实验回执摘要](../work-items/W-20261217-global-registry-hardening/validation-log.md)。当日计划可执行，次日出现 `evidence_retention_expired`，两种恢复操作均被拒绝。未发现原件被覆盖。未实施修复或修复验收。

2026-12-17 本地修复已通过[隔离验证](../work-items/W-20261217-global-registry-hardening/validation-log.md)。覆盖 beta.3 遗留事务和新事务、过期后续办及回退、恢复再次中断、备份与用户修改保护、开放后拒绝回退。原件自然到期给出警告，新迁移继续严格检查。尚未发布。

2026-12-30 按[加固检查点](../work-items/W-20261217-global-registry-hardening/progress/009-Git检查点范围.md)、[beta.4 预发布记录](../work-items/W-20261217-release-1-4-0-beta-4/current-status.md)和[正式发行记录](../work-items/W-20261221-release-1-4-0/current-status.md)补齐发行状态。核对 `9a630d4` 的迁移恢复改动，`git tag --contains 9a630d4` 包含 `v1.4.0-beta.4`、`v1.4.0-beta.5`、`v1.4.0`。正式标签仍有 `test_recovery_across_expiry` 回归。本次只核对本地标签与既有发行依据，未重新执行迁移或下载发行包。
