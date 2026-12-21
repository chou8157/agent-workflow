# BUG-12 登记簿 CLI 参数帮助不足，人读输出难以区分登记结果

- 编号：#12
- 定级：顺手修
- 状态：已随版本发布
- 发现版本：1.4.0-beta.2
- 复现版本：1.4.0-beta.2
- 修复版本：1.4.0-beta.3（预发布）
- 认领工作项：`W-20261215-global-registry-evolution`
- 验证证据：[复现及修复验证](#验证记录)
- 来源：DeepSeek Harness 提案与本项目独立复测，见[项目验证日志](../validation-log.md#review-beta2-20261214)。

## 问题描述

首次登记、改名和重复登记显示同一成功标题。默认输出混有 JSON 或 Python 字典，部分参数用法需要靠试错确认。

## 触发条件

在临时用户目录和独立登记库中，使用默认人读模式、子命令帮助或常见错误参数。

## 复现步骤

1. 用完整包的 `scripts/frontier/global_registry_cli.py` 初始化隔离登记库。查看 `register --help`、`scan --help` 和 `query list --help`。
2. 对比 `--json query list`、`query list --json` 和 `query list --limit x` 的输出和退出码。
3. 在同一临时项目依次执行 `register <项目> --name 甲`、改名为乙、再次登记乙。另用新项目加前置 `--json` 重复这组操作，并查询不存在的身份。

## 期望行为 / 实际行为

- 期望：帮助能指导用户正确放置全局选项，默认输出直接说明操作结果和错误原因。
- 实际：后置 `--json` 和非法整数均退出 2 并给出英文错误。抽查的帮助缺少参数解释，登记正文含 JSON，失败缺口含字典。机器结果能区分 `registered`、`updated`、`unchanged`。

## 根因与证据

[登记簿 CLI](../../../experiments/frontier/global_registry_cli.py) 的 `_parser()` 在顶层定义 `--json`。`_human()` 用命令名选择标题，直接输出条目和缺口对象。

## 修复方向

补充中文参数解释和可执行示例，区分新增、更新和无变化，常见误用给出具体提示。

## 修复约束与风险

前置 `--json` 符合既有用法。无需把后置写法设为必选，也不扩大为全部 CLI 的翻译改造。

## 验收标准

- 三种登记结果在人读输出中可区分，失败原因不依赖阅读字典。
- 帮助示例可执行，位置误用和非法数值有明确指引。既有 JSON 字段、退出码、数据库行为不变。

## 认领记录

2026-12-15 由 [W-20261215-global-registry-evolution](../work-items/W-20261215-global-registry-evolution/work-item.md) 认领，验收组 I2。尚未开始修复。

## 验证记录

2026-12-16 本项已随 [1.4.0-beta.3 预发布](../work-items/W-20261215-global-registry-evolution/progress/005-beta3预发布与下载核验.md)，发行提交 `52f6e9a`。

2026-12-15 开发分支隔离验证通过。人读输出可区分新增、更新、无变化，参数位置误用及非法数值有中文提示。CLI 黑盒回归核对协议与退出码。[验证范围](../work-items/W-20261215-global-registry-evolution/validation-log.md)。尚未发布。

- 2026-12-14（缺陷复现）：三次登记的人读标题均为“项目登记完成（成功）”。前置 JSON 查询退出 0，机器结果与实际变更相符。

## 变更历史

- 2026-12-14 登记，定级为顺手修。限登记簿，保留 JSON 协议与前置参数用法。
