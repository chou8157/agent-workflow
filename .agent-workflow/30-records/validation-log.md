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
- 公开日志 API 返回 403，网页要求登录，当前浏览器服务不可用，具体失败用例未取得；原本地验收保持原结论，远端失败待核查。原始平台事实见[远端 CI 证据（原文件已清理，见摘要）](work-items/W-20261202-phase1-capability-init/validation-log.md#原始产物治理说明)，未开始第二阶段或改动 CI 配置。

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

### 2026-12-08 - 候选能力想法扩充验证

- 验证对象：候选能力想法记录新增的两条主线，以及公共状态候选能力摘要和进展日志入口。
- 实际执行：当前安装版 `check_workflow.py .`、`git diff --check`、工作树只读核对。
- 结果：工作流结构检查通过（“已满足本次检查的结构和字段要求”）；差异空白检查通过；工作树变更限定为四份记录文档（候选能力想法、公共状态、进展日志、验证日志），未创建分支或提交。
- 证明范围：记录文件可读取、入口链接和工作流结构未破坏；不证明两条新能力已定义、实现、验证或获得版本安排，分析中的现状判断来自源码与既有记录核对，未新增产品证据。

### 2026-12-08 - AOCI-CODE 调研记录验证

- 验证对象：新增调研笔记 `docs/research/2026-12-08-aoci-code-reference.md`，以及公共状态与进展日志中的入口。
- 实际执行：当前安装版 `check_workflow.py .`、`git diff --check`、新文档与相对链接目标存在性核对、工作树只读核对。
- 结果：工作流结构检查通过；差异空白检查通过；相对链接目标存在。本轮变更限定为调研笔记一份新文档及公共状态、进展日志两处更新；工作树累计未提交变更仍含此前的候选能力想法与验证日志补记（同日、已单独记录），未混入产品实现或其他文件。
- 证明范围：文档可定位、结构未破坏；**不证明调研内容已实测验证**——机制、规模与安全结论均转自官方文档与第三方资料并已标注来源，规模区间为推算，“浅集成、按需启用”为建议立场而非决策，AOCI 效果与安全均未做流量、行为或效果实测。

### 2026-12-08 - 遗留问题核实与看板验证

- 验证对象：外部分析文档 10 条遗留问题的真实性与修复风险，以及新增的遗留问题公共看板。
- 实际执行：#1~#5 在临时目录（`/var/folders/.../aw-probe-*`）行为复现，未改动任何产品文件；#6~#10 源码静态核实并 `git show v1.2.0` 对比；`tests/` 基线 609 passed（当前解释器）；随后安装版 `check_workflow.py .`、`git diff --check`、看板链接目标核对。
- 结果：#1/#2/#4/#5 行为复现成立；#3 三个子现象复现成立（"可能"误杀、`SW-203` 误杀、`W-alpha-1` 生成/发布通过且检查拒绝），"2030 年失效"经复现证伪；#6/#7a/#9/#10 源码核实成立，#7b/#8 部分属实并修正归因。工作流结构检查通过、差异空白检查通过，工作树变更限于看板一份新文档及公共状态、进展日志、验证日志更新。
- 证明范围：证明问题在 1.3.0 源码/行为层面真实存在、修复方向在既定约束下可行；**不证明任何修复已完成或验证通过**（尚未修复）。行为复现仅覆盖 #1~#5 的典型触发路径，非穷举；#6/#7/#10 的崩溃与并发时序为静态推理，未做注入实测。测试基线仅 `tests/` 目录、单解释器。

### 2026-12-08 - 看板详情文件验证

- 验证对象：`fix-backlog/` 目录（看板 README + 12 份 BUG 详情文件）及公共状态、进展日志入口更新。
- 实际执行：安装版 `check_workflow.py .`、`git diff --check`、看板总表 12 个详情链接逐一核对目标存在、抽查详情文件模板完整性、旧 `fix-backlog.md` 移除核对。
- 结果：工作流结构检查通过；差异空白检查通过；12 个链接目标全部存在，模板段落完整；旧单文件已移除，工作树变更限于看板目录、公共状态、进展日志、验证日志。
- 证明范围：详情文件可读取、结构与链接完整；**不证明修复方案已定或任何修复已验证**——修复方向与验收标准是核实结论与建议，最终方案以申领后工作项产出为准。

### 2026-12-08 - 本地文档 checkpoint 预检

- 对本次归档的记录文档执行范围核对与检查：安装版 `check_workflow.py . --require-work-items --json` 返回 `ok`、`issues=[]`；`git diff --check` 与暂存内容空白检查无诊断；看板总表 14 处链接目标全部存在；工作树变更限定为白名单（4 份记录更新、`fix-backlog/` 13 份、`docs/research/` 1 份），暂存区无产品实现或其他文件混入。
- 本次只验证文档与本地归档条件，未运行产品回归、实际发布或远端 CI；归档内容不构成任何修复、集成或立项授权。

### 2026-12-08 - 全局登记三路线最终验证

- 验证对象：隔离实验 `experiments/global-registry-route-validation/` 的扫描、JSON、SQLite 三路线及组合，以及现有 `node_workflow/file_store/sqlite_store/storage_common` 基础回归。
- 最终实际执行：从仓库根目录运行五个三路线测试文件，`83 passed in 14.17s`；运行四个现有基础测试文件，`179 passed, 2 skipped in 61.25s`。原始结果分别为 `results/final-routes.junit.xml` 与 `results/final-frontier-reuse.junit.xml`；跳过项为未启用的 PostgreSQL/Neo4j 服务环境。
- 三路线测试覆盖统一初始化/发现/迁址/DAG/分页/只读/8 进程并发/备份/损坏契约，以及各路线锁、原子替换或事务、SIGKILL 提交断点、恢复和组合迁移；100 项目、99 边浅层星形 DAG 微基准已独立执行三轮，原始 JSON 与汇总一致。
- 未覆盖：稳定版正式接入、真实项目副本、完整发行包、真实断电/整盘故障、网络文件系统、Windows、多用户、跨设备、多 worktree 和大规模压力。测试数包含公共与专项重叠场景，不代表同等数量的独立故障。

### 2026-12-09 - 全局登记最终方案文档复核

- 验证对象：最终合并方案、P1 文件/功能/接入/验收预算及成本表达偏好。
- 实际执行：方案代码围栏、25 文件预算、V01–V12 完整性和工期估算残留检查；`git diff --check`；工作区 `python3 -B agent-workflow/scripts/check_workflow.py . --require-work-items --json`。
- 结果：文档结构与预算核对通过，差异空白检查无诊断；工作流检查返回 `ok=true`、`issues=[]`。此前误用当前脚本不支持的 `--strict` 参数，已改用实际支持的命令，不记为内容检查失败。
- 证明范围：只证明方案文档和当前工作流结构可检查；未开始正式功能实施，未以原型结果替代 P1 的 12 组正式验收，未修改稳定运行代码、安装版或真实外部项目。

### 2026-12-09 - 全局登记 P1 开发前准备验证

- 验证对象：`W-20261209-global-registry-p1` 的需求、25 文件预算、CLI/JSON/存储/接入约束、V01–V12 映射和开工边界。
- 修改前产品基线已执行：稳定 `tests/` 为 `609 passed in 69.17s`；frontier node/file/sqlite/storage 四个测试文件为 `179 passed, 2 skipped in 93.95s`，跳过项为未启用的 PostgreSQL/Neo4j 服务场景。
- 文档实际执行：25 文件连续编号、V01–V12、代码围栏和占位符检查；`git diff --check`；`python3 -B agent-workflow/scripts/check_workflow.py . --require-work-items --json`；`task_context.py show` 及运行代码目录 diff 核对。
- 结果：文档结构检查通过，差异空白检查无诊断；工作流检查 `ok=true`、`issues=[]`；工作项仍为 `planned`，`agent-workflow/` 与 `experiments/frontier/` 没有本轮运行代码 diff。
- 证明范围：证明开发输入和修改前基线已准备好，不证明 P1 功能或 V01–V12 已完成。未开始开发，未提交、推送、发布、迁移真实项目或同步安装版。
- 后续范围确认归档：用户确认旧独立 frontier 网络不进入 P1 迁移，只有统一事务升级自动补登记；直接 `apply-safe` 后续显式 `reconcile`。更新后再次执行工作流检查和 `git diff --check` 均通过，无待澄清的开发前置项，工作项仍为 `planned`。

### 2026-12-09 - 全局登记 P1 新会话接手入口复核

- 发现公共状态仍指向旧 1.3.0 发布工作项，已改为指向 `W-20261209-global-registry-p1`，并补齐最终方案、开发前准备、两项范围确认和修改前基线入口；P1 生命周期继续保持 `planned`。
- 实际执行 `git diff --check`，无诊断；`python3 -B agent-workflow/scripts/check_workflow.py . --require-work-items --json` 返回 `ok=true`、`issues=[]`。
- 实际执行 `python3 -B agent-workflow/scripts/task_context.py . show W-20261209-global-registry-p1 --json`，读取到主工作项且状态为 `planned`；`git diff -- agent-workflow experiments/frontier` 无输出。
- 证明范围：公共入口已能从项目状态恢复到 P1 的权威准备文档，且未改动运行代码；不证明 P1 已实现、V01–V12 已通过或真实新会话已经执行开发。本轮未重跑产品测试，未提交、推送、发布或同步安装版。

<a id="review-beta2-20261214"></a>

### 2026-12-14 - 1.3.0 与 1.4.0-beta.2 缺陷复核和看板登记

- 使用本地标签 `9b8f0cf` 和 `ea7622b` 对应的完整组合包，`release_package.py verify` 分别校验 87、92 个文件。三名子 Agent 分组复核，另用独立 Git 基线、CLI、SQLite 与文件系统对照。详细触发条件、观测结果及后续验收见[公共看板](fix-backlog/README.md)各条的验证记录。
- 收口与交付复测覆盖已跟踪、未跟踪、无 Git、动态与固定证据、草稿直发、审批时间、手动改稿和存量检查。升级与交付故障证据来自同日隔离副本的强杀、写入前变更、只读文件和子进程文件大小限制实验，不能据此推算实际发生频率。
- 登记簿检查覆盖 CLI、迁址、禁环及回退读取范围。按发行 CI 范围收集 1,526 项，与路线原型 83 项无交集。单独执行原型 83 项和正式登记簿定向 46 项，均通过。未重跑完整 CI，未在外部业务原件上做升级或故障注入。
- `apply-safe` 从 v6 升至 v7 后显示 `7 -> 7`，读回结构版本为 7。记录为执行后状态的显示问题，不计入本批产品缺陷。Git 忽略目录的产物门禁对照见 [PF-003](pending-fixes.md)，禁环维护风险见 [R009](risk-log.md)。
- 本次只登记缺陷与复核结论。新增 7 条，调整 4 条定级，仅补充 3 条待认领问题的证据，另 5 条回写预发布状态。未认领修复或指定迭代，未变更已完成工作项。
- 登记后核对了总表与 19 份详情的编号、定级、发布渠道和认领信息，检查了相对链接与锚点。14 条待认领中必须修 5 条、值得修 5 条、顺手修 4 条。安装版 `check_workflow.py --require-work-items --json` 返回 `ok=true`、`issues=[]`，`git diff --check` 无诊断。

### 2026-12-14 - 迭代规划同步核验

- 安装版 `check_workflow.py . --require-work-items --json` 返回 `ok=true`、`issues=[]`，`git diff --check` 通过。已核对优先级表和本次差异中的本地链接。
- 原五条候选主线正文与既有登记簿接入记录均保留。本次仅核验规划文档和工作流结构，未执行跨 Agent 接手、非 Git 收口或跨设备迁移测试。
