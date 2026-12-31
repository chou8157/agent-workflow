# W-20261231-rc-joint-round2

## 基本信息

- ID：`W-20261231-rc-joint-round2`
- 标题：2.0.0 RC 前第二轮联合验收
- 类型：任务
- 父工作项：无

生命周期见 `.state.json`。

## 当前需求

用户要求在 RC 前尽可能全面地联合验收，允许多个子 Agent 独立对比。经[首轮验收](../W-20261231-rc-joint/validation-log.md)、[集中修复](../W-20261231-beta5-fixes/validation-log.md)和 [beta.6 验收分组](../W-20261231-beta6-development/validation-log.md)后，用户同意继续推进。按[阶段安排](../../decision-log.md#rc-trial-200)复验 `bed020f`。

- 逐项对照[计划第 11 节](../../../../docs/plans/2.0.0-iteration-plan.md#11联合验收清单)及上轮 #22–#28，分别判断实测、限制和 RC 准入。
- 按[验证门槛](../../../../experiments/frontier/VALIDATION.md)对照同一候选的自动化、会话、独立探索和跳过项。服务交互未改，按普通回归执行。
- 使用临时组合包、隔离用户目录和合成项目。仅记录验收结论、复现及待认领问题。保持原试用资料、版本、日常安装及 Git 暂存区不变。
