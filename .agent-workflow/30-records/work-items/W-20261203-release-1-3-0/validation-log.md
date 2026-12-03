# 1.3.0 验证记录

## 已执行

| 项目 | 结果与证据 | 证明范围 |
| --- | --- | --- |
| 版本输入检查 | 1.3.0 / stable / v1.3.0 一致，当前 dirty=true | 版本与说明可构建；不代表正式发行 |
| 升级测试版本数据修正 | 原 3 failed、39 passed；修正后 42 passed，见 progress/version-fixture-before.log 和 after.log | 修复候选版本与写死未来版本碰撞；未改运行实现 |
| 旧正式资产 | API 资产 799642861，SHA-256 与发布摘要一致，verify 87 文件 | 使用真实 1.2.0 发行包作为基线 |
| 隔离候选验收 | 51 次命令通过，见 progress/isolated-candidate-evidence.json | 安装/更新/重复/回滚、代表旧调用、资料哈希保护及检查变化 |

## 环境与后续门禁

- Python 3.8.3：1331 passed、38 skipped，383.54 秒；Python 3.12.1：1331 passed、38 skipped、1659 warnings，264.35 秒。见 progress/local-validation-summary.json 及两份原始日志。系统 python3.12 未装 pytest，首次调用失败后使用已配置虚拟环境；未改系统依赖。
- 工作流 CLI 没有 --strict 参数；错误尝试退出 2，后续以支持的 --require-work-items --json 执行，不冒称 strict CLI 验证通过。
- 已安装 1.2.0 与候选源码分别运行 --require-work-items --json，均 ok=true、issues=[]。18 份文档的 49 个本地链接全部存在，git diff --check 通过。
- 5668917 的 CI 47108661275 三环境全部成功，干净包再次通过 51 次隔离验收。
- 项目升级预检发现两处 Markdown 元数据与权威状态不一致；仅修正文档后 up_to_date=true、conflicts=[]。原始前后 JSON 见 progress/project-preflight-before.json、project-preflight-after.json。
- 最终冻结 SHA 的 CI、发行读回与真实安装仍待执行。

## 能证明与不能证明

隔离验收证明选定正常调用及实际 1.2.0→1.3.0 包更新组合可用，快照覆盖的项目文件未被安装切换改写；缺状态的诊断变化确实存在且未写入项目。它不证明所有外部调用、生产环境、断电竞态或全部 OS/Python 均兼容，也不替代发行来源 SHA 和真实安装核验。

38 项跳过：36 项 PostgreSQL/Neo4j 专用环境，2 项服务节点环境；未采集行/分支覆盖率。审批与正文绑定/草稿直发、多文件事务/崩溃恢复、归档替代引用、收口幂等与归属仍后移。

## 收口 2026-12-03T20:42:23+08:00
- 摘要：完成1.3.0版本文档、兼容边界与本地候选验收，等待发布分支CI及正式发行门禁
- 测试：Python3.8.3与3.12.1各1331通过38跳过；隔离验收51命令通过；工作流与文档链接通过
- 变更文件：.agent-workflow/15-modules/agent-workflow-skill.md, .agent-workflow/30-records/current-status.md, AGENTS.md, CHANGELOG.md, README.md, VERSION, docs/plans/next-stable-release-plan.md, docs/plans/release-version-assessment.md, docs/releasing.md, docs/usage.md, experiments/frontier/test_release_update.py, .agent-workflow/30-records/work-items/W-20261203-release-1-3-0/, docs/compatibility.md
