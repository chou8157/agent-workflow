# 自检模式（check）

## 目标

检查项目工作流结构是否完整、入口是否可发现、核心记录是否可恢复上下文。

## 推荐命令

```bash
python3 path/to/agent-workflow/scripts/check_workflow.py /path/to/project
```

输出 JSON：

```bash
python3 path/to/agent-workflow/scripts/check_workflow.py /path/to/project --json
```

低风险自动补齐：

```bash
python3 path/to/agent-workflow/scripts/check_workflow.py /path/to/project --fix-low-risk
python3 path/to/agent-workflow/scripts/check_workflow.py /path/to/project --require-work-items
```

## 修复边界

- 可自动补齐：能力清单有效、结构版本与当前包模板一致时，已启用能力的缺失目录与模板文件。检查和补缺共用路径、类型和动作规则；`auto_fixable=true` 才表示当前可补。
- 仅新增缺失项，不启用其他能力、不改 `AGENTS.md` 或已有正文；健康项目、重复补缺均不写入。文件/目录类型冲突或拟写路径及祖先为符号链接时，停止该次补缺；模板缺失不标为可补。
- 缺 `WORKFLOW_VERSION`、版本不匹配或无清单时，只诊断并引导 `unified_upgrade.py plan`；不补写版本号冒充升级。整个工作流不存在时，先使用初始化入口。
- 缺 `current-status.md` 时补中性骨架，项目状态、阶段、主任务、日期均为“待补充”。结构检查通过不表示真实历史已恢复。
- 需用户确认：`AGENTS.md` 冲突、规则冲突、大量迁移、已有内容重写。
- 不确定事实：进入 `unknowns.md`，不能自动补成事实。

## 半残缺结构处理

如果项目已有 `.agent-workflow/` 但目录或核心文件不完整：

1. 先运行 `check_workflow.py --json` 识别缺失项。
2. 只有当前检查明确标为可自动补缺的路径，才用 `--fix-low-risk`；仅恢复已启用能力的缺失结构。
3. 已有文件内容不符合新模板时，不自动覆盖；先报告差异和建议。
4. 版本、清单或旧任务状态有缺口时，先走升级计划或任务迁移预检；旧目录迁移仍另给映射方案。
5. 补齐后再次运行自检，确认 `ok: true` 或列出剩余需确认项。

`--require-work-items` 额外要求任务入口、项目 YAML 字段，并检查任务缺状态；不会替项目启用 work-items。无清单或未启用 work-items 的项目，默认检查不新增缺状态提醒；旧项目原有检查范围保留。

启用交付能力后，还应检查 `30-records/delivery/` 的草稿和发布物：发布物必须有旁置元数据、报告周期、受众、内容哈希，且正文不得包含内部路径、工作项 ID、未确认判断或敏感字段。

自动交付检查当前针对 published：复用交付名称、目录链、正文/JSON 配对与身份约束；先校验 `superseded_by` 再读取目标，拒绝路径和链接绕过。正常导航 README 跳过；同名旁置 JSON（含悬空链接）作为保留名冲突诊断。检查只读，不改名、修复孤儿或迁移交付物；归档后的替代引用仍按原规则处理。

如果项目存在 `.capabilities.json`，只检查清单中已启用的能力；未启用能力缺失不算错误。能力清单无效时停止并报告，不自动修复。

清单明确启用 work-items 时，默认检查就提示“旧记录仍可读，状态待迁移”，即使任务 README 缺失仍扫描任务。该 warning 沿用 `ok=false`、退出码 1；检查不迁移任务，也不保证所有旧文案都可迁移。已有 `.state.json` 复用 `task_context.read_state` 校验，合法未知历史日期和扩展字段保持兼容。

直接 Python API `fix_low_risk(project, require_work_items=False)` 同样预检，返回值仍为 `None`。CLI 补缺后复查并报告剩余项；发生中途 I/O 失败时不承诺整体回滚，需核对已写入项与剩余缺口。

## 工作项产物治理（v7）

已有工作项的 `progress/` 递归检查普通、可读的 Markdown；原始输出不能用忽略规则跳过检查。`evidence/` 是按用户请求创建的可选目录，README 六列清单必须精确覆盖文件，并有授权、用途、期限、敏感性及内容哈希。拒绝未登记、重复/越界路径、过期、哈希变化、符号链接和特殊文件；不跟随链接读取外部内容。

产物问题为 error、`auto_fixable=false`，CLI 退出 1；`--fix-low-risk` 不迁移、不删除、不补造授权。正式 `.state.json`、能力清单、交付物元数据和事务资料仍由各自规则管理。检查器不能替用户判断“授权是否真实”或 Markdown 结论是否有价值。
