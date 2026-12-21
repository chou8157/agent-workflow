# 验证记录

## 本次合并与规划验证

- 2026-12-03：合入前本地/远端分支一致，main 是开发分支祖先；--ff-only 成功纳入 12 笔提交。合入 tree 与原开发分支一致；普通推送成功，GitHub API 读回 main=516e7b86c179b9293a2c55e1ccd7ab972167b3ac。
- 安装版和当前源码 check_workflow.py 均以 --json --require-work-items 检查，ok=true、issues=[]。
- git diff --check 通过；基于合入后 1402 份受管文件 SHA-256 快照，现有受管文件仅公共 current-status.md 被本次收口修改。
- 主线 CI 与资料归档最终检查结果见 [合入记录](progress/001-main-integration.md)。
- 独立 main CI 47075994155，516e7b8 的三环境和全部步骤成功，三份候选产物存在；[机器证据（原文件已清理，见摘要）](validation-log.md#原始产物治理说明)。
- 版本规范复核：隔离旧/新默认 check 对照为 0 → 1，项目文件哈希不变；见 [版本复核](progress/002-version-policy-review.md)。这是兼容性变化证据，不是新增修复验收。
- 本次运行 check-release 返回 checked，VERSION=1.2.0、stable、source=516e7b8、dirty=true（因规划资料尚未提交）；这是发行输入检查，不是干净正式构建。

## 证明与未证明

- 证明本次是保留历史的快进合并，推送目标与经开发分支验收的产品代码一致；文档规划已关联现行发布规则。
- 本轮未重跑本地阶段完整测试；引用的 1331 passed/38 skipped 是第三阶段历史实测，不冒充本轮新增结果。
- 主线 CI 通过时只证明该准确提交在三组配置完成自动化回归与候选包构建校验；不证明下一版本升级、正式发布、真实安装、生产或全部外部调用。
- 远端采集 API 任务/步骤/产物元数据，未下载任务日志或候选包，不编造远端通过/跳过计数。
- 38 项专用服务环境、行/分支覆盖率以及 O02/O10/R06-12a/R06-01/R06-02 等边界继续保留，详见 [发布计划](../../../../docs/plans/next-stable-release-plan.md)。

## 收口 2026-12-03T17:39:41+08:00
- 摘要：三阶段与 CI 修复快进合入并推送 main，516e7b8 的主线三环境通过；完成发布计划和版本规范复核，撤回直接采用 1.2.1 的建议，版本待公共契约判定
- 测试：main CI 47075994155：三环境完整回归、发行输入、候选包构建校验和产物上传全部 success; 安装版与源码严格工作流检查 ok=true；38 个本地链接有效、JSON 可解析、git diff --check 通过；1402 份合入快照中仅公共状态被修改，旧工作项及其他 refs/stash 保持; 隔离默认 check 版本对照：v1.2.0 退出 0，516e7b8 退出 1，项目哈希保持；这是已选择行为的兼容性证据，未改变实现；未重跑阶段本地全量
- 变更文件：.agent-workflow/30-records/current-status.md, .agent-workflow/30-records/work-items/W-20261203-main-integration/, docs/plans/next-stable-release-plan.md, docs/plans/release-version-assessment.md

## 原始产物治理说明

2026-12-10 按用户授权清理本工作项 2 个原始输出/临时产物。以上命令、结论、验收边界与阶段 Markdown 继续保留；原始文件名明确标为历史，原文件链接改为摘要说明。此处不再提供原日志逐字节复核，也不表示重新执行过历史测试。

历史变更清单和命令中的路径只说明当时发生的操作；正文中“已归档”等措辞为当时状态。清理明细、备份与历史映射见 [PF-003 治理工作项](../W-20261210-progress-artifact-governance/README.md)。
