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
| 2026-12-11 | 临时安装、重建的 1.3.0 → beta.2 更新、重复更新、回滚 | 通过 | 首轮旧基线由本地 v1.3.0 标签归档后重建，来源字段为 null，不是正式下载资产；92 文件包 verify 通过，更新 `updated`、重复 `unchanged`、回滚 `rolled_back`，最终临时安装恢复 `1.3.0` |
| 2026-12-11 | 分支和标签推送 | 通过 | `feat-global-registry-p1-20261209` 已推送到 `ea7622b`；`v1.4.0-beta.2` 已推送并固定于 `ea7622b`；未修改 `main` |
| 2026-12-11 | 封板标签 CI `48789657290` | 通过，3/3 | `headSha=ea7622b93decc3c2f4deb895c4f6c31625a37a46`；Ubuntu 22.04/Python 3.8、Ubuntu 24.04/Python 3.12、macOS 15/Python 3.12 的发行输入、回归、构建和核验全部成功 |
| 2026-12-11 | 包验证记录提交 CI `48790414227` | 通过，3/3 | `headSha=8ffa1e863a6ce4ccd3c7ec694ce6efba405cdc56`，三个相同环境成功；与发行 SHA 的 CI 分别核验 |
| 2026-12-11 | `gh release view v1.4.0-beta.2` 与实际下载三资产 | 通过 | `isPrerelease=true`、`isDraft=false`，发布时间 `2026-12-11T13:28:19Z`；三个文件 SHA-256 均与 GitHub digest 一致；下载包解压 verify 为 1.4.0-beta.2 / 92 文件 |
| 2026-12-11 | 真实 1.3.0 安装的隔离副本 → 实际下载 beta.2 → 回滚 | 通过 | 先只读核验真实安装 87 文件；临时副本更新为 92 文件 beta.2，重复 update-plan 为 unchanged；回滚后恢复 1.3.0，所有非缓存文件与副本初始内容一致；真实安装前后摘要未变 |
| 2026-12-11 | `git ls-remote` 分支与标签读回 | 通过 | 发行标签 peeled commit 为 ea7622b；beta.1 仍为 766fabc，main 仍为 a0c4569；封板后的维护提交单独推进实验分支 |
| 2026-12-11 | 发布后文档、状态和工作流自检 | 通过 | 本轮涉及的 22 份 Markdown 相对链接均可解析；源码工作流检查 ok=true / issues=[]，diff 无空白错误；发行输入仍为 beta.2 / preview，收口提交前 dirty=true 属预期；工作项 completed，安装版脚本已记录一条真实活动 |

## 发布结论与纠正

Release 已创建并完成实际下载核验；此前“gh 登录令牌无效”的判断不成立，失败来自沙箱网络限制，在允许的执行环境重试后认证和发布正常，不需要用户重新登录。

后续文档只澄清已发布状态、默认规则和验证边界，未修改运行代码或冻结资产。相对链接、工作流检查和 diff 检查均通过；不以维护分支的后续文本反向改写 beta.2 发行来源。

## 未覆盖边界

真实安装、`main` 合并、外部项目迁移、生产环境和专用服务环境不属于本工作项当前自动步骤。
