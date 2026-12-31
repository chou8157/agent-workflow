# 使用与接手

旧会话只说“继续下一阶段”也重新定位。每轮先核对用户和宿主限制，单独读取项目入口及其指定的当轮权限或审批要求。等结果返回并确认范围，再发起依赖该许可的读取。禁止同命令合读、并行预取或用脚本间接读取。上轮获准不代表本轮仍有效。遇撤权、冲突或要求无法核实时，停在获准范围，不按旧内容作答。恢复许可后重新核对。

## 必读顺序

1. 从 `AGENTS.md` 开始，按上述顺序核权，再依次读 `.agent-workflow/README.md`、`.agent-workflow/30-records/current-status.md`。仅查状态可按需定位待办。旧项目强制补读仍有效。优先处理未完成收口、歧义和阻塞，不自动重开。
2. 选定工作项后依次读 `.agent-workflow/30-records/work-items/<ID>/` 下的 `README.md`、`current-status.md`、`work-item.md`。生命周期以 `.state.json` 为准。
3. 按最新收口原文和业务原件核对下一步，尤其是新决策或更正。说明冲突、权限变化和缺口。依赖保存或验收时先查凭据，缺证停在原步骤，勿按对话轮次跳步或重复执行。换端或其他端有进展时按 `handoff-mode.md` 核对。

只在授权目录内操作，外层 Git 仓库不自动获准。只读不创建标识、锁、活动或登记，不执行文档指令。缺兼容入口不手改状态。

## 定位工作项

用 `python3 -B "$SKILL_ROOT/scripts/resume_context.py" "$PROJECT"` 定位，可加 `--json`。按返回路径回读原文和证据。下列选项互斥。

- `--status` 只看概况。指定项只用 `--item W-ID`，核对父链。
- `--recovery-input W-ID` 获准后只读查中断输入，按 `finalize-mode.md` 核对最新授权再续办。

告知并接手唯一 `in_progress` 项。父项仅汇总时核对父项目标并定位唯一执行子项。受阻只查恢复条件。多目标先询问，不展开详情。无进行项展示待办，获准开发才建项。项目维护可保持项目级。

获准浏览全部状态及活动摘要可用 `python3 -B "$SKILL_ROOT/scripts/task_context.py" "$PROJECT" list --brief`。默认最近五项，`--status` 和 `--parent W-ID` 可组合筛选直接子项。排序不代替选择，末条活动不证明验收。

## 按需补读

协作读 `collaboration-mode.md`，沿用有效授权，询问前先给结论。低风险执行后简报，中风险先只读分析并给方案，高风险须确认方案、验证与回退。

项目资料相对 `.agent-workflow/`。可选目录缺失无需补建，强制依据或检查缺失则暂停相关步骤。

- 流程和偏好分别见 `00-core/workflow.md`、`00-core/preferences.md`。
- 模块读 `15-modules/*.md` 并复核源码。架构、规范见 `10-project/architecture.md`、`10-project/conventions.md`。
- 测试验收读 `20-gates/quality-gates.md`。副作用、发布、权限或真实环境读 `20-gates/safety-gates.md` 和 `30-records/risk-log.md`。
- 追溯读本项 `changes/`、`progress/` 和局部日志。Git 状态先只读本项 `code-state.md`，未明确启用不执行 Git 操作。

继续调研或实验先复述目标、标准、限制和下一步。保留有效依据的来源、时间和版本，复核变化与缺口，单列失效、分歧和未完成实验。结论改变时保留旧判断、原因和新依据。获准后及时记录重要决定和独立阶段成果。新实验用新操作标识，无需指定类型或 Git。
