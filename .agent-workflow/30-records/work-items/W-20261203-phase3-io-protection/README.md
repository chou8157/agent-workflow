# 工作项入口

恢复此工作项时，按以下顺序读取：

1. 项目根 `AGENTS.md` 和 `.agent-workflow/README.md`。
2. 本目录的 `current-status.md`。
3. 本目录的 `work-item.md`。
4. 如涉及代码状态，读取 `code-state.md`；如需追溯细节，再按需读取 `changes/`、`progress/` 和局部日志。

生命周期状态以本目录的 `.state.json` 为唯一机器事实源。`work-item.md` 保存需求和背景，`current-status.md` 保存阶段、进展、阻塞和下一步，不重复维护生命周期状态。

本目录只记录当前工作项的事实，不复制项目公共规则、架构或其他工作项的进展。

验收入口：[验证记录](validation-log.md)、[T301–T314 覆盖与未覆盖](progress/004-coverage-and-limits.md)、[本地验收结论](progress/005-final-acceptance.md)。变更范围见 [输入输出保护变更](changes/001-io-protection.md)。

本地提交与授权边界见 [第三阶段 Git checkpoint](progress/006-git-checkpoint.md)。

后续推送及三环境结果见 [远端验收](progress/007-remote-acceptance.md)。
