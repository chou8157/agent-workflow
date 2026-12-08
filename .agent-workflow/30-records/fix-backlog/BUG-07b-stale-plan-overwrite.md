# BUG-07b 陈旧计划可覆盖用户较新修改

- 编号：#7b（原分析文档编号）
- 定级：值得修
- 状态：待认领
- 认领工作项：—
- 验证证据：—
- 来源：《07-1.3.0-真实遗留问题与修复定级》#7b + 本项目 2026-12-08 核实（属实性：部分属实（含修正））

## 问题描述

文档写入前不复验当前哈希、整树指纹检查在项目锁外，plan 后用户改文档，apply 可用陈旧合并结果覆盖用户较新修改。

## 触发条件

unified 升级 plan 之后、文档写入之前的窗口内用户修改目标文档；或绕过 unified 直接调用事务 apply。

## 复现步骤

1. 跑 unified plan（含文档合并）；
2. 在 apply 前修改目标文档；
3. 执行 apply。

实际：unified 入口整树指纹在锁外比对（`unified_upgrade.py:154-156`）可拦截 plan→apply 之间的变化，**但比对通过后、写入前的窗口无防护**，陈旧合并结果照样覆盖；绕过 unified 直调 `project_upgrade_transaction.apply` 则完全无防护（静态核实）。

## 期望行为 / 实际行为

- 期望：陈旧计划不得覆盖用户较新修改，apply 前在锁内复验文档现状与计划一致。
- 实际：写前无哈希复验；指纹检查 check-then-act 在项目锁外，存在残余窗口。

## 根因与证据

- `document_baseline.apply_plan:292-296`：直接 `_write_atomic`，写前不比对当前哈希；plan item（`build_plan:273`）不携带计划时哈希；
- `unified_upgrade.apply_plan:154-156`：整树指纹比对发生在 `project_lock`（`project_upgrade_transaction.py:175`）之前；
- `project_upgrade_transaction.apply:173`：`expected_plan_fingerprint` 是**死参数**，函数体从未使用。
- **修正（对原分析文档）**：“upgrade_workflow 单独入口仍有窗口”不属实——该入口不写合并文档（不 import document_baseline）；准确口径是 unified 写前残余窗口无防护。

## 修复方向

`project_upgrade_transaction.apply` 在项目锁内复验文档当前哈希与计划一致（plan item 加“计划时当前哈希”字段）；顺带接线 `expected_plan_fingerprint` 死参数。

## 修复约束与风险

低。不动签名、不动原子写协议、Python 3.8 无碍；现有陈旧计划拒绝测试受益不受损。

## 验收标准

plan 后改文档 → apply 拒绝并保留用户修改；正常路径性能与行为不变。

## 认领记录

（申领后追加：日期、工作项 ID、修复方案要点）

## 验证记录

（验证后追加：日期、测试/复现证据链接、结论）

## 变更历史

- 2026-12-08 创建（核实入库）。复现步骤来自行为探针或静态核实，见看板 README 核实方法说明。
