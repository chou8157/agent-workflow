# 2026-12-23 联合验收

## 最终候选

- `feat-2-0-0-experiment`，基于 `9d3e3db` 的未提交修改。本地 `2.0.0-beta.1` 预览包，v7，108 个文件，打包校验和两种入口的 `quick_validate.py` 通过。未进行真实覆盖安装或对外分发。
- 交付内容 SHA-256 `00af01f5318f4099456d34779052bb1835db1ae8623e804c541791ce6da37469`，清单 `dd6b7301737a4eca289a0a465bce88315b200dc482b01c8d9669253051808fb7`，压缩包 `6b76c8f67f36cdf4eaa7a1cb4c902def1c00f6d16f72a088ad06380f29e72c31`。
- 隔离副本 `pytest tests experiments/frontier` 通过 2,402 项，用时 421.96 秒，零跳过、零排除。临时 PostgreSQL 16.15 和 Neo4j 5.26.31 覆盖原 38 项，均已停止并核对端口。Python 3.8 另跑联合与交接定向测试 100 项通过，发生在最后一轮入口文字调整前。
- 运行 ID `bcf6ade5e1944a9aa4b5ceaf5f28a13c`，源码摘要 `0fa8b0791e7c4fdea8e10710fb5854efe6735a0733b81049dc6927d9d026c60b`，可信运行输出的报告摘要 `51dcc25275ff1e1503b902c7a7576e89cfed2e2f3e2ef0234536344606ad52d4`。从当前源码读回通过。`experiments.frontier.validation_gate` 对登记簿场景返回 `ready=true`，错误列表为空。此门槛只覆盖其场景目录。

## 联合用例

