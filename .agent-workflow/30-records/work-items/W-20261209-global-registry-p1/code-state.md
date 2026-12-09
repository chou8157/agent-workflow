# P1 代码状态

日期：2026-12-09

## 分支与基点

- 实验开发分支：`feat-global-registry-p1-20261209`，当前已切入。
- 基点：`a0c45691a2bfc890ed91d5c84022549a63082914`，与本地 main、实时读回的远端 main 一致。
- main 准备归档：`3e8f33d` 保存方案、调研、三路线原型及证据；`a0c4569` 保存后续审查确认、草稿状态和分支边界。
- 实验分支草稿 checkpoint：`46df242156878738a9fdaaa84f7d8f8ecdf0d3b6`，仅新增两个运行草稿，无其他产品文件变化；本记录随其后的交接提交保存。
- 实验分支目前只有本地提交，没有远端 upstream；main 推送授权不自动扩大为后续功能合并或公开发布。

## 草稿与验证边界

- `experiments/frontier/global_registry.py`、`global_registry_cli.py` 原样保留，哈希与分支隔离前一致；初始化已有失败，V01–V12 全部待正式实施验收。
- 实际切回 main 后工作树干净且两份草稿不存在；main 与 `686f788` 在 `agent-workflow/`、`experiments/frontier/`、`VERSION` 下无差异。随后已返回实验分支。
- 草稿 checkpoint 不是功能完成、验证通过或候选发行的证明；后续修复必须按冻结的 25 文件、11 功能点、3 接入点和阶段门禁执行。
- main/a0c4569 的 CI run `48245091824` 最终读回为 `completed/success`，关键字段证据见 `progress/main-preparation-ci.json`；main 的 CI 不能替代实验分支 P1 验收。

## 后续操作约定

- 所有 P1 实现、测试与实施状态留在本实验分支。不得在 main 上继续功能开发。
- 只有功能完整、V01–V12 通过、最终效果符合用户预期且另获合并授权后，才考虑合入 main。
- 安装同步、公开发布、真实项目原件迁移分别授权；实验失败可保留分支与证据，不因失败自动回滚 main 或清理其他分支。
