# 验证记录

本文件只记录本工作项实际执行的命令和结果；候选发布前的历史验证见关联工作项，不在此重复冒充本轮结果。

## 已执行

| 日期 | 命令/对象 | 结果 | 证明范围 |
| --- | --- | --- | --- |
| 2026-12-11 | 文档与版本引用审阅 | 通过 | 识别 beta.1 与当前候选文档不同步的范围，并完成 README、CHANGELOG、使用指南、兼容说明、发布指南、Skill 入口、模板和项目记录同步 |
| 2026-12-11 | `git diff --check`、`python3 -B -m compileall -q agent-workflow experiments/frontier tests` | 通过 | 文档/测试夹具无空白错误，源码可编译 |
| 2026-12-11 | `python3 -B agent-workflow/scripts/check_workflow.py . --require-work-items --json` | 通过 | 当前项目工作流检查 `ok=true`、`issues=[]` |
| 2026-12-11 | `python3 -B experiments/frontier/build_release.py check-release` | 通过 | 版本 `1.4.0-beta.2`、渠道 `preview`、预期标签 `v1.4.0-beta.2`；本次检查时文档尚未提交，`dirty=true` 属预期 |
| 2026-12-11 | 发布相关定向回归 | 通过，159 passed | 发行治理、发行包、结构升级和工作流检查关键路径；临时 2.0.0 候选夹具已适配日期版 CHANGELOG |
| 2026-12-11 | `python3 -B -m pytest tests experiments/frontier -q -p no:cacheprovider` | 通过，1488 passed / 38 skipped | 当前源码完整回归；38 项服务环境未配置，跳过不计为通过 |
| 2026-12-11 | 干净提交 `ea7622b` 的 `check-release --require-clean --expected-tag v1.4.0-beta.2`、组合包 build/verify | 通过 | 版本 `1.4.0-beta.2`、preview、模板 v7、92 文件、`dirty=false`；来源提交为 `ea7622b93decc3c2f4deb895c4f6c31625a37a46` |
| 2026-12-11 | 完整包摘要 | 通过 | 压缩包 `/private/tmp/agent-workflow-1.4.0-beta.2.tar.gz`，SHA-256 `7fdaf5f1a57aa5af14321658e49a0dec546f2d113a1b0822e40683e078a4c6a0`；manifest SHA-256 `817327723dc3b0c8a5907974529b9bf627a9cf8e36091ac3518e0b333eeb1607` |
| 2026-12-11 | 临时安装、1.3.0 → beta.2 更新、重复更新、回滚 | 通过 | 92 文件包 verify 通过；更新状态 `updated`，重复更新 `unchanged`，回滚状态 `rolled_back`，最终临时安装恢复 `1.3.0`，项目数据未改变 |
| 2026-12-11 | 分支和标签推送 | 通过 | `feat-global-registry-p1-20261209` 已推送到 `ea7622b`；`v1.4.0-beta.2` 已推送并固定于 `ea7622b`；未修改 `main` |

## 待执行

- Release 资产下载和 SHA-256 读回。

GitHub Release 尚未创建：本机 `gh` 已安装，但当前 `github.com` 登录令牌无效，待重新认证后执行创建和读回。

## 未覆盖边界

真实安装、`main` 合并、外部项目迁移、生产环境和专用服务环境不属于本工作项当前自动步骤。
