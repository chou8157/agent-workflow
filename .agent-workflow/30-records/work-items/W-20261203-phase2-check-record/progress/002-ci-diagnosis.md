# CI 日志与开工前置核查

- 2026-12-03 已使用用户 Chrome 的有效 GitHub 登录下载 run 47032988319 完整日志；此前把 CLI 未登录当作日志不可访问不充分。日志摘要与归档哈希见 `ci-log-diagnosis.json`（历史文件，已清理）。
- Ubuntu 3.8/3.12 均为 1 failed、937 passed、46 skipped，失败唯一为 test_complete_trial_preserves_sources_and_redacts_business_content。macOS runner 未启动，不能记为测试失败或通过。
- 当前与远程 main 的 real_project_trial.py 均硬编码 /private/tmp。该目录缺失的本地注入复现相同 needs_attention 和唯一 original_workflows_unchanged 检查；failure_type 为 FileNotFoundError，业务命令尚未开始。仅在临时探针中采用系统临时目录后 11 项检查通过；原试跑测试本机 5 passed。
- 判定：现有证据定位到既有试跑工具的平台路径依赖，尚未在 Ubuntu 重跑确认。第二阶段已获开发授权，第一阶段相关本地验收有效；解除“日志无法取得”阻塞，继续 2A。远端验收仍有缺口，不宣称 CI 恢复。
- 范围：试跑工具临时目录与 CI runner 配置作为后续 CI 修复安排，本轮不夹带修改。第二阶段按已定稿范围独立开发验收；全部留在原开发分支。
