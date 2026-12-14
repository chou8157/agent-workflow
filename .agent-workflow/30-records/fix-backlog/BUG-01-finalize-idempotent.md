# BUG-01 git 仓库中 finalize 幂等失效

- 编号：#1（原分析文档编号）
- 定级：必须修
- 状态：已随版本发布
- 发现版本：1.3.0
- 修复版本：1.4.0-beta.2（预发布）
- 认领工作项：W-20261210-adaptive-collaboration
- 验证证据：[正式验收](../work-items/W-20261210-adaptive-collaboration/progress/004-正式验收.md)、[预发布核验](../work-items/W-20261211-release-1-4-0-beta-2/validation-log.md)、[实测复核](#验证记录)
- 来源：《07-1.3.0-真实遗留问题与修复定级》#1 + 本项目 2026-12-08 核实（属实性：属实）

## 问题描述

tracked 的 `.agent-workflow` 的 git 项目中，收口幂等失效：同参数重复收口产生重复 progress 记录与验证日志，且后一次记录把前一次收口自身产物列进“实际变更”。

## 触发条件

git 项目且 `.agent-workflow` 内容受 Git 跟踪；任何一次收口重试/重复执行即可，不需要构造。补充：`.agent-workflow` 未跟踪时 git status 折叠未跟踪目录，恰好可去重，轻度使用可能撞不上；tracked 是精确触发条件。

## 复现步骤

1. scaffold 项目、`git init` 并全部提交（含 `.agent-workflow`）；
2. 创建工作项并提交，使工作项目录受跟踪；
3. 预置无关脏文件（如 `unrelated-dirty.txt`）；
4. 同参数连续调用 `finalize`（item/summary/tests 完全相同）3 次。

预期 1 条记录；实际 3 个不同指纹、3 个 marker 文件、验证日志 3 条“## 收口”。（行为探针实测）

## 期望行为 / 实际行为

- 期望：同参数重复收口幂等去重，只产生 1 条记录。
- 实际：指纹每次变化，每次收口都新记一条；第二条起“实际变更”列着前一次收口自己的产物。

## 根因与证据

- `finalize_context.py:77-79`：指纹 payload 的 `files` = `changed_files()`（全工作区 git status 快照）；收口自身产物落盘后改变 git status → 指纹变化 → `:82-83` 去重失效。
- `:84-90` legacy 指纹机制只用于识别旧 marker，不解决本问题。

## 修复方向

指纹不纳入 git status（只含 item/summary/tests），git 变更清单仅作记录正文；或采集时剔除 `.agent-workflow/` 前缀。

## 修复约束与风险

**受 O23 旧指纹兼容门槛约束**：普通路径历史指纹不能变，跨版本旧 marker 须仍能识别（兼容机制参考 `:84-90` 既有 legacy 模式）；若兼容无法窄范围保证，与 #2 深修一起在“收口专题”内做。不改函数签名/返回形状。

## 验收标准

git 项目（基线已提交）同参数两次 finalize → 只产生 1 条记录；跨版本旧 marker 仍能识别；普通路径历史指纹不变。

## 认领记录

- 2026-12-10：W-20261210-adaptive-collaboration 同批认领 BUG-01/02；保留旧调用与 marker，增加写后快照重放检查，差异列表明确为工作区快照。

## 验证记录

- 2026-12-10 正式验收：补修末尾换行及祖先目录链接边界，4 项回归先红后绿；全量 1434 passed / 38 skipped、定向 86 passed、独立路径 6 案与包外 11 项检查通过。Agent 验收通过，仍未发布或安装，见[正式验收](../work-items/W-20261210-adaptive-collaboration/progress/004-正式验收.md)。
- 2026-12-10：修复前对照命中失败；修复后全量 1430 passed / 38 skipped、定向 82 passed，包外 CLI 通过。BUG-01 使用新记录写后快照，旧 marker 按原规则兼容；BUG-02 修复快照归属表述，不增加自动文件归属判断。详见[验证记录](../work-items/W-20261210-adaptive-collaboration/progress/002-本地验证与边界.md)；仅本地候选，尚未发布。

- 2026-12-14（原修复范围复核）：已提交工作项基线后以同样参数连续收口三次，1.3.0 写入三条，beta.2 仅写入一条。跨版本对照中先用 1.3.0 收口，保持未提交，再执行两次 beta.2。已跟踪样本的 `recorded` 依次为 `true, true, false`，未跟踪工作项与无 Git 样本均为 `true, false, false`。旧记录缺少写后快照，仍依原指纹匹配，详见[兼容说明](../../../docs/compatibility.md)。另见 [BUG-14](BUG-14-closeout-activity-replay.md) 的组合重试。

## 变更历史

- 2026-12-08 创建（核实入库）。复现步骤来自行为探针或静态核实，见看板 README 核实方法说明。
- 2026-12-14 补记 2026-12-11 的 1.4.0-beta.2 [预发布核验](../work-items/W-20261211-release-1-4-0-beta-2/validation-log.md)及 2026-12-14 的[本机安装核验](../work-items/W-20261214-local-beta2-upgrade/validation-log.md)。原验收时点的记录保留。
