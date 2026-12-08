# BUG-10a 文档基线惰性建立，老项目永远建不上

- 编号：#10a（原分析文档编号）
- 定级：顺手修（范围已上修）
- 状态：待认领
- 认领工作项：—
- 验证证据：—
- 来源：《07-1.3.0-真实遗留问题与修复定级》#10a + 本项目 2026-12-08 核实（属实性：属实（比原文档更广））

## 问题描述

文档基线只在升级执行路径、且文档与当前模板逐字一致时才建立；不一致的项目永远卡在 review、基线建不上，三方合并永久不可用，统一检查永远报“未完成”。

## 触发条件

文档与当前模板不一致的任何项目——**包括已有 AGENTS.md 的新项目**（scaffold 不覆盖既有 AGENTS.md，从第一天就中招，非长尾）；或 skill 升级发生在 scaffold 之后、首次 apply 之前。

## 复现步骤

1. 建项目并放置与模板不同的 AGENTS.md（模拟已有项目）；
2. scaffold（不覆盖）；
3. 跑 unified plan。

实际：文档进 unknown、`status=review`（“未识别来源的旧文档，不能自动建立基线”），`apply_plan` 空转返回 `[]`，基线永远建不上；unified `up_to_date` 永远 False、状态永远 pending。（静态核实）

## 期望行为 / 实际行为

- 期望：新初始化项目（含已有 AGENTS.md 场景）能建立文档基线；老项目有明确的基线建立路径。
- 实际：基线建立完全寄生于 unified 升级 apply 路径且条件苛刻（逐字一致），不一致即永久卡 review。

## 根因与证据

- `document_baseline.py:168-178`：仅“当前文档与模板逐字一致”才建基线，否则 raise；`apply_plan:290` 是唯一调用点；
- `:256-264`：无基线且不一致 → `unknown` + `status=review`，不产生任何 action；
- `scaffold_workflow.py` / `capability_context.py`：零基线引用。

## 修复方向

init/scaffold 落基线（scaffold 刚复制完模板、此时文档==模板，`initialize_baseline` 必然成功）。

## 修复约束与风险

低。注意 `--overwrite` 模式重置模板文件时基线需同步重建（`initialize_baseline` 对已存在基线返回 unchanged）；“接受非模板来源”另见 BUG-10b（ADR 级）。

## 验收标准

新 scaffold 项目（含已有 AGENTS.md 场景）基线建立；unified 状态不因基线缺失永远 pending。

## 认领记录

（申领后追加：日期、工作项 ID、修复方案要点）

## 验证记录

（验证后追加：日期、测试/复现证据链接、结论）

## 变更历史

- 2026-12-08 创建（核实入库）。复现步骤来自行为探针或静态核实，见看板 README 核实方法说明。
