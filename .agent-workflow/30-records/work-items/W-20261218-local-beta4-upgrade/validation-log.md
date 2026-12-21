# 2026-12-18 · 本机安装验证

- 复核[公开归档摘要](../W-20261217-release-1-4-0-beta-4/progress/002-预发布与下载核验.md)并与解压目录逐文件比对。切换前两版 `verify` 均通过，`update-plan` 和统一计划仅要求更新程序。切换前未发现活动的相关写入脚本进程。
- `release_package.py update` 绑定计划返回的两个指纹执行，结果为 `updated`，`project_data_changed=false`。新版与公开包、备份与切换前安装均逐文件相同。两个目录各有 93 个清单文件及清单自身，`verify` 通过。新版 `quick_validate.py` 通过。
- `rollback-plan` 指向 beta.3，结果为 `planned`。安装后 `unified_upgrade.py plan` 返回 `complete`，工具无需重复更新，项目 v7 已就绪，无模板冲突或写入项。`check_workflow.py --require-work-items` 返回 `ok=true`，无问题。
- 未访问真实登记簿、迁移外部项目或执行生产验证。发行提交仍为 `4ffeba7`，后续发布文档提交 `620b6a5` 的[三环境检查](https://github.com/chou8157/agent-workflow/actions/runs/50218665038)已通过。
