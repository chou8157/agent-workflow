# 待修复问题

记录已确认的问题、Bug 或债务项。风险写入 `risk-log.md`。

## 待修复项

### PF-003 - 工作项 `progress/` 混入原始日志和低价值临时产物

- 现象：多个工作项的 `.agent-workflow/30-records/work-items/*/progress/` 中长期保存 `.log`、`.txt`、`.xml`、低价值 JSON 及临时脚本，`progress/` 不再以可读的阶段 Markdown 为主。例如 `W-20261203-ci-portability/progress/full-py38.json` 只能提供命令、退出码和耗时等辅助信息，单独证明力有限；当前 `W-20261209-global-registry-p1/progress/` 也出现同类原始输出文件。
- 首次出现：仓库证据显示，2026-12-03 的提交 `43aeabc` 首次出现 `.log` 和 `.xml` 类 progress 文件；同日多个工作项新增约 180 个 progress 文件。
- 根因：验收证据归档策略失控，测试执行时把原始命令输出和机器元数据直接手工保存到工作项 `progress/`。`finalize_context.py` 只自动生成 `finalize-*.md`；现有记录规范要求阶段 Markdown，但没有禁止其他文件或提供独立的原始证据目录。
- 影响：降低工作项可读性和检索效率，混淆“阶段记录”和“原始证据”的职责，并使低价值临时文件看起来像必须长期保留的项目资料。工作流扫描主要读取 `progress/` 下的 `.md`，因此这些文件也不会被正常索引。
- 相关证据：`agent-workflow/references/record-mode.md`、`agent-workflow/scripts/finalize_context.py`、`.agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/README.md`、`.agent-workflow/30-records/work-items/W-20261203-ci-portability/validation-log.md`，以及当前 P1 工作项的 `progress/` 目录。
- 后续修复方向：明确 `progress/` 的文件边界和证据分层，增加原始证据的独立存放、命名与保留规则，并补充检查或收口约束；历史文件迁移、删除和工作流代码修改另立修复方案后执行。
- 状态：`open` / 待修复。

## 已处理

### PF-001 - `agent-workflow` 文档英文内容过多

- 现象：`SKILL.md`、`evaluation-notes.md`、脚本帮助和输出文本中存在大量英文说明。
- 影响：不符合当前项目“中文为主”的要求，新 session 或用户阅读体验不一致。
- 处理：已在 2026-07-06 中文化本地版和安装版。
- 状态：done

### PF-002 - Git 状态文档已过期

- 现象：项目完成 GitHub 同步后，`AGENTS.md`、项目概览、规范、架构和风险记录仍声称当前目录不是 Git 仓库。
- 影响：后续智能体会忽略可用的 Git 状态，且可能误判开发源目录。
- 处理：已统一更新 Git 根目录、默认分支、远端、开发约束和已解除风险。
- 状态：done（2026-09-10）
