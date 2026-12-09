# 验证记录

## 2026-12-09：准备归档与分支隔离

- 工作流结构检查：`python3 -B agent-workflow/scripts/check_workflow.py . --require-work-items --json` 返回 `ok=true`、`issues=[]`。
- main 白名单：归档提交 `3e8f33d` 共 78 文件；不含 `experiments/frontier/global_registry.py` 和 `global_registry_cli.py`，没有修改既有运行模块。
- 远端验证：`git ls-remote --heads origin main` 读回 `3e8f33d41277c1c00e61aed60a9bea4c71bdd665`。
- 空白检查：旧 tracked 差异检查无诊断；完整暂存检查另发现 3 处 Markdown 硬换行空格，确认后保留，没有将该命令记为通过。
- 早期草稿探针失败：`sqlite3.OperationalError: Safety level may not be changed inside a transaction`；本次未继续执行草稿或修复代码。
- V01–V12：全部待实施后正式验证；归档、分支操作和历史原型结果均不替代验收。

## 2026-12-09：实际分支隔离核对

- main/a0c4569 推送及远端 SHA 读回一致；创建 `feat-global-registry-p1-20261209` 的基点相同。
- 暂时切回 main，工作树干净、两份全局模块草稿不存在；与原始基线 `686f788` 的既有产品目录及 VERSION 比较无差异。
- 返回实验分支后，两份草稿与隔离前 SHA-256 完全一致，且被 `46df242` 管理；本轮没有继续修改功能内容。
- 两份草稿的差异空白检查报告各一处末尾额外空行，随未验收 checkpoint 原样保留。
- 补充审查记录的暂存空白检查通过，安装版工作流检查 `ok=true`、`issues=[]`。正式验收仍未运行。
- main/a0c4569 的 GitHub Actions run `48245091824` 最终查询为 `completed/success`，关键字段保存于 `progress/main-preparation-ci.json`；实验分支未推送，没有对应远端 CI，P1 验收仍待执行。
