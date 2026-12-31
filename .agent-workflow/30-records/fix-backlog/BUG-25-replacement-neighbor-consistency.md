# BUG-25 交付替代链相邻关系冲突时仍报告成功

| 定级 | 状态 | 发现版本 | 修复版本 | 认领工作项 |
| --- | --- | --- | --- | --- |
| 必须修 | 已验证 | 2.0.0-beta.2（`755dcef`） | — | `W-20261231-beta5-fixes` |

## 复现与影响

用 CLI 生成、审批和发布 A、B、C，记 A→B 为 B 替代 A。先让 A→B 通过检查。只把 B 元数据还原到替代前，再执行 `supersede c b`。返回 0，A 与 C 都指向 B，但 B 只承认 C。两份独立样本均出现该结果。

另一组在 B→C 写完 B 后模拟中断。将 A 还原至 A→B 前，保留 B、C 和回执。另一端原序续办，返回 0 并删除回执。B、C 双向已对齐，B 仍声明替代 A，而 A 没有后继。两组 `check_workflow.py` 均退出 1，报告 `invalid_delivery_artifact`。未发生未经审批发布或覆盖人工还原正文。

[替代操作](../../../agent-workflow/scripts/delivery_context.py#L495)和[恢复](../../../agent-workflow/scripts/delivery_context.py#L361)主要核对本次两端，[检查器](../../../agent-workflow/scripts/check_workflow.py#L231)还核对相邻关系。

## 复验标准

首次写和恢复均复核相关既有双向引用。冲突时不得成功占用或提前删除回执，保留人工改动。正常替代、中断续办和跨端重试后全链检查通过。

2026-12-31 [RC 前联合验收](../work-items/W-20261231-rc-joint/validation-log.md)发现。仅登记，尚未修复。

## 认领记录

2026-12-31 由 [beta.5 集中修复](../work-items/W-20261231-beta5-fixes/work-item.md)认领，复验沿用上方标准。

## 验证记录

2026-12-31，首次替代与中断续办均核实双向关系和反向占用。两组历史冲突均拒绝，保留人工改动及既有回执。见[专项对照](../work-items/W-20261231-beta5-fixes/progress/001-反例与兼容对照.md)及[本轮验证](../work-items/W-20261231-beta5-fixes/validation-log.md)。仅本地复验，未发布。
