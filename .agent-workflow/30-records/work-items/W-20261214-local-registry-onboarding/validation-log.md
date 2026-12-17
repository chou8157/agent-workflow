# 验证记录

日期：2026-12-14。使用本机安装版脚本，不将历史发行测试计作本次新验证。

| 对象 | 实际结果与证明范围 |
| --- | --- |
| 安装完整性 | release_package.py verify：1.4.0-beta.2 / 92 文件，通过 |
| 操作前状态 | 工作树干净；中央目录及项目锚点不存在；项目能力清单不含 global-registry |
| init / enable | init 成功，revision=1；当前项目启用成功，无警告 |
| 中央读回 | query list/show 均 status=ok；revision=2；仅当前项目 active、membership=true、版本 v7；身份与本地锚点一致，关系为空 |
| 中央健康 | doctor：integrity_check=ok、gaps=[]、warnings=[] |
| 权限 | 中央目录 0700，配置、SQLite 和项目身份文件 0600 |
| 本地工作流 | check_workflow.py --require-work-items --json：ok=true / issues=[] |
| 保护核验 | 315 个既有工作项文件哈希不变，全部 Git 引用不变；原能力保留，仅新增 global-registry |
| 沙箱边界 | 首次只读查询因工作区外 SQLite 访问返回 unable to open database file；审批后同一入口正常，无需修复数据库 |

未执行跨项目接入、人工关系配置、扫描、备份恢复、长期使用或完整源码回归。本次只完成初始化与单项目接入。
