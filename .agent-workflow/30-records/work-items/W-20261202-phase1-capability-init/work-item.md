# W-20261202-phase1-capability-init

## 基本信息

- ID：`W-20261202-phase1-capability-init`
- 标题：第一阶段：能力配置与初始化兼容修复
- 类型：缺陷
- 父工作项：无

生命周期状态见同目录 `.state.json`，本文件不重复维护状态字段。

## 当前需求

- 目标：按第一阶段定稿方案修复 O01/O06/O11，并保护正常初始化、渐进启用及下游检查/升级。
- 范围：先 O01/O06 配置校验与字段保留，再 O11 CLI 追加与初始化预检；第二、三阶段问题仅记录。
- 验收项：方案 T01–T13；缺陷回归先红后绿，正常对照在旧版通过，新增初始化契约单列；完整回归与仓库外组合包验收。
- 影响路径：scaffold_workflow.py、capability_context.py、check_workflow.py、upgrade_workflow.py，以及对应测试、使用说明、CHANGELOG。
- 依赖：[第一阶段定稿方案](../../../../docs/plans/1.2.0-phase-1-capability-and-initialization-plan.md)和项目质量门禁；默认 minimum、API 精确集合、结构 v6、任务格式、锁与升级协议保持。

## 来源与状态

- 来源：2026-12-02 用户确认“可以进入开发”；第一阶段完成后先汇报，再安排后续阶段。
- 事实状态：已授权本开发分支中的第一阶段实现和验证；2026-12-03 用户另行授权第一阶段本地 Git checkpoint。推送、合并、安装、发布及后续阶段开发仍分别安排。
