# 独立实验分支与草稿隔离

日期：2026-12-09

## 实际结果

- `a0c45691a2bfc890ed91d5c84022549a63082914` 已推送 main，远端精确读回一致；该提交只补齐审查与准备记录。
- 创建并切入 `feat-global-registry-p1-20261209`，基点为上述 main；创建前已核对本地和远端没有同名分支。
- 分支提交 `46df242156878738a9fdaaa84f7d8f8ecdf0d3b6` 原样保存两份未验收草稿，提交信息明确标记初始化已知失败。实验分支尚未推送远端。
- 实际切回 main，确认工作树干净、两份草稿不存在，且 `git diff 686f788 main -- agent-workflow experiments/frontier VERSION` 无输出；随后返回实验分支，工作树干净且草稿哈希一致。

## 原样保留核对

- `experiments/frontier/global_registry.py` SHA-256：`02d2eb591b3b8022403f3257caf4d83340c1e0267716a401c9fcaff020c81cb5`。
- `experiments/frontier/global_registry_cli.py` SHA-256：`115af41a0c79396c11c1b28abb181dee9dae3a2e518761c6efcfff1461d4aacf`。
- 草稿暂存空白检查报告两处文件末尾额外空行；为保留原样 checkpoint 未修改，不能把该检查记为通过。交接文档另做工作流检查。

## 本轮范围

本轮完成准备记录归档、远端读回、分支创建和代码隔离，没有继续实现或修复草稿，也没有执行 P1 功能验收、合并、安装同步或发布。后续实施从独立存储与 CLI 阶段开始，验证门禁保持不变。
