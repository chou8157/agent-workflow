# 个人试用

2026-12-23，已从 `1.4.0-beta.5` 切换到实验分支 `eca05e6` 构建的 `2.0.0-beta.1`。项目结构沿用 v7。安装检查见[验证记录](validation-log.md)。生命周期见 `.state.json`。

2026-12-23 会话收尾时，`feat-2-0-0-experiment` 与远端均为 `eca05e6`，[GitHub 发行检查](https://github.com/chou8157/agent-workflow/actions/runs/51288617538)三个环境全部通过。Codex 和 DSH 的本机安装清单一致。安装与试用记录仍在本地，未包含在这次推送中。个人试用继续，等收到反馈后再接手。

## 下次接手

在新会话中用已安装的 `$agent-workflow` 接手。旧会话不要继续使用旧脚本写入。记录实际使用中的问题、影响和重现条件，个人体验验收仍待进行。

## 需要回退时

先停止写入并保留试用新增成果。用本轮保留的完整包和事务 `d53d44c92d0b4824a8a53c0e189e8b0f` 重新做[回滚预检](../../../../docs/usage.md#更新中断与回滚)。程序回滚只还原安装目录。另行核实项目资料与同源登记簿的兼容性，避免旧版混写。


## 自动收口摘要

<!-- agent-workflow:finalize-summary:start -->
- 最近收口：已将与 Codex 相同的 2.0.0-beta.1 完整包安装到 ~/.dsh/skills/agent-workflow。DSH 0.3.0-rc.4 能从用户目录发现并按名称加载该技能。两端独立安装，后续更新需分别核对，个人试用继续。
<!-- agent-workflow:finalize-summary:end -->
