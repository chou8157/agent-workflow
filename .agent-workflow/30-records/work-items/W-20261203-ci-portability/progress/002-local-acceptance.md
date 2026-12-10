# CI 修复本地验收

- 日期：2026-12-03；分支 fix-phase1-capability-init-20261202，基线 845165d。
- 试跑工具改用系统临时目录；CI macOS 标签改为当前官方支持的 macos-15，其他两组环境及全部检查步骤保持。
- 回归先红后绿：未修复为 2 failed、5 passed，修复后 7 passed；成功与故障清理、TMPDIR、来源保持、脱敏均覆盖。
- 独立真实 CLI 在仓库外运行，11 项检查通过，未使用 mock，临时目录已清理、来源未改写。
- 基础 433 passed；Python 3.8.3/3.12.1 完整集合各 1042 passed、38 skipped，后者 1587 条既有弃用警告。
- 187 个既有工作项受管文件及其他范围外文件哈希保持，Git refs 保持，第三阶段未开始。
- 当前仅本地验收完成，远端三环境尚未运行；未推送、合并 main、安装或发布。

详细命令、原始日志与证明边界见 ../validation-log.md；机器证据见 `local-acceptance-evidence.json`（历史文件，已清理）。
