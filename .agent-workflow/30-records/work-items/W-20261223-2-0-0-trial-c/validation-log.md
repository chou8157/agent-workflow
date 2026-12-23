# 试用 C 验证记录

## 2026-12-23 隔离试用

[修复过程与边界](progress/001-归档与迁移复验.md)包括失败轮次。以下只算修复后的包，定向复跑、命令次数与全量用例不相加。

- 由 `964c2c5` 加本轮未提交实现构建 108 文件组合包。内容 SHA-256 `5b79426e2ed58e3742c99665dcf121bc1d98c169d0eb016439adb135ec3d575f`，清单 SHA-256 `aba30b4497fbbc21e81156b43f5e9c4ec2761e9f8986b81c8ce6128bf1b8b669`。构建、包内校验、两种入口 `quick_validate.py` 和编译检查通过。macOS Python 3.8.3 执行 `pytest tests/test_workspace*.py`，347 项通过。
- V12 用本地 Git 合成仓库复核已暂存和未暂存的改动，清除仓库地址中的模拟凭据。月报和数据集均列入本地候选，仅选择月报。预览前后 70 个文件摘要相同，独立归档 25 个文件。原路径失联后可读快速包，完整恢复未带入 `.git`、源码、数据集、环境文件或嵌套空间。另测新项目独立复用，身份、权限和历史未沿用。
- V13 独立迁移脚本执行 106 次命令。隔离三套 HOME、不同路径和中央库，验证父子空间保留身份、新端补账和重建显式关系。11 月月报原有 3 条，续写后 4 条，重试仍 4 条，前后边界外各 1 条。独立受损中央库从修订 4 恢复到 5，47 个项目文件未变。增量另测先补父项、子项前中断、续办、重复导入和从保护点恢复导入前状态。
- V17 独立试用脚本留有 282 次命令记录，21 项断言全部通过。无 Git、无登记的 52 个工作项，在原目录离线后，早期及最新快照分别找回 498、509 个获准文件，65、76 条活动与引用，逐件一致。最新副本首次续写后 77 条。并发组恢复 517 个文件及 84 条唯一活动，84 处引用均有效。两次进程强杀后重试，最终 4 个有效自动包与索引一致。损坏件暂停清理，权限恢复后单独重试不重复记活动。定向测试另覆盖 7 天边界、长期停写、标记重合和 5 份上限。
- 隔离安装先从 beta.5 的 93 文件程序升级至候选，回滚后再次升级。旧脚手架不识别新参数，改在新建空目录使用旧版支持的入口。切换前后 25 个项目文件、本机配置和一份快照保持一致，再次检查无新增。日常安装包括清单的 94 个文件摘要未变。四个 v6 样本按独立开、关、继承和未配置分别升级至 v7，没有批量创建日常快照。

## 成本与限制

- 52 个工作项，初始 Markdown 正文 1 MiB。单独启动命令各收口 12 次，关闭备份中位 1.071 秒，启用 3.140 秒，增量约 2.069 秒。单份快照中位 603,354 字节，约 589 KiB。早期和最新归档激活分别耗时 2.001 和 2.273 秒，不含预览。同期另有回归进程，不能据此推算其他设备或更大规模的性能。
- 短时锁竞争会等待，并发备份可能被拒绝。已保存的收口保留，停写后单独运行 `workspace.py backup` 并核对最新历史。真实跨设备、Linux、整机断电、真实业务权限及长期日常体验未验。

## 2026-12-23 最终全量回归

- 初轮有临时归档和地址识别失败，隔离解释器还缺少子进程测试依赖。改用独立虚拟环境与源码副本。中间轮 2,310 项通过，同期黑盒并发复验发现漏写，修复并增加 7 项测试后重新执行全量。
- Python 3.10.10 执行 `python3.10 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -p experiments.frontier.validation_run --validation-report <临时报告> --tb=short -rs`。2,317 项通过，零跳过、零排除，382.27 秒。含 38 项独立临时 PostgreSQL 16.15、Neo4j Community 5.26.31 测试。只监听本机回环，结束后两个进程均已退出，端口无监听。
- 使用当前仓库 `validation_run.read_report` 核对采集范围、逐项结果和源码。运行标识 `71675536e2634c1aad8a6a15569a443f`。源码及夹具 SHA-256 `39e0538f4fa11976e360dff899fb8288784bc61f3cd7a49a35eb17d5cff3d241`。报告 SHA-256 `2cfcfe75b1a305cba9115b0bab5bb389aa3dbb905e0601e240c8e7fac6585545`。

