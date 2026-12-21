# 主线合入与正式版本规划

- 日期：2026-12-03；来源：用户明确授权执行合并并规划新的正式版本。
- 原 main / origin/main：4b0373e5c5d33448b20bbd7f26e0cfd29da435b1。
- 原开发分支 fix-phase1-capability-init-20261202：516e7b86c179b9293a2c55e1ccd7ab972167b3ac；相对 main 新增 12 笔提交，main 是其祖先。
- 获取远端后确认两分支本地与远端一致，工作区干净；目标开发提交独立 CI 47068882658 为 completed / success。
- 执行 git merge --ff-only --quiet fix-phase1-capability-init-20261202，再普通推送 refs/heads/main:refs/heads/main；无冲突，无额外合并提交，无历史重写。
- 推送后 API 读回 main=516e7b86c179b9293a2c55e1ccd7ab972167b3ac；合入 tree 与原开发分支一致，当前在 main，合入后工作区干净。
- 形成 [下一正式版本计划](../../../../../docs/plans/next-stable-release-plan.md)，明确分支、版本说明、候选验证、真实 1.2.0 升级回滚、正式构建、发布读回及单独安装顺序。
- VERSION 仍为 1.2.0，结构仍为 v6；本轮未改产品实现、测试、CI 配置、CHANGELOG、标签、Release 或本机安装。

## 主线远端验收

- main push 的独立运行 47075994155，精确绑定 516e7b8，最终 completed / success。Ubuntu 22.04/Python 3.8、Ubuntu 24.04/Python 3.12、macOS 15/Python 3.12 的完整回归、发行输入检查、候选包构建校验和上传均成功；三份产物存在且未过期，见 [API 证据（原文件已清理，见摘要）](../validation-log.md#原始产物治理说明)。
- 不用开发分支同 SHA 的绿灯替代 main 的独立运行。远端计数以原始日志为准，本轮只核对 API 的运行/任务/步骤/产物信息，不编造 passed/skipped 数量。
- 上一轮旧 main 4b0373e 的运行 47073794062 是 cancelled/部分失败的历史事实，保持旧证据；本次 main 已包含 CI 兼容修复。

## 资料提交和验证边界

- 本次资料提交将包含公共状态、本工作项、正式版计划；提交号由本文件 Git 历史定位，推送后的最终 HEAD CI 在会话交付中独立核对，避免记录自身提交号循环。
- 保留原工作项、活动引用、原开发分支、其他 refs 和既有 stash；本次不以合并为由删除任何分支。
- 既有 38 项环境跳过、未采集行/分支覆盖率及后移问题继续保留，详见发布计划。本次合并通过不等于下一版本已验收发布，也不等于实际安装更新。
