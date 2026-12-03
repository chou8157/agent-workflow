# 输入输出保护变更

## 问题与结果

交付名称和链接曾能选择非本交付位置；发布/归档仅检查正文重名，缺来源也可能在写完正文后才报错。现在生成及全部生命周期共用名称、目录链、成对文件和身份预检，输入/来源/序列化错误在写前拒绝；checker 采用相同边界。

报告原先只防止 source-root 与部分 SQLite 冲突。现在两个 CLI 传入完整已知上下文，共用原子保存入口，保护 file/log/SQLite 资料及已读来源，保存前再次复核路径。

## 文件及影响面

| 文件 | 变更职责 |
| --- | --- |
| agent-workflow/scripts/delivery_context.py | 交付窄校验、来源与字节准备、全部生命周期参与方预检 |
| agent-workflow/scripts/check_workflow.py | published 检查共用安全定位、身份与替代名称约束 |
| experiments/frontier/light_report.py | 后端与来源输出保护、兼容可选保存上下文、替换前复查 |
| experiments/frontier/light_cli.py | report output/save 共用保护，save 创建目录前检查 |
| 三份 delivery/check/network reference | 中文说明输入边界、正常用途与限制 |
| 三份 delivery/report/release-package 测试文件 | 基线、正常对照、故障注入和仓库外完整包验收 |

公共状态和新工作项保存实际进展；旧工作项、node_workflow、store、模板结构、版本及安装版未修改。

## 兼容与风险

- 保留公共参数、返回 Path、退出码、Issue 结构；write_report 增加可选关键字上下文，旧二参数 API 仍可调用。
- 中文/空格/点/连字符/反斜杠等合法名称不改名；正常草稿重生成、生命周期、报告 partial 与 stdout/save、file/SQLite 相邻输出保持。
- 异常路径、链接交付写入、孤儿/坏身份和冲突目标现在明确拒绝；这是方案指定的边界收紧，不自动迁移历史异常文件。
- 交付仍非多文件事务；报告保留文件 fsync 和 replace，没有新增目录 fsync。对检测后的竞争窗口与真实断电不作承诺。

## 审阅与止损

基线 b26caa4；当前变更全部留在原开发分支、未 checkpoint。回退实施前须重新检查 dirty worktree，以精确文件/差异处理，不执行整库 reset 或覆盖用户新改动。Git 提交、推送、合并、安装和发布分别授权。
