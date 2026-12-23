# 试用 C 代码状态

2026-12-23 从 `964c2c5` 开始，沿用 `feat-2-0-0-experiment` 和 v7。程序元数据保持 1.4.0，临时组合包不作正式发行。用法见[工作空间模式](../../../../agent-workflow/references/workspace-mode.md)，兼容说明见[试用 C](../../../../docs/compatibility.md)。

| 职责 | 实现 |
| --- | --- |
| 本机设置 | `agent-workflow/scripts/workspace.py`、`workspace_store.py`。全局默认关闭，工作空间可继承、开启或关闭。目录绑定、复制许可与开关分别核对。 |
| 资料选择 | `workspace_assets.py`、`workspace_inventory.py`。按许可采集，核对受管段、基线、证据及交付。显式授权后才盘点根内 Git 和外部成果。 |
| 归档和轮换 | `workspace_archive.py`、`workspace_backup.py`。逐件压缩、摘要校验、暂存回读、源复核、排他发布和 3 + 2 轮换。手动归档和保护点单独管理。 |
| 恢复和增量 | `workspace_restore.py`、`workspace_incremental.py`。同版本完整包在空闲路径恢复，快速包可查阅。同身份只增补选定的完整工作项及已核实依赖。 |
| 保存入口 | `task_context.py`、`finalize_context.py`、`experiments/frontier/activity_closeout.py`。本地写入完成、解锁后检查备份。`project_upgrade_transaction.py` 在升级预检和保存写前原件时检查保留期限。 |
| 组合与验证 | 两个 `SKILL.md`、`experiments/frontier/build_release.py`、`tests/test_workspace_*.py`。 |

仅在授权范围内恢复。旧端是否继续写入、跨设备文件是否重新取得、授权是否仍有效，需要独立确认。登记簿记录不能替代工作项和证据。未获准携带的入口可能需要手工补齐。
