# 待修复问题

记录已确认的问题、Bug 或债务项。风险写入 `risk-log.md`。

## 待修复项

产品缺陷由[公共看板](fix-backlog/README.md)统一登记和申领。2026-12-14 新增 BUG-11 至 BUG-17，既有问题的定级、预发布状态与复核证据见各条详情。

## 已处理

### PF-003 - 工作项 `progress/` 混入原始日志和低价值临时产物

- 现象：多个工作项的 `.agent-workflow/30-records/work-items/*/progress/` 中长期保存 `.log`、`.txt`、`.xml`、低价值 JSON 及临时脚本，`progress/` 不再以可读的阶段 Markdown 为主。例如 `W-20261203-ci-portability/progress/full-py38.json` 只能提供命令、退出码和耗时等辅助信息，单独证明力有限；当前 `W-20261209-global-registry-p1/progress/` 也出现同类原始输出文件。
- 历史起点：2026-12-01 的 `4b0373e` 已保存 3 个升级 JSON；2026-12-03 的 `43aeabc` 开始集中保存 `.log`、`.xml` 等。不能把 12 月 3 日说成所有非 Markdown 文件的首次出现。
- 根因：验收证据归档策略失控，测试执行时把原始命令输出和机器元数据直接手工保存到工作项 `progress/`。`finalize_context.py` 只自动生成 `finalize-*.md`；现有记录规范要求阶段 Markdown，但没有禁止其他文件或提供独立的原始证据目录。
- 影响：降低工作项可读性和检索效率，混淆“阶段记录”和“原始证据”的职责，并使低价值临时文件看起来像必须长期保留的项目资料。工作流扫描主要读取 `progress/` 下的 `.md`，因此这些文件也不会被正常索引。
- 相关证据：`agent-workflow/references/record-mode.md`、`agent-workflow/scripts/finalize_context.py`、`.agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/README.md`、`.agent-workflow/30-records/work-items/W-20261203-ci-portability/validation-log.md`，以及当前 P1 工作项的 `progress/` 目录。
- 原修复方向（现已在本地实施）：明确 `progress/` 的文件边界和证据分层，增加原始证据的独立存放、命名与保留规则，并补充检查或收口约束；历史清理按独立治理工作项中的精确清单执行，当前原始活动事实保持。
- 处理：2026-12-10 在当前开发分支完成 157 个原始产物清理、引用核对、共用门禁与结构 v7，并只重写当前分支 28 个提交。全量 1417 passed / 38 skipped；组合包真实 CLI 通过。详见 [修复工作项](work-items/W-20261210-progress-artifact-governance/README.md)。
- 原验证时状态：`fixed_local` / 本地修复验证完成，checkpoint `873fe5f` 已随开发分支推送；未合并或安装。其他 refs 及其旧对象保持，后续主线整合单独决定。
- 状态：产物门禁已随 1.4.0-beta.2 预发布，2026-12-14 已在本机安装试用，见[安装核验](work-items/W-20261214-local-beta2-upgrade/validation-log.md)。历史建议目录中的三份 Markdown 通过检查。临时副本中同目录受 Git 忽略的 `.log` 仍触发 `progress_artifact_forbidden`，未发现忽略规则绕过门禁。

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
