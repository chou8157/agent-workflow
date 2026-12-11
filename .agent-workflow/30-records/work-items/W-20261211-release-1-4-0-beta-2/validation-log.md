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

## 待执行

- 文档修改后的 `check-release --require-clean --expected-tag v1.4.0-beta.2`；
- 完整回归与组合包构建/verify；
- 三环境 CI；
- 临时技能目录安装、更新、重复更新、回滚；
- Release 资产下载和 SHA-256 读回。

## 未覆盖边界

真实安装、`main` 合并、外部项目迁移、生产环境和专用服务环境不属于本工作项当前自动步骤。
