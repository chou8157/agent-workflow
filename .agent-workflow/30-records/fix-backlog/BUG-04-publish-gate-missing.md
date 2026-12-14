# BUG-04 审批门缺失 + 假 approved_at 时间戳

- 编号：#4（原分析文档编号）
- 定级：必须修
- 状态：已随版本发布
- 发现版本：1.3.0
- 修复版本：1.4.0-beta.2（预发布）
- 认领工作项：W-20261211-delivery-governance-bugs
- 验证证据：[本轮验证记录](../work-items/W-20261211-delivery-governance-bugs/validation-log.md)、[预发布核验](../work-items/W-20261211-release-1-4-0-beta-2/validation-log.md)、[实测复核](#验证记录)
- 来源：《07-1.3.0-真实遗留问题与修复定级》#4 + 本项目 2026-12-08 核实（属实性：属实）

## 问题描述

`publish_artifact` 不校验审批状态，draft 可直接发布；且发布时无条件盖 `approved_at`，从未审批的交付物带“已审批”时间戳——对外交付带未审内容且审计痕迹失真。

## 触发条件

任何一次跳步（agent 或人直接调用 publish）。

## 复现步骤

1. `write_artifact` 生成 draft；
2. **不调用** `approve_artifact`，直接 `publish_artifact`。

实际：发布成功；published 元数据 `status=published` 且带 `approved_at` 时间戳（行为探针实测）。

## 期望行为 / 实际行为

- 期望：draft 直发被拒；`approved_at` 只由真实 approve 写入。
- 实际：draft 直发成功；`approved_at` 在 publish 时无条件生成，等同伪造审批时间。

## 根因与证据

- `delivery_context.py:165-182`：`publish_artifact` 仅 `validate_metadata`（不要求 approved）；`:174` 无条件 `approved_at: now_iso()`；
- `:197-208` `approve_artifact` 才是唯一合法审批写入点。

## 修复方向

`publish` 前强制 `status=="approved"` 否则拒绝（可留显式 `--force` 但要求确认）；`approved_at` 只由 `approve` 写入。

## 修复约束与风险

低（几行改动）。注意 **phase3 测试夹具用草稿直发铺底**（`tests/test_delivery_context.py:126-127` 等），修时同步加 approve 步骤；修完更新“已知限制”中 published 审批语义。

## 验收标准

draft 直发被拒；`approved_at` 只出现在真实 approve 过的元数据里。

## 认领记录

- 2026-12-11：由 `W-20261211-delivery-governance-bugs` 认领。publish 仅接受 approved，保留 approve 写入的 approved_at；不新增 force，同步依赖发布的测试夹具。

## 验证记录

- 2026-12-11：已先复现再修复。定向回归 Python 3.8.3 / 3.10.10 各 279 passed；Python 3.8.3 完整回归 1465 passed / 38 skipped；独立组合包场景通过。对应断言、命令与未覆盖边界见[验证记录](../work-items/W-20261211-delivery-governance-bugs/validation-log.md)。本地已验证，未提交或发布。

- 2026-12-11 补充独立验收：最终包双解释器各 8 组验收及 1 组边界观察符合预期；真实时间、拒绝快照、重生成及完整生命周期已实测。正文版本绑定和元数据防篡改仍未实现，不能将状态门禁称为真实人工审批证明。详见[独立场景验收](../work-items/W-20261211-delivery-governance-bugs/progress/003-独立场景验收.md)。未修改真实安装或发布。

- 2026-12-14（原修复范围复核）：同一草稿直接发布在 1.3.0 成功，beta.2 拒绝且项目文件摘要不变。正常批准并间隔超过 1 秒再发布，beta.2 保留实际 `approved_at`。正文变更后沿用旧审批另记 [BUG-13](BUG-13-approval-content-binding.md)。

## 变更历史

- 2026-12-08 创建（核实入库）。复现步骤来自行为探针或静态核实，见看板 README 核实方法说明。
- 2026-12-14 补记 2026-12-11 的 1.4.0-beta.2 [预发布核验](../work-items/W-20261211-release-1-4-0-beta-2/validation-log.md)及 2026-12-14 的[本机安装核验](../work-items/W-20261214-local-beta2-upgrade/validation-log.md)。原验收时点的记录保留。
