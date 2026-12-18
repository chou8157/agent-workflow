# 验证记录

## 2026-12-18 · 首条验证纵向切片

### 环境与命令

- 环境：当前源码工作区、临时 HOME、临时登记簿，未访问真实登记簿或外部项目。
- 命令：`python3 -m py_compile experiments/frontier/validation_contract.py experiments/frontier/test_validation_contract.py`
- 命令：`python3 -m pytest -q experiments/frontier/test_validation_contract.py --disable-warnings`

### 结果

- 编译通过。
- 定向验证入口初版：`5 passed, 2 xfailed`。
- 加入黑盒使用记录和跨会话对照后，定向验证入口：`8 passed, 2 xfailed`。
- 全量回归 `python3 -m pytest -q tests experiments/frontier --tb=line --disable-warnings`：`1566 passed, 38 skipped, 2 xfailed`，耗时约 8 分 13 秒。
- 通过项覆盖验证场景目录结构、允许/拒绝双向配对、脱敏夹具边界和当前嵌套项目拒绝行为。
- 两项严格预期失败分别对应 REG-01 合法历史归档被误判、REG-06 分页与非分页顺序不一致。它们是当前已确认产品问题，测试未将失败隐藏为普通通过。

### 证明范围

- 已证明验证场景可以声明用户目标、夹具、预期、可观察结果和问题编号，并强制安全边界具备允许/拒绝成对样本。
- 已证明黑盒使用记录必须声明加载资料、实际动作、检查范围、遗漏项、结论等级和证据，并能暴露跨会话范围和结论差异。
- 已证明新增测试资产没有破坏原有测试集合，38 项跳过保持原有环境边界，2 项已知问题以严格预期失败保留。
- 已证明当前测试入口可以稳定复现两个已知问题。

### 未证明范围

- 尚未验证 REG-02 中文名称继承、REG-03 报告展示、REG-04 健康检查范围、REG-05 备份时效和 REG-07 完整性语义。
- 尚未实现自动驱动跨会话黑盒执行、独立探索式 Agent 试用、测试跳过项治理和发布门槛自动化。当前只完成了黑盒记录的结构化校验。
- 本次没有修改产品实现，因此没有宣称任何已知问题已经修复。


## 2026-12-18 · 结果契约、发布门槛与独立探索契约

### 环境与命令

- 环境：当前源码工作区、临时 HOME、临时登记簿，未访问真实登记簿或外部项目。
- 命令：`python3 -m py_compile experiments/frontier/validation_contract.py experiments/frontier/validation_gate.py experiments/frontier/test_validation_contract.py`
- 命令：`python3 -m pytest -q experiments/frontier/test_validation_contract.py --disable-warnings`
- 命令：`python3 -m experiments.frontier.validation_gate`

### 结果

- 场景目录覆盖 REG-01 至 REG-07，所有场景均声明至少两种输入表达、授权范围、用户可见结果、机器字段、不变量、证据和未覆盖范围。
- 定向验证结果：`18 passed, 2 xfailed`。
- 发布门槛命令按设计返回退出码 `2`，报告未执行目标场景、未解决用户可见缺陷、未完成用户视角黑盒验证和覆盖矩阵缺口。
- 独立探索式验收契约验证了角色分离和新发现转场景规则。

### 证明范围

- 已证明验证体系能阻止单凭通过数量放行，并能追溯场景覆盖、严格预期失败、跳过项、黑盒过程、跨会话差异和独立探索记录。

### 未覆盖范围

- 尚未执行真实 Agent 黑盒任务或独立探索式验收。
- 尚未修复 REG-01 至 REG-07 产品问题。
- Skill 文档去重、按需加载和渐进式加载仍属于独立产品专项。


## 2026-12-18 · 全量回归复核

- 命令：`env PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q tests experiments/frontier --tb=line --disable-warnings`
- 结果：`1579 passed, 38 skipped, 2 xfailed`，耗时约 8 分 10 秒。
- 新增验证资产没有引入普通失败；38 项跳过仍保留原有环境边界；2 项严格预期失败仍对应 REG-01 和 REG-06。
- 本结果只证明现有自动化测试和验证契约没有回归，不代表 REG-01 至 REG-07 产品问题已经修复，也不代表真实 Agent 黑盒和独立探索已完成。


## 2026-12-18 · 预期失败夹具稳定性复核

