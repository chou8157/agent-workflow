# beta.7 集中修复验证

2026-12-31，在 `feat-2-0-0-experiment` 基线 `bed020f` 上修复 [#29](../../fix-backlog/BUG-29-retention-copy-without-manifest.md) 和 [#30](../../fix-backlog/BUG-30-delivery-predecessor-digest.md)。两项本地复验通过。保留[第二轮联合验收](../W-20261231-rc-joint-round2/validation-log.md)对原候选的结论，RC 待新候选重新验收。

## 反例与兼容

[定向复验和组合包对照](progress/001-反例与组合包对照.md)记录了失败样本、处置过程、读取边界与性能取舍。新增 23 项在原版 22 项失败、1 项通过，在修复版两套 Python 各 23 项通过。合成项目验证五个复制入口、补备份活动去重及更换用户目录后的替代续办。

## 完整回归

- Python 3.10.10 在隔离副本执行 `python3.10 -B -m pytest tests experiments/frontier -q -p no:cacheprovider --tb=short -rs -p experiments.frontier.validation_run --validation-report "$REPORT"`，退出 0，995.45 秒。2,700 项中常规及兼容 2,587 项、研究工具 75 项全部通过，零失败、零排除。真实服务专项未显式开启，PostgreSQL 和 Neo4j 各跳过 19 项，均有逐项原因。没有启动 Docker 或连接真实服务。
- 运行 ID `52cb587dac6d4df4835b092c59414364`。日志给出报告 SHA-256 `01f46b744eb2f755bd99596054bb0f7e1b27e36ae5b6252833a479bd99f47ed0`。工作区与两份隔离源码均按该摘要调用 `validation_run.read_report` 回读成功。源码摘要 `bd3dc89424de1d5462f576f610fbb291869c0e3ee8ade1c554a2fcc191c3b3ee`，测试前后一致。
- 从 `bed020f` 另行完整采集 2,677 个节点，摘要与第二轮候选相同。逐项对比无原节点丢失，仅新增 14 项工作空间与 9 项交付测试。新清单按名称排序、每行加 LF 的 SHA-256 为 `b8f12536bbbcb1a5d14e0a36321a27b3ad0e441b7acc6f7890948fb863a1959d`。REG-01 至 REG-07 的八个测试映射均通过。
- Python 3.8.3 在另一隔离副本执行 `python3.8 -B -m pytest tests -q --tb=short -p no:cacheprovider`，退出 0，1,570 项全部通过，740.23 秒。与上方及定向套件有重叠，计数不相加。

## 构建及边界

- Python 3.8 编译六个改动脚本及检查、初始化脚本通过。基础与组合技能通过 `quick_validate.py`。工作区和隔离源码均通过 `build_release.py check-release`、构建和包内 `release_package.py verify`。旧版和修复包均在命令重放后重新验包通过。
- 114 个清单文件中工作区与隔离包仅 `release-info.json` 的 Git 来源不同，工作区为 `dirty=true`。修复包内容 SHA-256 `19e50f545c64b17e9aaf9d37a823f6998443b978ac6bdb737c2dde0d50a2d527`。与 `bed020f` 原组合包相比，除构建元数据外仅变更六个脚本和两份说明。
- 版本仍为 `2.0.0-beta.2`，结构 v7。未切换日常运行包、升级真实项目、提交、推送或发布。未重做真实客户端会话、异机、掉电或远端 CI 验收。独立试用记录不纳入此次变更。

## 收口 2026-12-31T22:42:27+08:00
- 摘要：完成 beta.7 集中修复。限期副本和交付前序正文两项本地复验通过。保留独立试用，待固定新候选后复验 RC。
- 测试：新增 23 项全部通过。Python 3.10 联合回归 2662 通过、38 服务专项跳过，Python 3.8 基础 1570 通过。两版组合包重放、114 文件验包和报告回读通过。

## 本地 Git 检查点复核

从暂存区导出独立副本，使用隔离用户目录，关闭自动登记。按上文算法复核验证源码与 2,700 个唯一测试节点，两个摘要均一致。重新执行 `check-release`、构建和包内校验，114 文件通过，内容摘要与上文一致。

工作区 `check_workflow.py . --require-work-items --json` 通过。暂存副本和 `bed020f` 归档均退出 1，只有 `global_registry_identity_gap` 警告。根目录的 `.frontier-node.json` 为 Git 忽略的本机身份文件，未复制到隔离目录或为副本登记身份。

## 收口 2026-12-31T22:54:37+08:00
- 摘要：完成 beta.7 本地检查点前复核。纳入第二轮联合验收、限期副本和交付替代链修复，排除 beta.1 独立试用记录。下一步为第三轮 RC 前联合验收。
- 测试：暂存副本使用 Python 3.10 运行 test_workspace_recovery.py 和 test_delivery_context.py，355 项全部通过。源码、2,700 项测试清单和 114 文件组合包内容摘要与开发验证一致。未重跑全量或启动 Docker。
