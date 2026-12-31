# 当前状态

2026-12-31，[B3-01](work-item.md) 已完成开发和[本机隔离验证](validation-log.md)。在授权的相对路径内，单独修改成果即可在下次备份生成新点。支持部分撤权和原端离线时按文件核对历史版本。[开发记录](progress/001-指定文件开发与验证.md)包含旧端拒写、撤权重试和两版恢复对照。

## 接手边界

基线为 `890ecec`，源码版本仍为 `2.0.0-beta.2`，项目 v7、归档 v1。日常两端继续试用 beta.1。新策略仅在隔离环境启用，使用和回退见[持续保护指定文件](../../../../agent-workflow/references/workspace-mode.md#持续保护指定文件)。没有后台监听。PDF 只检查文件头和可见内容。

后续已完成 [B3-02 目录现有文件批量选择](../W-20261231-beta3-directory/current-status.md)和 [B3-03 故障、成本与离线续作验收](../W-20261231-beta3-validation/validation-log.md)。未授权复制真实资料或自动纳入未来文件。


## 自动收口摘要

<!-- agent-workflow:finalize-summary:start -->
- 最近收口：完成 B3-01 指定文件持续保护、部分撤权和按文件查询日常包。两版表格均已离线恢复，旧端拒写和回退已验证。未安装或发行，B3-02 目录选入范围待确认。
<!-- agent-workflow:finalize-summary:end -->
