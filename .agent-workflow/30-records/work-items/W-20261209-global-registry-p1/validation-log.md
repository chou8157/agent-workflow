# 验证记录

## 2026-12-09：准备归档与分支隔离

- 工作流结构检查：`python3 -B agent-workflow/scripts/check_workflow.py . --require-work-items --json` 返回 `ok=true`、`issues=[]`。
- main 白名单：归档提交 `3e8f33d` 共 78 文件；不含 `experiments/frontier/global_registry.py` 和 `global_registry_cli.py`，没有修改既有运行模块。
- 远端验证：`git ls-remote --heads origin main` 读回 `3e8f33d41277c1c00e61aed60a9bea4c71bdd665`。
- 空白检查：旧 tracked 差异检查无诊断；完整暂存检查另发现 3 处 Markdown 硬换行空格，确认后保留，没有将该命令记为通过。
- 早期草稿探针失败：`sqlite3.OperationalError: Safety level may not be changed inside a transaction`；本次未继续执行草稿或修复代码。
- V01–V12：全部待实施后正式验证；归档、分支操作和历史原型结果均不替代验收。
