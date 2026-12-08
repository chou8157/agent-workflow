# BUG-04 审批门缺失 + 假 approved_at 时间戳

- 编号：#4（原分析文档编号）
- 定级：必须修
- 状态：待认领
- 认领工作项：—
- 验证证据：—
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

（申领后追加：日期、工作项 ID、修复方案要点）

## 验证记录

（验证后追加：日期、测试/复现证据链接、结论）

## 变更历史

- 2026-12-08 创建（核实入库）。复现步骤来自行为探针或静态核实，见看板 README 核实方法说明。