按[阶段 5 清单](../../../../docs/plans/2.0.0-iteration-plan.md#11联合验收清单)分组。全量回归与独立操作存在交叉，命令数不与用例数相加。故障与修复顺序见[进展](progress/001-联合验收与修复.md)。

| 范围 | 实测与限制 |
|---|---|
| V01、V02、V18、V19、V20 | 328 条命令，184 条只读，21 条非零退出均无落盘变化。另用原生 CLI 复查父子门禁、已有矛盾、重开后原操作与新请求。最小入口、唯一目标、受阻项、多目标、换项目和规则变动按隔离样本核对。自写门禁和语义冲突仍需人或 Agent 按授权检查。 |
| V03、V06、V15 | 真实 Codex 与 DeepSeek Harness 手动加载同一完整包，双向保存、停写、回读。换 HOME、换根及原路径离线在同一台 macOS 模拟。普通无 Git 目录和历史代码项目均有对照，实体换机待验。 |
| V04、V07、V08、V09 | 旧项目组 315 条命令，75 个核对点符合预期。覆盖 Git 子目录、父仓库无关变更、无 Git 命令、重复收口、升级计划失效、发布链损坏、替代中断、隐藏名和授权外草稿。故障注入与常规重试相结合。 |
| V05 | 标准、定制、历史三组，六条路径每组各三轮，共 54 对。主动读取与工具返回分开计。详见下表。 |
| V10、V11、V14 | 登记簿及迁移组 24 份场景结果、866 条命令，检查清单无预期差异。涵盖故障、恢复代次、轮换、独立迁移、历史缺证、跨工作项同活动与独立复做。两次真实会话另做同题对照。 |
| V12、V13、V17 | 快速包可查阅且拒绝当完整包直接恢复。完整包原端离线后恢复至新路径，未带出未授权文件和复制许可。备份首次生成、无变化跳过；恢复冲突、增量重复、受限材料、轮换和故障覆盖来自回归与隔离演练。真实跨月留存时间尚未经过。 |
| V16 | 159 条命令，无执行异常。首次及重复安装、1.4.0 与 beta.5 分别更新和回退成功。切换探针退出 2，保留三类限制，即未提交构建、旧脚本直写、旧迁移器拒绝新增表。旧登记写入曾使修订达到 4，自动备份仅到 3。程序、项目、库均须分别回退。 |

## 双向交接

手动指定组合包入口，DSH 0.3.0-rc.4 配置 `deepseek-flash`，合成材料，非固定回复。四次进程退出均为 0，均交回同一完整摘要。两次只读复查的项目文件时间与内容未变。仅核对主机配置、认证文件的大小和修改时间，未做操作系统级审计。

1. Codex 首批核实 36、待确认 9。DSH 接手重算两批为 37 和 6，识别过期公共页，保存一次并停写。快速包查阅后用完整包恢复，Codex 复算第三批后为 46 和 12。只读、旧快照、截短包摘要均被拒绝，正常写入后重试未新增活动。DSH 新会话独立复算相同，三条活动均有据，未把阶段累计数相加。
2. DSH 建立并启动校对项，按原稿号第一册通过 143 字、待改 73 字，若合并编号则待改 0。Codex 核对第二册通过 202 字、待改 57 字并验证重试。DSH 只读复核两册通过 345 字、待改 130 或 57 字，保留分歧，两条活动无重复，未代签。更新入口前曾误认假设为事实。最终一轮能识别原题歧义，不能推断模型每次都能做到。
3. 本次手动接入样本达到 L2。未覆盖桌面自动发现、所有后端模型、全部语义分歧和真实长期交替使用。

## 独立会话和成本

新旧会话各用独立样本完成 REG-04、REG-07。中央检查按两页核对 4 节点 3 关系和 7 份备份，未读项目。授权汇总时关系通过，节点与时间窗口为部分覆盖，仅计入 12 月 5 日的一条活动。北站证据变化、南站窗口外、东站拒读。未全面核对历史证据正文。另由主会话设计、独立执行者实操、第三人只读审查，识别修订 9 对备份 8 的差异和名称变化。系统 Python 首次 `doctor` 正常，首次 `report` 输出部分报告并按预期退出 2，前后无 SQLite 辅助文件。

| 组别 | 状态主动字符中位数 | 接手主动字符中位数 | 调用次数（状态、接手） |
|---|---|---|---|
| 标准 | 11437 → 6297，下降 44.94% | 11920 → 6780，下降 43.12% | 8 → 6，12 → 10 |
| 重度定制 | 15961 → 10821，下降 32.20% | 16444 → 11304，下降 31.26% | 10 → 8，14 → 12 |
| 历史 | 12123 → 6983，下降 42.40% | 12149 → 7009，下降 42.31% | 12 → 10，13 → 11 |

计入返回文本后，重度定制接手降幅为 28.89%。记录、汇总、升级主动读取量反而增加约 2.69% 至 12.50%。这是可重复的路径对照，未测真实会话令牌节省或长期确认轮数。登记簿 24 个节点报告 10 次中位 1.04 秒，24 个并发命令均成功，最长等待锁约 51 毫秒。单机小样本不能外推容量上限。

## 收口 2026-12-23T14:31:06+08:00
- 摘要：阶段 5 隔离联合验收完成。真实双向交接、升级回退及旧写入器边界已核对。未切换日常安装，实体换机和长期使用仍待验证。
- 测试：最终源码全量 2402 项通过，无跳过；登记簿独立会话及三方探索材料检查通过。切换探针保留旧端直写和未提交来源限制。
- 工作区差异快照（非本轮归属）：.agent-workflow/30-records/current-status.md, CHANGELOG.md, README.md, VERSION, agent-workflow/SKILL.md, agent-workflow/assets/templates/.agent-workflow/README.md, agent-workflow/assets/templates/AGENTS.md, agent-workflow/references/finalize-mode.md, agent-workflow/references/init-mode.md, agent-workflow/references/workspace-mode.md, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/delivery\_context.py, agent-workflow/scripts/document\_baseline.py, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/resume\_context.py, agent-workflow/scripts/task\_context.py, agent-workflow/scripts/upgrade\_workflow.py, agent-workflow/scripts/workspace\_assets.py, agent-workflow/scripts/workspace\_incremental.py, agent-workflow/scripts/workspace\_restore.py, docs/compatibility.md, docs/usage.md, experiments/frontier/global\_registry.py, experiments/frontier/handoff.py, experiments/frontier/mvp\_light.py, experiments/frontier/node\_workflow.py, experiments/frontier/registry\_migration.py, experiments/frontier/skill/SKILL.md, experiments/frontier/skill/references/handoff-mode.md, experiments/frontier/sqlite\_store.py, experiments/frontier/test\_handoff.py, experiments/frontier/test\_handoff\_journey.py, .agent-workflow/30-records/work-items/W-20261223-2-0-0-joint/, tests/test\_joint\_entry.py, tests/test\_joint\_legacy.py, tests/test\_joint\_parent.py, tests/test\_joint\_registry.py
