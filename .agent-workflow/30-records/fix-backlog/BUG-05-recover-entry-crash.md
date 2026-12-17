# BUG-05 recover-project 恢复入口必崩

- 编号：#5（原分析文档编号）
- 定级：必须修
- 状态：已随版本发布
- 发现版本：1.3.0
- 修复版本：1.4.0-beta.3（预发布）
- 认领工作项：W-20261215-upgrade-safety
- 验证证据：[复现及修复验证](#验证记录)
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

2026-12-14 补充验收要求。与 [BUG-06](BUG-06-crash-recovery-clobber.md) 联合验收无事务、可恢复事务、归属不明三种情况。未完成事务存在时，独立 `apply-safe` 与统一升级写入口均须阻断并保持文件不变。

## 认领记录

2026-12-15 由批量升级安全子项 W-20261215-upgrade-safety 联合处理，按 U3 验证。

（申领后追加：日期、工作项 ID、修复方案要点）

## 验证记录

2026-12-16 本项已随 [1.4.0-beta.3 预发布](../work-items/W-20261215-global-registry-evolution/progress/005-beta3预发布与下载核验.md)，发行提交 `52f6e9a`。

2026-12-15 开发分支隔离验证通过。无事务、可恢复事务和未知归属均经恢复 CLI 验证。与 #6 同批，未完成事务下升级写入受阻。[验证范围](../work-items/W-20261215-upgrade-safety/validation-log.md)。尚未发布。

- 2026-12-14（缺陷复现）：两版在无事务和存在未完成事务时调用 `recover-project --json`，均在读取 `args.package` 时抛 `AttributeError`，退出 1，未执行恢复或写入。另在 beta.2 的未完成事务样本中，独立 `apply-safe` 仍改变五个文件，常规检查退出 0，统一状态仍为 `blocked`、退出 3。

## 变更历史

- 2026-12-08 创建（核实入库）。复现步骤来自行为探针或静态核实，见看板 README 核实方法说明。
- 2026-12-14 依据故障复现结果，从“值得修”上调为“必须修”，补充验收条件，仍待认领。
