# 工作项入口

恢复此工作项时，按以下顺序读取：

1. 项目根 `AGENTS.md`、[工作流入口](../../../README.md)、[项目状态](../../current-status.md)。
2. [当前状态](current-status.md)和[需求与优先级](work-item.md)。
3. 先看[验证记录末节](validation-log.md)，再按需回看[首轮修复](progress/002-登记簿加固与隔离验证.md)和[开发前交接](development-readiness.md)。交接中的待确认项以当前状态为准。
4. 核对依据时读[实践复盘摘要](progress/001-实践评估与迭代交接.md)、[隔离验证与规模基线](validation-log.md)、[风险与停止条件](risk-log.md)。

生命周期状态以本目录的 `.state.json` 为唯一机器事实源。`work-item.md` 保存需求和背景，`current-status.md` 保存阶段、进展、阻塞和下一步，不重复维护生命周期状态。

本目录只记录当前工作项的事实，不复制项目公共规则、架构或其他工作项的进展。
