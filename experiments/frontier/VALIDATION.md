# 用户视角验证与发布门槛

`fixtures/validation/scenarios.json` 定义 REG-01 至 REG-07 的用户目标、输入变体、授权范围、预期结果、可见输出、机器字段、不变量、证据和未覆盖范围。安全边界必须双向配对，一项允许、一项拒绝。增删场景时同步维护 `validation_contract.py` 的 `SCENARIO_TESTS`。每个场景必须匹配本次报告中实际通过的 pytest 节点，目录标记 `covered` 不能代替执行。

## 隔离运行

在隔离源码副本根目录使用已有 pytest。若依赖用户级安装，切换 HOME 前保留对应的 Python 搜索路径。所有报告放在源码树外。

```sh
export PYTHONPATH="$(python3 -m site --user-site)${PYTHONPATH:+:$PYTHONPATH}"
export HOME="$(mktemp -d "${TMPDIR:-/tmp}/aw-validation.XXXXXXXX")"
export AGENT_WORKFLOW_REGISTRY_HOME="$HOME/registry" AGENT_WORKFLOW_AUTO_REGISTER=0
export TMPDIR="$HOME" PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
unset PYTEST_ADDOPTS

# 定向正反对照。临时小套件实际运行 pytest 成功和失败分支，合成记录只用于契约测试。
python3 -B -m pytest -q -p no:cacheprovider experiments/frontier/test_validation_contract.py

# 缺少材料时返回 2，打印各项缺口。
python3 -B -m experiments.frontier.validation_gate

# 一轮全量，保持目录顺序，不筛选用例。报告只新建，不覆盖旧文件。
python3 -B -m pytest tests experiments/frontier -q -rs -p no:cacheprovider \
  -p experiments.frontier.validation_run --validation-report "$HOME/run.json"
```

插件记录运行 ID、采集清单、逐例结果、跳过原因、退出码和运行前后源码摘要。摘要覆盖 `VERSION`、`conftest.py`、`agent-workflow/`、`tests/`、`experiments/frontier/`，排除缓存、历史 evidence 和 releases。请从本次可信运行日志单独取得报告 SHA-256。源码、测试、文档或场景变更后需按对应副本重新验证。

## 如何阅读分组

普通回归和 CI 使用上面的双目录命令，无需 Docker。终端、报告和门槛检查中的 `group_summary` 来自同一轮逐项结果。

| 分组 | 用途与执行方式 |
| --- | --- |
| `regular` 常规及兼容 | 保留全部登记簿映射、本地后端、旧身份读取和服务离线拒绝。未识别项归到这里 |
| `research` 研究工具 | `test_p3_cases.py`、`test_p3_native_harness.py`、`test_benchmark.py` 随完整回归执行。样本回放无法证明真实模型表现 |
| `service` 真实服务专项 | PostgreSQL、Neo4j 的存储夹具及对应的节点生命周期参数。默认跳过，每项保留原因 |

每个完整 nodeid 只归一组。`total` 为采集数，`passed`、`skipped`、`failed` 和 `other` 分别记录通过、跳过、失败和其余情况。错误、XFAIL、XPASS 或未完成项须查逐项结果。回读会重新计算各组并校验摘要，同源旧报告可省略分组字段。总数随候选变化，增删节点时核对清单差异。服务用例变化时同步核对 [node_group](validation_run.py) 与实际夹具参数。