## 收口 2026-12-23T11:37:30+08:00
- 摘要：阶段 4 完成工作空间备份、归档、同身份增量导入与迁移恢复的内部验证。修复并发收口、快照轮换中断和恢复缺口。真实异机和日常体验待验。
- 测试：最终全量 2317 项通过，零跳过，含 38 项临时数据库测试。Python 3.8 专项 347 项及 21 项黑盒核对通过。换端模拟 106 次命令，临时安装升级和回滚通过。
- 工作区差异快照（非本轮归属）：.agent-workflow/15-modules/agent-workflow-skill.md, .agent-workflow/30-records/current-status.md, agent-workflow/SKILL.md, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/project\_upgrade\_transaction.py, agent-workflow/scripts/task\_context.py, docs/compatibility.md, experiments/frontier/activity\_closeout.py, experiments/frontier/build\_release.py, experiments/frontier/skill/SKILL.md, .agent-workflow/30-records/work-items/W-20261223-2-0-0-trial-c/, agent-workflow/references/workspace-mode.md, agent-workflow/scripts/workspace.py, agent-workflow/scripts/workspace\_archive.py, agent-workflow/scripts/workspace\_assets.py, agent-workflow/scripts/workspace\_backup.py, agent-workflow/scripts/workspace\_incremental.py, agent-workflow/scripts/workspace\_inventory.py, agent-workflow/scripts/workspace\_restore.py, agent-workflow/scripts/workspace\_store.py, tests/test\_workspace\_archive.py, tests/test\_workspace\_assets.py, tests/test\_workspace\_incremental.py, tests/test\_workspace\_inventory.py, tests/test\_workspace\_recovery.py

## 2026-12-23 追加独立场景验收

前述 2,317 项对应修复前版本。完整问题和证明边界见[补验与修复](progress/002-独立场景补验与修复.md)。本轮新增 24 项仓库回归，其中两批共 21 项在对应修复前先复现失败。以下为最后一次构建和同版复跑，专项与全量存在重合，不相加。

- 实验分支 `964c2c5` 加工作区变化，108 文件组合包，结构 v7，沿用 1.4.0 构建元数据。发布清单 SHA-256 `9134ad7b994ddf376f03cdf8b494ce4c23d0d27a4ffb3f2b2b514ac97eeb460f`，包来源内容 SHA-256 `533287f18081bd984d4d43d0dce856ba4e5f2d4c759e125165756c24df15fc1b`。包完整性、基础及组合入口检查、Python 编译通过。
- Python 3.10.10 运行 `python3.10 -B -m pytest tests experiments/frontier -q -p no:cacheprovider -p experiments.frontier.validation_run --validation-report <临时报告> --tb=short -rs`。2,341 项通过，零跳过、零排除，430.23 秒。含 38 项临时 PostgreSQL 16.15、Neo4j 5.26.31 测试，两项服务退出且回环端口无监听。工作空间、交付及检查专项 724 项通过。Python 3.8 工作空间专项 371 项通过。
- `validation_run.read_report` 回查运行 `a1d8e6e396e4483b8499a25106715849`，源码及夹具 SHA-256 `be8bfc4a511ab664b9fc888f78674e116d0387d0324808c362e7814365fae4d9`，报告 SHA-256 `3d2467db19595d76bfca730d3d02a4a23b1e267812baffe1d6036d5198e0fc6e`。逐项结果与采集清单一致。

