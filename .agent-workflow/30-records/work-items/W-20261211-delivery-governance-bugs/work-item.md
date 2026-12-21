# W-20261211-delivery-governance-bugs

## 基本信息

- ID：`W-20261211-delivery-governance-bugs`
- 标题：交付判定与路径一致性缺陷修复
- 类型：缺陷
- 父工作项：无

生命周期状态见同目录 `.state.json`，本文件不重复维护状态字段。

## 当前需求

- 目标：修复 1.3.0 遗留的交付判定不一致、未审批发布和项目根符号链接误报。
- 范围：
  - BUG-03：统一交付生成与检查侧的普通禁词、工作项 ID 判定；本次不把 `SENSITIVE` 规则新增到检查侧，保持其现有行为。
  - BUG-04：`publish_artifact` 只允许已批准的 staging 交付物发布；`approved_at` 只由 `approve_artifact` 写入；不新增 `--force` 绕过入口。
  - BUG-08：项目根本身为符号链接时，直接 API 与 CLI 均按真实根判断；项目根以下的符号链接仍拒绝。
- 验收项：
  - 修复前新增回归用例能够命中 BUG-03、BUG-04、BUG-08 的原始失败行为，修复后同一用例通过。
  - `可能`、`SW-203` 等正常内容不再误杀；`W-alpha` 生成与检查结论一致；现有日期式 `W-20...` 边界保持拒绝。
  - draft 直发被拒且不产生 published 文件；先 approve 再 publish 成功，审批时间戳来源正确。
  - 根别名经 API 检查不误报且保留完整诊断；根以下符号链接仍阻断。
  - 运行相关定向测试、完整测试、Python 3.8 兼容检查和代码格式/编译检查；开发验收不包含合并、推送、安装、发布或真实项目写入。后续 Git 交付按用户追加授权执行，见事实状态。
- 影响路径：`agent-workflow/scripts/delivery_context.py`、`agent-workflow/scripts/check_workflow.py`、相关 `tests/`，以及必要的工作项记录；不改 API/CLI 参数形状、返回结构、退出码和原子写协议。因 #4 改变发布前置条件，同步 `agent-workflow/references/delivery-mode.md` 与 `docs/compatibility.md` 的候选行为及已知限制，避免使用文档仍把草稿直发列为当前源码的未修项。
- 依赖：公共看板中的 [BUG-03](../../fix-backlog/BUG-03-forbidden-words-mismatch.md)、[BUG-04](../../fix-backlog/BUG-04-publish-gate-missing.md)、[BUG-08](../../fix-backlog/BUG-08-symlink-root-inconsistency.md)；当前分支已有 1.3.0 交付治理实现。

## 来源与状态

- 来源：用户确认按当前建议进入开发；本次范围固定为 BUG-03、BUG-04、BUG-08。
- 事实状态：本地修复与最终包独立场景验收已完成；补充验收发现的中文紧邻 ID 退化已修复复验，证据见 `validation-log.md` 和 `progress/003-独立场景验收.md`。修复 `982a20d` 与记录 `60cb2d2` 已按用户追加授权推送开发分支，`60cb2d2` 三环境 CI 成功；未合并、修改真实安装或发布。BUG-09、BUG-05/06、BUG-07a/07b、BUG-10a/10b 未在本次实施。