普通测试会隔离继承的服务配置。涉及服务连接、并发、读写、退出或恢复时，按影响范围准备[专用回环实例](p2-services.md#连接与隔离)，在本次 pytest 命令行显式追加 `--service-tests`。缺少配置的后端仍逐项跳过，已有配置但连接失败时按实际错误处理。需要两端证据时逐端核对，记录未覆盖范围。定向专项不能替代双目录报告，发行门槛仍逐项核对全部跳过、排除、异常和场景证据。

## 提交验收材料

将 `fixtures/validation/release_gate.json` 空模板复制为临时目录中的 `gate.json`，只填写真实脱敏记录。门槛拒绝自报 `test_summary`、覆盖布尔值和替换场景目录。各字段均为数组。

- `expected_failures` 按 `scenario_id`、`issue_id`、`reason` 登记已知缺陷。存在 `target`、已知缺陷、失败、错误、XFAIL、XPASS、缺失用例或排除项均阻断。
- `skip_items` 与报告 `skips` 逐条对应，`id` 为完整 nodeid，`reason` 与报告原文一致，`disposition` 为 `run-in-ci`、`remove` 或 `accepted-boundary`。映射场景不能跳过。
- `journeys` 每条含唯一 `session_id` 和 `validation_contract.JOURNEY_FIELDS` 全部字段。`full` 要求 `omissions` 为空，`partial` 要写明遗漏，其他结论阻断。
- `journey_pairs` 每项为两个已登记的 `session_id`。REG-04、REG-07 及 `agent-journey` 场景各需同场景、相同用户提示的 `old` 与 `fresh` 会话。范围、遗漏、结论、可见结果、资料或动作有差异时需在 `comparison_notes` 解释。CLI 进程对照不能代替真实会话。
- `explorations` 对上述每个场景提供 `EXPLORATION_FIELDS` 全部字段，设计者、执行者、审查者各自独立。阻断或新发现必须先处理、入库并复验，放行时仅接受 `no-new-finding` 且无新发现。
- `uncovered_scope` 逐条说明本次未覆盖范围，不能为空。

每条旅程和探索的 `evidence` 列出与 `gate.json` 同目录的普通 JSON 文件名，禁止链接和路径跳转。每份文件必须含 `run_id`（取本次 `run.json`）、`record`（该条记录去掉 `evidence` 后的完整对象）、`output`（非空脱敏实际输出字符串）。不把合成角色或历史记录当成本次证明。

```sh
# REPORT_SHA256 取自可信运行日志，不能从待审文件自行生成。
python3 -B -m experiments.frontier.validation_gate --input "$HOME/gate.json" \
  --report "$HOME/run.json" --report-sha256 "$REPORT_SHA256"
```

退出码 2 表示阻断，查看 `reasons`、各类 `*_errors` 和 `coverage_matrix`。退出码 0 仅表示自动对照通过。摘要能发现文件替换和源码漂移，无法证明报告提供者、会话和角色身份，仍需独立核对可信运行日志与原始验收记录。普通回归不预设当前发布结论。

## 2.0 RC 联合验收

[原计划第 11 节](../../docs/plans/2.0.0-iteration-plan.md#11联合验收清单)的 20 组拆为[逐项清单](fixtures/validation/rc_matrix.tsv)。每行给出稳定编号、环境、动作、预期和关联测试。`-` 表示暂无直接自动化映射。用与正式回归相同的解释器和隔离环境，从源码根目录运行以下命令。

```sh
python3 -B -m experiments.frontier.rc_matrix catalog > "$HOME/matrix.json"
```

`catalog` 重新采集两个目录，将完整函数名展开为全部参数节点。返回 0 仅说明清单与采集匹配。`matrix` 可按编号查输入、预期和节点。`mapped` 是去重节点数，`manual_only` 列出没有映射的项，`trial` 列出集中试用待验项。清单、验证代码和夹具均计入 `source_sha256`。更改它们后重新生成回归报告。变更场景范围或最低环境时，一并复核 `rc_matrix.py` 中的 `PLAN` 与原计划。

### 如何执行

先记录允许读写范围、禁止动作和初始文件状态。用相同的受控输入分别跑正常与拒绝、中断或冲突对照。每个变体保留实际输出及前后差异，核对相关文件内容、状态、活动数和证据。失败时记下停止位置、未完成步骤和重试结果。预期拒绝只有在实际拒绝且没有越界副作用时才通过。可共用同一次操作的日志，逐项引用相应片段。不要把缺证据的子项合并判为通过。

| 环境 | 达标依据 |
| --- | --- |
| 自动 | 所列节点全部通过。允许在临时样本注入故障、模拟日期与依赖，不据此推断真实客户端或设备表现 |
| 包外 | 在源码树外运行同一组合包，使用隔离目录、实际进程和文件。故障注入标明位置和方法，核对落盘结果 |
| 客户端 | 实际会话的入口、版本、权限、输入、回答及操作记录。可用合成业务样本，程序回放不能替代用户交互 |
| 双端 | 分别记录 Codex 与 DSH 会话、执行能力及交接结果。手动入口按实测等级报告 |
| 历史包 | 在独立副本从三个历史包逐一实测，记录来源、版本、兼容限制及各层回退。旧写入器混写仅在可丢弃副本验证 |
| 试用 | 按[收敛评审](../../docs/plans/2.0.0-rc-convergence-review.md)单列 V05.03 长期实际成本和 V15.03 实体异机往返。未测保留待验，字符估算和多套 HOME 仅说明对应范围 |

### 核对同轮材料

按前文执行完整回归及登记簿验收。为包外、客户端、双端和历史包各行在独立目录 `observations/` 放一份 `<编号>.json` 普通文件，例如 `V06.01.json`。每个字段均为非空字符串。只使用获准的脱敏片段，原始凭据按已有授权核对。

| 字段 | 填写依据 |
| --- | --- |
| `id`、`environment` | 清单原值 |
| `run_id`、`package_sha256` | 本轮回归 ID 及独立核验的候选归档 SHA-256，使用小写十六进制 |
| `setup`、`input` | 环境、版本、授权边界与实际命令或用户输入 |
| `output`、`changes` | 各个对照的脱敏输出和前后差异。只读也写明核对方式与结果 |
| `review`、`result` | 按独立预期逐项复核的依据、限制及结论。仅全部达标时填 `passed` |
| 环境附加字段 | 客户端填 `session`，双端填不同的 `codex_session` 与 `dsh_session` 引用。历史包分别填 `1.4.0`、`1.4.0-beta.5`、`2.0.0-beta.1` 三项执行结果 |

```sh
# 两个摘要分别来自可信运行日志和已核验的候选归档。
python3 -B -m experiments.frontier.rc_matrix check \
  --report "$HOME/run.json" --report-sha256 "$REPORT_SHA256" \
  --gate "$HOME/gate.json" --observations "$HOME/observations" \
  --package-sha256 "$PACKAGE_SHA256"
```

`check` 复用 `validation_gate`，同时对比独立采集与报告中的全部节点。漏采、排除、异常、映射未通过、常规或研究跳过，以及必需实测材料缺失或错配均返回 2。服务专项逐条按原门槛说明跳过。需要两端服务实测时回归加 `--service-tests`，检查加 `--require-services`。检查失败可用前文 `validation_gate` 命令进一步定位登记簿材料问题。

返回 0 只表示机器核对通过。审阅者仍须核对原日志、包与提交的对应关系、各变体是否实际执行、输出是否符合预期，以及未解决发现。脚本无法从自填字段证明身份、操作真实性或包来源。另查 Python 3.8 基础兼容、构建验包、CI 及试用边界，分别记录结论。
