# 验证记录

## 记录规则

- 只记录真实执行过的测试、命令或人工验收。
- 未验证时写明原因和建议补验动作。

## 记录

### 2026-07-04 - 脚本 TDD 验证

- 验证对象：`check_workflow.py` 和 `scaffold_workflow.py`。
- 验证方式：`python3 -m pytest /private/tmp/agent-workflow-tdd -q`。
- 结果：`5 passed`。
- 未覆盖风险：测试目录在 `/private/tmp`，不是项目内长期测试套件。

### 2026-07-04 - Skill 基础校验

- 验证对象：`agent-workflow/` skill 结构。
- 验证方式：`python3.10 /Users/yizhoucp/.codex/skills/.system/skill-creator/scripts/quick_validate.py agent-workflow`。
- 结果：`Skill is valid!`。
- 未覆盖风险：只校验基础格式，不代表真实项目效果。

### 2026-07-04 - 本地前向测试

- 验证对象：初始化、迁移映射、记录沉淀三个典型场景。
- 验证方式：使用 `/private/tmp` 中的模拟项目执行脚手架、自检和手工记录流程。
- 结果：init、migrate、record 三类本地模拟均通过。
- 未覆盖风险：不是独立子智能体实测，也不是真实业务项目。

### 2026-07-06 - 中文化修复验证

- 验证对象：中文化后的本地版和安装版 `agent-workflow`。
- 验证方式：
  - `python3.10 .../quick_validate.py agent-workflow`
  - `python3 -m pytest /private/tmp/agent-workflow-tdd -q`
  - `python3 -m py_compile agent-workflow/scripts/check_workflow.py agent-workflow/scripts/scaffold_workflow.py`
  - 对安装版执行英文主体复扫。
- 结果：skill 校验通过，测试 `5 passed`，脚本编译通过，安装版未发现明显英文说明段落残留。
- 未覆盖风险：仍保留必要英文文件名、目录名、命令参数和代码标识符。

### 2026-07-06 - 当前项目工作流自检

- 验证对象：当前项目 `AGENTS.md` 和 `.agent-workflow/` 结构。
- 验证方式：`python3 agent-workflow/scripts/check_workflow.py . --json`。
- 结果：通过，输出 `ok: true`，`issues: []`。
- 未覆盖风险：自检只验证结构完整性，不验证真实项目试用效果。

### 2026-07-15 - 多工作项与升级能力验证

- 验证对象：任务块、版本化升级脚本、当前项目工作流结构和 skill 格式。
- 验证方式：
  - `python3 -m pytest tests -q`
  - `python3 -m py_compile agent-workflow/scripts/check_workflow.py agent-workflow/scripts/scaffold_workflow.py agent-workflow/scripts/task_context.py agent-workflow/scripts/upgrade_workflow.py`
  - `python3 agent-workflow/scripts/check_workflow.py . --require-work-items --json`
  - `python3 agent-workflow/scripts/upgrade_workflow.py . status --json`
  - `python3.10 /Users/yizhoucp/.codex/skills/.system/skill-creator/scripts/quick_validate.py agent-workflow`
- 结果：测试 `7 passed`；脚本编译、严格结构自检、升级状态和 skill 格式校验均通过。
- 未覆盖风险：未在真实业务项目试跑任务切换、升级建议人工合并和 Git/worktree 适配。

### 2026-07-16 - 安装版同步验证

- 验证对象：Codex skills 安装版 `agent-workflow`。
- 验证方式：安装版 `quick_validate.py` 与排除 `__pycache__/` 的本地/安装版目录对比。
- 结果：安装版格式校验通过，目录内容无差异。
- 未覆盖风险：重启 Codex 后的真实项目试跑尚未执行。

### 2026-09-10 - GitHub 基线与接手验证

- 验证对象：Git 仓库状态、项目测试、工作流结构、工作流版本和 skill 格式。
- 验证方式：
  - `git status --short --branch`、`git remote -v`、`git log -1`
  - `python3 -m pytest tests -q`
  - `python3 agent-workflow/scripts/check_workflow.py . --require-work-items --json`
  - `python3 agent-workflow/scripts/upgrade_workflow.py . status --json`
  - `python3.10 /Users/yizhoucp/.codex/skills/.system/skill-creator/scripts/quick_validate.py agent-workflow`
  - 排除缓存目录后对比本地 `agent-workflow/` 与 Codex 安装版
- 结果：`main` 跟踪 `origin/main`；测试 `7 passed`；严格结构自检通过；工作流版本为 2 且已是最新；skill 格式有效；接手更新前源码与安装版无差异。
- 未覆盖风险：尚未执行真实业务项目的完整闭环试跑。

### 2026-12-02 - 三阶段开发交接记录验证

- 验证对象：公共接手状态、决策/进展记录、三阶段方案及源文档的保留情况。
- 实际执行：当前安装的 `check_workflow.py . --require-work-items --json`、文档链接与代码围栏检查、四份规划文档 SHA-256 前后比对、`git diff --check`，以及 10 个工作项 `.state.json` 的只读核对；Python 使用 `-B`。
- 结果：严格检查 `ok=true`、`issues=[]`；文档检查通过；四份规划文档内容未变；现有工作项均 completed，未创建开发工作项。
- 证明范围：当前工作流结构与接手文档可读取，方案内容保留；不代表三阶段已实施、修复回归通过、独立包验收完成或实际新会话已接手。未修改实现，因此未重跑产品测试。

