# 验证记录

## 2026-12-03 基线与范围

- 基线 845165d，干净工作区，原开发分支；第二阶段 checkpoint 保留。
- 未修复的原试跑集合：python3 -B -m pytest experiments/frontier/test_real_project_trial.py -q -p no:cacheprovider --tb=short，Python 3.8.3，5 passed，4.70 秒。
- 旧远端证据在第二阶段工作项中保留：两组 Ubuntu 同一用例失败，macOS runner 不受支持；不是本项修复后的结果。
- 官方 runner-images 当前 README 支持表包含 macos-15（arm64）、不再列出 macos-14；blob a69cab6b34307d373b1aedeb5a60891dd18f2bdf。GitHub hosted runners 文档同样列出 macos-15。这里只证明标签有官方依据，不能替代真实调度验收。

## 2026-12-03 缺陷回归与独立操作

- 新增回归先在未修复源码执行：2 failed、5 passed，7.52 秒。两项均命中硬编码目录导致的 FileNotFoundError，不将其计为两个独立缺陷，见 `progress/baseline-regression.log`（历史文件，已清理）。
- 删除专属临时目录参数后，同一集合 7 passed，9.42 秒。覆盖 TMPDIR、中文/空格路径、成功与副本创建异常的清理、原来源哈希及输出脱敏，见 `progress/targeted-py38.log`（历史文件，已清理）。
- 独立真实 CLI 在仓库外 cwd、显式系统 TMPDIR 运行，未使用 mock；11 项检查全部 true，原来源保持、临时目录为空、报告无临时绝对路径，见 `progress/independent-cli.json`（历史文件，已清理）。首次夹具准备误指 fixtures/nodes，试跑主体尚未开始；改为真实 fixtures/p4/nodes 后完成，不计为产品缺陷。
- 基础集合 433 passed，96.82 秒；完整两套结果待完成后另记，不借用第二阶段通过数。
- YAML 解析通过，矩阵仍为 Ubuntu 22.04/Python 3.8、Ubuntu 24.04/Python 3.12、macOS 15/Python 3.12；7 个步骤及触发、权限保持。Python 3.8 编译 4 个相关脚本通过。

## 2026-12-03 本地整体验收

| 集合 | 结果 | 日志 |
| --- | --- | --- |
| 基础 tests | 433 passed，96.82 秒 | `progress/base-suite.log`（历史文件，已清理） |
| Python 3.8.3 完整 tests + experiments/frontier | 1042 passed、38 skipped，425.77 秒 | `progress/full-py38.log`（历史文件，已清理） |
| Python 3.12.1 完整 tests + experiments/frontier | 1042 passed、38 skipped、1587 warnings，423.75 秒 | `progress/full-py312.log`（历史文件，已清理） |

- 每组真实命令与退出码分别保存在同名 JSON；设置 PYTHONDONTWRITEBYTECODE=1、使用 -B 和 no:cacheprovider。三个隔离进程并行执行，因此耗时不与上一阶段串行结果作性能比较。
- 基础集合包含在完整集合中；两个参数化回归对应同一平台路径缺陷，不称为两个独立产品缺陷。两套完整集合包含既有独立组合包主链。
- 38 项为原有服务环境及 PostgreSQL/Neo4j 专用环境跳过；3.12 警告来自已有 ast.Str/tarfile 弃用提示，本轮未改对应构建实现。
- 已证明本机已测路径下系统临时目录、正常主链、异常清理、来源保持与脱敏可用；未证明 GitHub runner 已调度、Ubuntu 真实环境通过或所有外部项目兼容，未采集行/分支覆盖率。
- 187 个原工作项受管文件哈希保持，其他范围外受管文件及所有 refs 保持；源码与日志哈希见 `progress/local-acceptance-evidence.json`（历史文件，已清理）。第三阶段、main、安装和发布不在本轮范围。

## 2026-12-03 远端三环境验收