- 发现 REG-06 测试夹具使用随机节点 ID，排序偶合时会出现 `XPASS(strict)`，说明预期失败无法稳定复现。
- 处理：为合成节点写入固定身份 ID，仅调整测试夹具，不修改产品实现。
- 复核：连续 3 次定向执行均为 `1 xfailed`，未再出现 XPASS；完整定向入口为 `18 passed, 2 xfailed`。


## 2026-12-18 · 稳定夹具后的最终全量回归

- 命令：`env PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q tests experiments/frontier --tb=line --disable-warnings`
- 结果：`1579 passed, 38 skipped, 2 xfailed`，耗时约 8 分 04 秒。
- 固定合成节点 ID 后，REG-06 预期失败稳定保留，没有 XPASS。
- 本轮没有访问真实项目、真实登记簿或真实资料，没有修改产品实现或安装版。

## 2026-12-18 · 全量回归最终复核

- 命令：`env PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q tests experiments/frontier --tb=line --disable-warnings`
- 结果：`1580 passed, 38 skipped, 2 xfailed`，耗时约 8 分 14 秒。
- 新增验证体系资产没有引入普通失败，原有跳过项仍保持环境边界，REG-01 和 REG-06 继续作为严格预期失败暴露。
- 黑盒验证使用临时 HOME、临时中央登记簿和合成项目，未访问真实项目、真实登记簿或真实资料。
- 发布门槛命令 `python3 -m experiments.frontier.validation_gate` 返回退出码 `2`，阻断原因仍为目标场景未完成、用户可见产品缺陷未解决、用户视角黑盒和独立探索式验收未形成可放行结论。
- 本轮只完成测试验证体系的实现与验证，没有修复 REG-01 至 REG-07 产品问题，也没有提交、推送、安装或发布。


## 2026-12-18 · 产品修复后的验证体系回归

- 用户视角定向验证：`python3 -m pytest -q experiments/frontier/test_validation_contract.py experiments/frontier/test_validation_blackbox.py --tb=line --disable-warnings`，结果 `22 passed`。
- 完整回归：`env PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q tests experiments/frontier --tb=line --disable-warnings`，结果 `1588 passed, 38 skipped`，无普通失败。
- 发布门槛：使用 `PYTHONPATH=. python3 -m experiments.frontier.validation_gate --input experiments/frontier/fixtures/validation/release_gate.json`，退出码 `2`，阻断原因为 REG-04、REG-07 目标场景和用户视角、独立探索放行记录尚未补齐。
- 本轮记录只证明隔离自动化回归闭合，不证明真实 Agent 会话、安装版 beta.4 或真实登记簿验收完成。

## 2026-12-18 · 独立探索闭环与发布门槛通过

- 独立执行者在新临时 HOME 中使用普通中文目标复演健康检查，发现并定位普通 `doctor` 输出路径缺陷。
- 修复后重新执行普通输出和 JSON 输出，确认检查范围、未检查范围和结论适用层级一致。
- 对 REG-07 使用真实聚合和报告路径验证分层状态，部分读取结果为 `node_status=partial`、`relation_status=verified`、`time_window_status=not_checked`、`evidence_status=not_checked`、`overall_status=partial`。
- 定向用户视角测试为 `23 passed`。
- 全量回归为 `1590 passed, 38 skipped`，无普通失败。
- 发布门槛退出码为 `0`。覆盖矩阵、黑盒记录、跨会话对照、独立探索记录和跳过项处置均通过。

未覆盖范围仍包括真实项目、真实登记簿、安装版、生产环境、外部服务、数据库、硬件断电和网络文件系统。Skill 文档去重、按需加载和渐进式加载继续保持独立专项。

## 2026-12-18 · 复查验收材料和门槛

上轮门槛返回 0 的记录保留，其放行结论已撤回。本地隔离复验通过。全量 1,619 项通过、38 项环境跳过、零失败。新门槛在本轮材料完整时通过，9 组反例均被阻断。详见[范围、过程与限制](progress/008-验收证据复查.md)。未对实际安装环境或真实业务作出验收结论。

## 2026-12-18 · 本地正式验收

全量报告与源码摘要匹配，52 项定向复测通过。完整材料通过，9 组反例和默认空模板均阻断。详见[验收记录与适用范围](progress/009-正式验收.md)。

## 2026-12-18 · 本地检查点复核

从 `d6269d1` 导出的源码通过验收材料核对，52 项定向回归通过。见[检查点记录](progress/010-本地检查点.md)。
