# W-20261216-local-beta3-upgrade

## 基本信息

- ID：`W-20261216-local-beta3-upgrade`
- 标题：本机安装 beta.3 与当前项目工作流同步
- 类型：工作流维护
- 父工作项：无

生命周期状态见同目录 `.state.json`，本文件不重复维护状态字段。

## 当前需求

用户要求将 Codex 中的 `agent-workflow` 和当前项目同步到最新发布版本。使用[已发布的 beta.3 完整包](../W-20261215-global-registry-evolution/progress/005-beta3预发布与下载核验.md)升级，保留可核验的 beta.2 备份和原有项目资料。

验收覆盖安装内容、回滚计划、当前项目入口与模板基线、工作流检查和登记状态。范围仅限本机统一安装与本仓库，其他项目和关系库迁移不在本次范围内。

## 来源与状态

2026-12-16 用户授权同步当前项目和 Codex Skill。前次安装见[beta.2 更新记录](../W-20261214-local-beta2-upgrade/README.md)。本次结果见[当前状态](current-status.md)。
