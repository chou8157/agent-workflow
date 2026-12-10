# 第三阶段验证记录

日期：2026-12-03。基线 b26caa492f124af6dd56895d2133e56a4b7a8d7e；分支 fix-phase1-capability-init-20261202。全部可写夹具使用本机临时目录，未修改真实外部项目、关系库或安装。命令、退出码与包装耗时保存于 progress 下同名 JSON，原始 stdout/stderr 保存于同名 log；独立对照结果另存 JSON。

## 最终结果

| 验证 | 实际结果 | 证据 |
| --- | --- | --- |
| Python 3.8.3 完整 tests + experiments/frontier | **1331 passed / 38 skipped**，472.09 秒，退出 0 | [原始日志（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)、[命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明) |
| Python 3.12.1 完整 tests + experiments/frontier | **1331 passed / 38 skipped / 1659 warnings**，496.37 秒，退出 0 | [原始日志（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)、[命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明) |
| 三后端组合包专项重放 | **3 passed**，17.03 秒，退出 0；仓库外 cwd、无 PYTHONPATH，包前后哈希不变 | [日志（原文件已清理，见摘要）](validation-log.md#原始产物治理说明) |
| 独立候选包构建 / verify | 87 文件；version 1.2.0、结构 v6、source dirty=true；全部哈希校验通过 | [构建（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)、[校验（原文件已清理，见摘要）](validation-log.md#原始产物治理说明) |
| 必需基础脚本与本轮修改脚本编译 | 六个脚本通过，缓存仅写临时目录 | [日志（原文件已清理，见摘要）](validation-log.md#原始产物治理说明) |
| skill 结构检查 | quick_validate 通过 | [日志（原文件已清理，见摘要）](validation-log.md#原始产物治理说明) |
| 安装版只读完整性检查 | 87 文件、1.2.0，verify 通过；未执行安装更新 | [日志（原文件已清理，见摘要）](validation-log.md#原始产物治理说明) |
| 收口后严格工作流检查 | `--require-work-items --json`：ok=true，issues=[] | [命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)0 |
| 文件及 Git 保护 | 218 个原工作项文件、本地全部 refs 不变；白名单范围与 diff 检查通过 | [命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)1 |
| 文档本地链接检查 | 32 个链接目标存在；未将远端链接可用性计入 | [命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)2 |

完整测试实际命令为 `python -B -m pytest tests experiments/frontier -q -rs -p no:cacheprovider --tb=short`，两套解释器路径见命令 JSON。pytest 计时与外层包装耗时是不同口径。宿主为 macOS，本机 Python 3.8 运行时报告 x86_64，详见 [命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)3。

38 项跳过：36 项 PostgreSQL/Neo4j 专用服务契约，加 2 项服务节点环境验证；均为环境未配置/未启用，不算通过。Python 3.12 的 1659 条警告来自现有构建器 ast.Str 及 tarfile 提取行为的弃用提醒；未在本阶段扩改构建协议。

## 先红后绿及正常对照

后续远端验证：2026-12-03 推送 169119e 后，GitHub 运行 47067329089 三组任务及全部步骤成功；覆盖 Ubuntu 22.04 / Python 3.8、Ubuntu 24.04 / Python 3.12、macOS 15 / Python 3.12 的完整回归及候选包构建校验。详见 [远端验收](progress/007-remote-acceptance.md)。下文“远端 CI 未验”为开发验收时的历史边界，本次仅更新此项，不解除其他未覆盖限制。

| 批次 | 修复前 / 采用基线 | 修复后 / 对照 | 边界 |
| --- | --- | --- | --- |
| 3A 主集合 | 88 failed / 150 passed | 同组 238 passed；基础 607 passed | 包含新增拒绝契约，不是 88 个独立缺陷 |
| 3A 补充目录链 / 危险引用 | 隔离旧源码 7 failed | 后续基础与最终整体通过 | 没有沿危险引用读取 |
| 3A 独立 CLI/API | 越界成功；缺来源留下文件 | 越界拒绝；缺来源零写入；正常生命周期两版均成功 | 草稿直发两版仍成功，O02 后移 |
| 3B 报告集合 | 45 failed / 63 passed | 首轮联合交付集合 291 passed；边界联合 329 passed；最终整体通过 | 硬链接拒绝是防误用约束，不声称旧版硬链接原子替换损坏来源 |
| 3B 独立 CLI | file/log 特定冲突退出 0 且目标变动 | 相同输入退出 2，目标保持；正常报告均退出 0 | SQLite 原有直接/符号链接保护两版保持 |
| 3A 审查兼容补验 | 旧版归档仅移动正文硬链接成功 | 当前同样成功，字节和身份保持 | 只读/移动与改写目标的约束不同 |

详见 [3A 验收](progress/002-3a-acceptance.md)、[3B 验收与误报修正](progress/003-3b-acceptance.md)、[命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)4、[命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)5、[命令（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)6。

原始失败日志保留：3A 初版一项过严硬链接断言；3B 初版 SQLite 维护副作用/错误夹具来源；本轮实现审查的符号链接加 `..`；组合包夹具漏 init 和 API 探针未带 -B。以上已分别修正并验证，不将测试错误包装为产品缺陷，也不删除失败证据。

## 证明与未证明

证明给定矩阵中 O24/O03/O17 修复效果、正常用法兼容、拒绝前后文件保护及实际组合包可用；前两阶段和其他本地链路在本轮完整集合中没有出现回归失败。

不证明行/分支覆盖率、所有外部私有调用、所有文件系统/竞态/断电、多文件事务、来源时效或正文业务结论。专用服务环境、真实客户/生产和第三阶段远端 CI 未验。完整 T301–T314 映射以及已解决/仍存在/未覆盖见 [覆盖与边界](progress/004-coverage-and-limits.md)。

上述开发验收结束时尚未 checkpoint 或推送；基线 CI 成功仅作为开工前置证据。后续获授权的本地 checkpoint 见 [提交记录](progress/006-git-checkpoint.md)。候选构建不是正式新版本，未合并 main、未发布或安装。

## 收口 2026-12-03T15:56:47+08:00
- 摘要：第三阶段 O24/O03/O17 开发及本地验收完成；覆盖与未覆盖已记录，Git 交付和远端 CI 待授权
- 测试：Python 3.8.3：1331 passed，38 skipped；专用服务环境未验; Python 3.12.1：1331 passed，38 skipped，1659 warnings; 三后端独立组合包重放 3 passed；87 文件校验、六脚本编译和 skill 校验通过
- 变更文件：.agent-workflow/30-records/current-status.md, agent-workflow/references/check-mode.md, agent-workflow/references/delivery-mode.md, agent-workflow/scripts/check_workflow.py, agent-workflow/scripts/delivery_context.py, experiments/frontier/light_cli.py, experiments/frontier/light_report.py, experiments/frontier/skill/references/network-mode.md, experiments/frontier/test_light_report.py, experiments/frontier/test_release_package.py, tests/test_delivery_context.py, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/

## 收口 2026-12-03T16:16:16+08:00
- 摘要：第三阶段实现已本地提交为 4b9848d，工作流资料随 checkpoint 归档；未推送，远端 CI 待单独授权
- 测试：10 个实现/说明/测试文件与验收及提交快照一致，29 份原始日志哈希保持；复用两解释器各 1331 passed、38 skipped，未重跑全量; 218 份旧工作项文件保持；仅当前开发分支前进，main、其他分支、远端引用和标签未变；实现暂存 diff 检查通过
- 收口后检查：安装版和候选版严格工作流检查均 ok=true、issues=[]；40 个本地文件链接有效、33 份 JSON 可解析、两条活动证据行哈希有效。完整测试仍为前述原验收结果，本次未重跑。暂存及历史原始日志的检查边界见 [checkpoint 记录](progress/006-git-checkpoint.md)。
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/

## 收口 2026-12-03T16:38:01+08:00
- 摘要：第三阶段两笔 checkpoint 已推送；169119e 对应 CI 47067329089 三环境及全部步骤通过，未合并 main、发布或安装
- 测试：GitHub API 确认三组完整回归、候选构建校验及产物上传成功；三份候选产物存在，精确绑定 169119e; 推送后远端开发分支读回 169119e，ahead/behind 0/0；工作区字节保持，仅对应远端跟踪引用更新；未重跑本地全量测试
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/README.md, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/code-state.md, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/current-status.md, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/validation-log.md, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/work-item.md, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/progress/007-remote-acceptance.md, .agent-workflow/30-records/work-items/W-20261203-phase3-io-protection/progress/remote-ci-evidence.json

## 原始产物治理说明

2026-12-10 按用户授权清理本工作项 62 个原始输出/临时产物。以上命令、结论、验收边界与阶段 Markdown 继续保留；原始文件名明确标为历史，原文件链接改为摘要说明。此处不再提供原日志逐字节复核，也不表示重新执行过历史测试。

历史变更清单和命令中的路径只说明当时发生的操作；正文中“已归档”等措辞为当时状态。清理明细、备份与历史映射见 [PF-003 治理工作项](../W-20261210-progress-artifact-governance/README.md)。
