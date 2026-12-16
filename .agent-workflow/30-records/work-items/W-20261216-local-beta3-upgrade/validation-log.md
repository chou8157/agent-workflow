# 验证记录

2026-12-16 在实际安装和当前项目执行。

- GitHub 最新公开预发 `v1.4.0-beta.3` 的标签、发行记录和包内来源均指向 `52f6e9a816e8f25bd52f5e62a9ead777f48a4b9b`。三份下载资产与[发行摘要](../W-20261215-global-registry-evolution/progress/005-beta3预发布与下载核验.md)逐一相符。
- 安装后 `verify`、`quick_validate.py` 均通过。新安装与解压目录逐文件一致，事务备份与切换前安装逐文件一致。`rollback-plan` 的目标为 beta.2。
- 初始三方合并仅根入口的自动登记说明发生重叠。对照旧基线、新模板和定制正文审阅后重新计划。项目事务 `e64b2838708e4d18b58f15891cc9dd38` 的写集仅含 `AGENTS.md` 和 `.agent-workflow/.document-baseline.json`。无结构变化、状态迁移或产物问题。
- 项目工作流严格检查通过。原 26 个工作项、能力清单、身份与接入记录均保留。当前身份可查，`doctor` 正常，迁移状态 `idle`。未执行外部项目升级、实际切库或 Git 提交。
