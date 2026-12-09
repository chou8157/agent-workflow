# W-20261209-global-registry-p1

## 基本信息

- ID：`W-20261209-global-registry-p1`
- 标题：全局工作流登记簿 P1 实施
- 类型：需求
- 父工作项：无

生命周期状态见同目录 `.state.json`，本文件不重复维护状态字段。

## 当前需求

- 目标：实施默认关闭的 `global-registry` 可选能力，形成项目稳定身份、显式登记/补账、只读扫描、结构化查询、注销和备份恢复的 P1 最小完整闭环。
- 范围：以最终方案的 P1 为限；SQLite 是唯一中央权威，JSON 仅用于导出和停写迁移，扫描不改身份或关系。预算为 25 个手工维护产品文件、11 个对外功能点、3 个既有流程接入点和 12 组正式验收。
- 验收项：V01–V12 全部有正式实现证据；包括默认兼容、三层登记策略、T1d、T3b、8 进程并发、SIGKILL、现有回归、完整发行包和真实项目副本。原型结果不能替代正式验收。
- 影响路径：逐项冻结于 `development-readiness.md`；不得顺手扩大到 `node_workflow.py`、`light_cli.py`、`storage_common.py` 或项目模板。
- 依赖：最终方案 `docs/research/2026-12-08-global-workflow-registry-route-selection.md`、现有 frontier SQLite/身份基础、Python 3.8+ 标准库和 pytest。
- 明确排除：P2 旧后端迁移、多父操作界面、游标分页、多 worktree、后台扫描、跨设备同步、常驻服务、真实项目原件迁移、安装同步和发布。

## 来源与状态

- 来源：用户确认最终方案合理，要求完成全部开发前准备，并已确认两项 P1 边界，等待后续开发指示。
- 事实状态：方案、实现约束及范围分叉均已确认，见 `development-readiness.md` 第 9 节；无待澄清的开发前置项。
