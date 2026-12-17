# 当前状态

## 恢复摘要

- 最近更新：2026-12-14
- 生命周期状态：见 `.state.json`（不要在本文件重复维护）
- 当前阶段：本机登记簿与当前项目接入验证完成，进入实际使用。
- 已完成：中央初始化、global-registry 能力启用、当前项目登记、身份/路径/版本读回、doctor 与工作流检查。
- 正在进行：无。
- 下一步：按需使用查询；接入其他项目或创建关系时另行明确范围。

## 当前阻塞

- 无。中央目录在工作区外；Codex 沙箱内 SQLite 查询可能需要额外执行权限，不能将沙箱拒绝误判为中央损坏。

## 近期验证

- 中央 revision=2，仅一个 active 项目 agent-workflow，结构版本 v7，关系为空；本地 node_id 与中央 workflow_id 一致。
- doctor：status=ok、integrity_check=ok、无 gaps/warnings；工作流检查 ok=true / issues=[]。
- 原有 315 个工作项文件及全部 Git 引用未变；安装包仍为 beta.2，未改 main 或发行标签。
- 本次项目配置与工作流记录已纳入独立本地 Git checkpoint。`.frontier-node.json` 仅保留在本机并由根目录 `.gitignore` 忽略；中央 SQLite 位于工作区外，不属于 Git 交付物。

## 关联阅读

- 需求定义：`work-item.md`
- 详细进展：`progress/`
- 需求变更：`changes/`
- 验证记录：`validation-log.md`