### 2026-12-02 - Review 开发约束核对与文档验证

- 核对依据：三份定稿方案；配置/初始化、task_context.read_state → validate_state、finalize 指纹、交付写入、light_report.write_report、file_store._write 和完整包构建源码。确认报告没有目录 fsync、发行清单由构建生成；其余提醒按已定稿范围限定，未将外部措辞直接作为事实。
- 实际执行：当前安装的 `check_workflow.py . --require-work-items --json`、9 份工作流/规划文档的本地链接及围栏/折叠结构检查、开始修改前文件快照与四份规划 SHA-256 比对、`git diff --check`；Python 使用 `-B`。
- 结果：严格工作流检查 `ok=true`、`issues=[]`；87 处本地链接检查无缺失，新接手锚点存在，结构及差异空白检查通过；三份方案和源文档完全不变，产品/测试源码与工作项状态保持原样。
- 证明范围：开发约束与现有方案/实现已作静态核对，工作流文档可接手。未重跑外部缺陷复现、产品回归、Python 3.8 完整运行包或远端 CI；这些是后续阶段验收要求，不能以本次文档检查替代。未开始开发、提交、推送、安装或发布。

### 2026-12-03 - 工作流资料归档核验

- 合并点 `86d795a` 的双亲核对为 `43aeabc` 和本地 main 的 `4b0373e`；原 27 份资料恢复哈希一致。本轮更新接手记录前后，12 个产品相关文件、12 份原始验收证据、其余受保护文件及原有分支/标签引用核对通过。
- 安装版严格工作流检查 `ok=true`、`issues=[]`；13 份待归档 Markdown 的 94 处本地链接、代码围栏及折叠结构检查通过；`git diff --check` 通过。
- 本轮没有修改产品实现，未重跑本地产品测试；原测试结论仍对应 2026-12-02。推送与远端矩阵结果待实际核对，详见[归档记录](work-items/W-20261202-phase1-capability-init/progress/004-workflow-git-delivery.md)。

### 2026-12-03 - 开发分支远端核验

- `557b602` 已推送当前开发分支，远程 main 仍为 `e80b793`。Actions run `47032062008` 已结束：两组 Ubuntu 回归失败，macOS 因 runner 不受支持而未执行，构建及保存产物被跳过，不能宣称 CI 全通过。
- 公开日志 API 返回 403，网页要求登录，当前浏览器服务不可用，具体失败用例未取得；原本地验收保持原结论，远端失败待核查。原始平台事实见[远端 CI 证据](work-items/W-20261202-phase1-capability-init/progress/remote-ci-evidence.json)，未开始第二阶段或改动 CI 配置。

### 2026-12-04 - 候选能力想法记录同步验证

- 验证对象：新增的候选能力记录，以及公共状态和进展日志中的入口。
- 实际执行：`python3 -B agent-workflow/scripts/check_workflow.py .`、`git diff --check`、当前分支和工作树只读核对。
- 结果：工作流结构检查通过；差异空白检查通过；当前仍为 `main...origin/main`，本次仅有四份文档变更/新增，未创建分支或提交。
- 证明范围：记录文件可读取、入口链接和工作流结构未破坏；不证明候选能力已经定义、实现、验证或获得版本安排。

### 2026-12-04 - 本项目发布流程与经验索引验证

- 验证对象：新增发布流程、发布经验索引，以及本地工作流路由和公共记录；本次开始时已有四份候选想法相关未提交文档，保留这些内容。
- 实际执行：当前安装版 `check_workflow.py . --require-work-items --json`、本轮新增的 19 处相对链接及 Markdown 围栏检查、`git diff --check`，并对两份未跟踪新文档单独执行 `git diff --no-index --check`。
- 结果：严格工作流检查 `ok=true`、`issues=[]`；新增链接目标存在。首次检查发现新文档三处行尾空格，修正后格式检查无诊断；no-index 返回 1 表示与空文件不同，不作为格式失败。
- 保留核对：基于修改前 1461 个受管或未忽略文件的哈希和 Git 引用快照，变更限定为本次两份新文档及六份既有工作流文档；原日志全文前缀、候选能力想法正文、历史工作项与证据、产品源码和版本、Git 引用保持。本轮未提交或推送。
- 证明范围：文档可定位、工作流结构通过、变更范围受控。未运行产品回归或真实发布，不证明新流程已减少返工、长期收集一定完整或跨项目通用；后续使用及反例需继续留证。
- 用户确认同步后复核：已有流程与经验索引、工作流入口及公共状态均存在；安装版严格检查再次 `ok=true`、`issues=[]`，两份新增文档的 9 处相对链接和差异格式检查通过。本次只补充确认记录，未重复新建文档或启动发布。

### 2026-12-04 - 工作流文档 checkpoint 预检

- 对本次九份文档执行范围核对；原暂存区为空，工作树变更与精确白名单一致。
- 安装版 `check_workflow.py . --require-work-items --json` 返回 `ok=true`、`issues=[]`；相对 HEAD 新增的 21 处本地链接均存在，代码围栏与差异空白检查通过，三份既有日志的历史正文完整保留。
- 三份未跟踪新文档分别执行 no-index 格式检查，无诊断；本地 Git 引用与文件内容已保存操作前快照，供提交后核对范围和保留情况。
- 本次只验证文档与本地归档条件，未运行产品回归、实际发布或远端 CI，不把历史测试和发布结果用于证明本次提交。