| 隔离实测 | 最终结果 |
| --- | --- |
| 餐单调研、默认登记、交付、重开、换端月报 | 72 次命令，76 项通过。盘点时可见的未选文件名未随包带出 |
| 分叉比较、父子项、共享证据、旧路径重用、选择性增量 | 167 次命令，60 项通过。缺少原件权限时保留无法比较状态 |
| 权限、期限、混合清单、撤权与同名替换 | 217 次命令，58 项通过，7 项观察单列。25 个隔离 HOME，独立核对 25 份手动包、9 份自动包和 4 份保护点，16 次恢复当时文件吻合。替换件未沿用旧授权。无权读取清单时另存副本仍可能入包 |
| 原位还原、进程中断、权限故障及绑定续办 | 183 次命令，44 项通过。中断前后原资料、接手身份、备份授权和新增记录分别核对。激活意图的新增断言见补验记录 |
| 旧场景回放 | 迁移、补账、关系和月报 106 次命令通过。V17 执行 282 次命令，逐项核对 21 项均为真。含恢复后续写、并发恢复 84 条唯一活动、两次强制中断与损坏暂停清理 |
| Git 及临时安装 | 盘点前后 70 个文件摘要不变，完整包 25 件。隔离更新、回滚、再次更新为 93 → 108 → 93 → 108 个程序文件，25 个项目文件、策略及一份快照保留，日常安装含清单 94 个文件不变 |

### 性能和容量

macOS 同机并行运行回归，以下短时样本包含进程启动。除 52 项组各 12 次以外，收口中位数均取各 3 次。不同轮次负载不同，不用中间包的最好成绩替代最后实测。

| 合成规模 | 关闭备份收口 | 开启备份收口 | 复验 |
| --- | ---: | ---: | --- |
| 6 项、60 份预置进展 | 0.296 秒 | 0.563 秒 | 最新恢复 117 件，早期恢复后再备份和第二次恢复成功 |
| 6 项、3,000 份预置进展 | 0.267 秒 | 2.218 秒 | 最新恢复 3,057 件，早期恢复后可续写和二次恢复。原包开启中位数为 3.724 秒 |
| 52 项、1 MiB Markdown | 1.318 秒 | 3.281 秒 | 旧场景 21 项核对通过 |
| 250 项、1,000 份预置进展 | 0.348 秒 | 3.918 秒 | 无变化中位 1.914 秒。同时及错开写入均自动覆盖。最终 2,774 个文件、1,012 条活动及引用恢复一致。错开写入的第二笔共耗时 7.454 秒 |

容量边界的首笔收口由原包 10.279 秒变为最终包 4.977 秒，第二项首次本地写入成功，未复现原先 5 秒超时。第 8,193 件超过硬上限，未进入备份，返回 `archive_limit` 和 `covered=false`。上一个恢复点的 8,192 件均有效，恢复后比本地少一条活动。锁等待仍有上限，慢设备不能保证同样结果。默认关闭自动备份。

## 收口 2026-12-23T12:18:12+08:00
- 摘要：阶段 4 补验已修复快照可恢复性、限期资料筛查、分叉比较、激活中断和容量提示问题。真实异机、跨周使用与联合验收待验。
- 测试：同版全量 2341 项通过，零跳过。专项 724 项及 Python 3.8 工作空间 371 项通过。独立场景复测覆盖 250 项、1012 条活动和 8192 件容量边界。
- 工作区差异快照（非本轮归属）：.agent-workflow/15-modules/agent-workflow-skill.md, .agent-workflow/30-records/current-status.md, agent-workflow/SKILL.md, agent-workflow/references/finalize-mode.md, agent-workflow/scripts/check\_workflow.py, agent-workflow/scripts/finalize\_context.py, agent-workflow/scripts/project\_upgrade\_transaction.py, agent-workflow/scripts/task\_context.py, docs/compatibility.md, experiments/frontier/activity\_closeout.py, experiments/frontier/build\_release.py, experiments/frontier/skill/SKILL.md, .agent-workflow/30-records/work-items/W-20261223-2-0-0-trial-c/, agent-workflow/references/workspace-mode.md, agent-workflow/scripts/workspace.py, agent-workflow/scripts/workspace\_archive.py, agent-workflow/scripts/workspace\_assets.py, agent-workflow/scripts/workspace\_backup.py, agent-workflow/scripts/workspace\_incremental.py, agent-workflow/scripts/workspace\_inventory.py, agent-workflow/scripts/workspace\_restore.py, agent-workflow/scripts/workspace\_store.py, tests/test\_workspace\_archive.py, tests/test\_workspace\_assets.py, tests/test\_workspace\_incremental.py, tests/test\_workspace\_inventory.py, tests/test\_workspace\_recovery.py
