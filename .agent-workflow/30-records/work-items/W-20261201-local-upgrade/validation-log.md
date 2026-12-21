# 验证记录

## 2026-12-01 本机与当前仓库升级

- GitHub Release API 返回 `v1.2.0`、非草稿、非预发布，资产摘要 `70c1870e16f673c2122bfd02d3a237503f2ca0a0955d416b30aa7864a30d8e57`。
- 在独立临时源码副本中从本地 `v1.2.0` 构建：`build_release.py build --require-clean --expected-tag v1.2.0` 成功；来源提交 `00b34b6e2323e93096f7980e0b9ecda206ab6e85`、`dirty=false`、87 个交付文件、结构 v6；压缩包摘要与正式资产一致。
- 候选包与实际安装分别执行 `release_package.py verify`：均通过，版本 `1.2.0`，87 个交付文件；更新指纹清单含 manifest 时为 88 个文件，两者统计口径不同。
- 统一升级按计划指纹执行：工具 `updated`，项目事务 `committed`；原始计划与执行回执见 `progress/upgrade-receipt.json`（历史文件，已清理）。
- 文档审阅后执行安装版 `unified_upgrade.py status --package <已验证包> --skills-root /Users/yizhoucp/.codex/skills --project /Users/yizhoucp/Documents/agent-workflow --json`：退出码 0，`complete`，无 pending/blockers，项目 `up_to_date=true`、`runtime_ready=true`。
- 安装版 `check_workflow.py /Users/yizhoucp/Documents/agent-workflow --require-work-items --json`：退出码 0，`ok=true`、`issues=[]`。
- 安装版 `task_context.py /Users/yizhoucp/Documents/agent-workflow migration-check --json`：退出码 0、空数组，无迁移项。
- `python3.10 -B /Users/yizhoucp/.codex/skills/.system/skill-creator/scripts/quick_validate.py /Users/yizhoucp/.codex/skills/agent-workflow`：`Skill is valid!`。
- `git diff --check`：退出码 0。
- 升级前后逐文件 SHA-256 对比：168 个原文件中 163 个不变，5 个授权文件更新，无原文件缺失；9 个原有工作项目录内的文件均未改动。
- 本次只做安装与工作流配置验证，未将历史全量测试结果记为本轮结果；未进行新会话调用或外部项目验收。

## 2026-12-01 Git 收尾复核

- 安装版 `release_package.py verify` 再次通过：`1.2.0`、87 个交付文件。
- `unified_upgrade.py status` 使用原构建包 `/private/tmp/agent-workflow-upgrade-20261201/agent-workflow` 核对安装与当前项目：退出码 0、`complete`，无 pending/blockers，项目 `up_to_date=true`。
- 安装版 `check_workflow.py --require-work-items --json`：退出码 0、`ok=true`、无问题。
- 读取升级前摘要复核：168 个原文件仅原定 5 个变化；3 份入口审阅后摘要、原活动证据行摘要和升级记录 JSON 格式均一致。
- `git diff --check` 通过；`git check-ignore -v` 确认两个升级锁、恢复事务及本次重复建议稿的忽略规则生效，文件保留在本机。
- 本轮为升级资料和 Git 忽略规则收尾，未改程序源码，未重跑全量程序测试。

## 原始产物治理说明

2026-12-10 按用户授权清理本工作项 3 个原始输出/临时产物。以上命令、结论、验收边界与阶段 Markdown 继续保留；原始文件名明确标为历史，原文件链接改为摘要说明。此处不再提供原日志逐字节复核，也不表示重新执行过历史测试。

历史变更清单和命令中的路径只说明当时发生的操作；正文中“已归档”等措辞为当时状态。清理明细、备份与历史映射见 [PF-003 治理工作项](../W-20261210-progress-artifact-governance/README.md)。