- 修复提交 `7dda479` 已普通推送；CI `47054138958` attempt 1 绑定精确提交，三组任务及全部步骤 success。
- Ubuntu 22.04 / Python 3.8.18：1034 passed、46 skipped；Ubuntu 24.04 / Python 3.12.16：1034 passed、46 skipped、1587 warnings；macOS 15 arm64 / Python 3.12.10：1042 passed、38 skipped、1587 warnings。
- 三组均完成干净源码发行检查、87 文件候选包构建、包内 verify、压缩包及校验文件上传；API 已读回三份产物 ID / digest。日志已通过登录 Chrome 下载，不需要导出或新增凭据。
- 38 项专用服务环境跳过继续保留；Ubuntu 另 8 项 Darwin 专属场景的跳过条件由源码核对，macOS 已执行。未采集覆盖率，未验证全部外部项目、其他系统 / 解释器、安装或生产效果。
- 证据、命令、证明与未证明范围见 progress/003-remote-acceptance.md 和 `progress/remote-ci-evidence.json`（历史文件，已清理），原始回归 / 构建日志按字节归档。

## 提交前检查

- 暂存区完整格式检查仅报告原始 `progress/baseline-regression.log`（历史文件，已清理） 第 8、15 行的 pytest 输出尾空格。为保留原始证据和 SHA-256，不修改日志字节；精确排除此日志后再次执行格式检查。未删除测试或调整格式规则来隐藏问题。
- 远端证据资料提交的格式提示仅涉及原始 `remote-macos-15-regression.log`（历史文件，已清理） 第 34、38、42 行及 `remote-ubuntu-24.04-regression.log`（历史文件，已清理） 第 35、39、43 行的时间戳后空格；同样保留下载原始字节，精确排除这两份日志后检查其余文件。

## 收口 2026-12-03T14:49:14+08:00
- 摘要：CI 系统临时目录与 macOS 执行器兼容修复完成本地验收，待提交推送和远端三环境核验
- 测试：缺陷回归先 2 failed、5 passed 后 7 passed；独立 CLI 11 项通过; 基础 433 passed；Python 3.8.3/3.12.1 全量各 1042 passed、38 skipped，未运行远端验证; YAML 解析、Python 3.8 编译通过；187 个旧工作项文件及其他范围外文件和 refs 保持
- 变更文件：.agent-workflow/30-records/current-status.md, .github/workflows/release-check.yml, experiments/frontier/real_project_trial.py, experiments/frontier/test_real_project_trial.py, .agent-workflow/30-records/work-items/W-20261203-ci-portability/

## 收口 2026-12-03T15:09:50+08:00
- 摘要：CI 兼容修复已提交推送，精确修复提交的三环境回归与候选包构建校验全部成功
- 测试：GitHub 47054138958 / 7dda479 / attempt 1：三组任务及全部步骤 success; 两组 Ubuntu 各 1034 passed、46 skipped；macOS 1042 passed、38 skipped；87 文件候选包三组 verified 并上传; 38 项专用服务测试未执行；Ubuntu 另 8 项 Darwin 场景由 macOS 覆盖；未采集覆盖率或发布安装
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/work-items/W-20261203-ci-portability/.state.json, .agent-workflow/30-records/work-items/W-20261203-ci-portability/code-state.md, .agent-workflow/30-records/work-items/W-20261203-ci-portability/current-status.md, .agent-workflow/30-records/work-items/W-20261203-ci-portability/validation-log.md, .agent-workflow/30-records/work-items/W-20261203-ci-portability/work-item.md, .agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/003-remote-acceptance.md, .agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/remote-ci-evidence.json, .agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/remote-macos-15-package.log, .agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/remote-macos-15-regression.log, .agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/remote-ubuntu-22.04-package.log, .agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/remote-ubuntu-22.04-regression.log, .agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/remote-ubuntu-24.04-package.log, .agent-workflow/30-records/work-items/W-20261203-ci-portability/progress/remote-ubuntu-24.04-regression.log

## 原始产物治理说明

2026-12-10 按用户授权清理本工作项 18 个原始输出/临时产物。以上命令、结论、验收边界与阶段 Markdown 继续保留；原始文件名明确标为历史，原文件链接改为摘要说明。此处不再提供原日志逐字节复核，也不表示重新执行过历史测试。

历史变更清单和命令中的路径只说明当时发生的操作；正文中“已归档”等措辞为当时状态。清理明细、备份与历史映射见 [PF-003 治理工作项](../W-20261210-progress-artifact-governance/README.md)。
