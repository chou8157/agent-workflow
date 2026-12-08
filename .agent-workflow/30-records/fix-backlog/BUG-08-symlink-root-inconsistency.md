# BUG-08 符号链接项目根判定不一致（check 拒、delivery 接受）

- 编号：#8（原分析文档编号）
- 定级：顺手修
- 状态：待认领
- 认领工作项：—
- 验证证据：—
- 来源：《07-1.3.0-真实遗留问题与修复定级》#8 + 本项目 2026-12-08 核实（属实性：部分属实（含修正））

## 问题描述

结构检查把“项目根本身是符号链接”判为不安全并短路丢诊断，而交付侧显式允许根别名；同一输入两边判定相反。

## 触发条件

以 Python API 传入“根末级组件是符号链接”的项目路径调用 `check_project`/`structure_plan`/`fix_low_risk`。CLI 不触发（已 resolve）。

## 复现步骤

1. 建真实项目目录 `project` 与根别名 `project-alias → project`；
2. 以 API 调 `check_workflow.check_project(alias)`。

实际：报 `unsafe_workflow_path`（“工作流路径不能包含符号链接”）且结构诊断整体丢失；同输入走 delivery 生命周期则接受（`tests/test_delivery_context.py:105` 钉死该预期）。（静态核实）

## 期望行为 / 实际行为

- 期望：两边统一“解析真实根后判断”：根别名不误报，诊断完整；根以下符号链接仍拒。
- 实际：check 误报并丢诊断（`:162-164` 短路、`:238-239` 早退）；delivery 显式豁免根别名。

## 根因与证据

- `check_workflow.py:109-123` `path_problem`：从根到目标逐组件 `is_symlink()`，含根本身（docstring 自称只核对项目内祖先）；`:230` `check_project` 不 resolve；CLI `:356` 已 resolve 故命令行不触发。
- `delivery_context.py:46-56` `artifact_directory`：先 `resolve()` 根、显式豁免根别名，只查根以下。
- **修正（对原分析文档）**：“macOS /var 别名误报”机制不成立（`is_symlink()` 只测末级组件，祖先别名不触发）；真实触发是“根别名 + API 未解析传入”；此为 1.3.0 新增行为（v1.2.0 无 `path_problem`）。

## 修复方向

两边统一“解析真实根后判断”：`check_project`/`structure_plan`/`fix_low_risk` 入口 `Path(project).resolve()`，或 `path_problem` 跳过根判定。

## 修复约束与风险

低。**边界：只消灭根别名误报，不得顺手改“真不安全时阻断+丢诊断”行为**（后者在“明确不修”清单）；现有根以下符号链接测试不受影响。

## 验收标准

根别名经 API 与 CLI 均不误报且诊断完整；根以下符号链接仍然拒绝。

## 认领记录

（申领后追加：日期、工作项 ID、修复方案要点）

## 验证记录

（验证后追加：日期、测试/复现证据链接、结论）

## 变更历史

- 2026-12-08 创建（核实入库）。复现步骤来自行为探针或静态核实，见看板 README 核实方法说明。
