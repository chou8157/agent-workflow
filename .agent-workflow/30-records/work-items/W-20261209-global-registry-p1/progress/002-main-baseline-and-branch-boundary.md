# main 准备归档与实验分支边界

日期：2026-12-09

## 已执行事实

- 从 `main` / `686f788` 盘点全部修改与未跟踪文件，按精确白名单提交方案、调研、隔离三路线原型、原始验证证据和工作项准备资料，共 78 文件。
- 提交 `3e8f33d41277c1c00e61aed60a9bea4c71bdd665` 已推送 `origin/main`；`git ls-remote --heads origin main` 读回同一 SHA。
- `experiments/frontier/global_registry.py`、`global_registry_cli.py` 未纳入 main。它们是此前暂停开发时留下的草稿，初始化探针在事务内设置 SQLite synchronous 参数时报错；V01–V12 均未验收。
- 归档前 `check_workflow.py . --require-work-items --json` 返回 `ok=true`、`issues=[]`。暂存差异检查报告 3 处 Markdown 行尾双空格，已确认是硬换行并保留；不能将这次 `git diff --cached --check` 记为零诊断。

## 已确认边界

- 用户确认旧读取/CAS 与全局 DELETE 保护边界；旧 leave 保留 partial、本地禁用与中央事务回滚的既有行为，不扩大生产文件预算。
- 用户要求在完整功能、正式验收和最终效果通过前保持 main 的产品行为，以全新 `feat-global-registry-p1-20261209` 承担实施。
- 本地分支名及远端完整名称已查询，均未占用；远端 main 为上述归档提交。
- 先将本次补充审查及分支约定保存 main，再创建新分支；两个草稿仅在实验分支保存为未验收 checkpoint，后续验收不能借用该 checkpoint。
- 功能合并 main、安装同步、公开发布及真实项目迁移不在当前操作范围。

## 证明边界

本记录证明准备资料已归档和分支策略已获确认，不证明新分支已创建、P1 已实现或 CI 已通过。创建后的实际分支、基点与验证由后续 `code-state.md` 和阶段记录承接。
