# BUG-05 recover-project 恢复入口必崩

- 编号：#5（原分析文档编号）
- 定级：值得修
- 状态：待认领
- 认领工作项：—
- 验证证据：—
- 来源：《07-1.3.0-真实遗留问题与修复定级》#5 + 本项目 2026-12-08 核实（属实性：属实）

## 问题描述

`unified_upgrade.py` 的 `main` 在分派 recover 分支前无条件读取 `args.package`/`args.skills_root`，而 `recover-project` 子命令未定义这两个参数，`AttributeError` 裸崩，任何调用方式都崩。

## 触发条件

升级事务中断后需要恢复（低频，但恰是最需要它的时刻）。

## 复现步骤

`python3 agent-workflow/scripts/unified_upgrade.py recover-project --project <项目> --json`

实际：`AttributeError: 'Namespace' object has no attribute 'package'`，崩在 `unified_upgrade.py:238`（行为探针实测）。

## 期望行为 / 实际行为

- 期望：执行恢复逻辑并返回恢复结果（status recovered/unchanged 等）。
- 实际：入口裸崩，恢复逻辑不可达。

## 根因与证据

- `unified_upgrade.py:238-239` 无条件读 `args.package`/`args.skills_root`；recover 分派在 `:240`，其子解析器（`:231-233`）只定义 `--project`/`--json`。

## 修复方向

取参移到 recover 分支之后，或用 `getattr(args, "package", None)`。

## 修复约束与风险

一行修复，低风险；**必须与 BUG-06 联合交付、禁止单发**——单独修本条会把原先被崩溃挡住的误覆盖恢复路径直接开放（耦合经核实确认）。

## 验收标准

`recover-project --project X` 能正常执行恢复逻辑（不再 AttributeError）。

## 认领记录

（申领后追加：日期、工作项 ID、修复方案要点）

## 验证记录

（验证后追加：日期、测试/复现证据链接、结论）

## 变更历史

- 2026-12-08 创建（核实入库）。复现步骤来自行为探针或静态核实，见看板 README 核实方法说明。
