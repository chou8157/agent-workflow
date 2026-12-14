# 验证记录

日期：2026-12-14。只记录本次安装与项目同步的实际验证，不重复宣称发行前完整测试为本次新结果。

| 验证对象 | 结果与证明范围 |
| --- | --- |
| Git 与远端发布 | 当前分支初始干净，HEAD/远端为 95b480d；beta.2 为非草稿预发布，标签 peeled commit 为 ea7622b；main 为 a0c4569 |
| 下载资产及解压来源 | 三资产 SHA-256 与实时 Release digest 一致；解压目录逐文件与已下载压缩包一致 |
| 安装前计划 | 当前 1.3.0，目标 beta.2，指纹绑定；项目结构 v7 无迁移，AGENTS 旧基线与新模板发生两处重叠 |
| 安装 update / verify | updated；新安装 beta.2 的 92 交付文件通过，与下载包全部非缓存文件一致；quick_validate 输出 Skill is valid! |
| 原安装备份 | before 为 1.3.0 / 87 文件，verify 通过；与先前核验的 1.3.0 副本逐文件一致 |
| 模板审阅与项目事务 | 仅 AGENTS 模板新增全局登记说明和产物保留规则；手动保留定制内容并合入两项增量后，项目事务 committed，写集为 AGENTS.md 与 .document-baseline.json |
| 更新后统一计划 | complete，工具 unchanged，项目结构 v7 / up_to_date=true；无迁移、审阅、冲突、产物问题和未完成事务 |
| 项目工作流检查 | 新安装版 check_workflow.py --require-work-items --json 返回 ok=true / issues=[] |
| 回滚预检 | rollback-plan 为 planned，目标 1.3.0；本轮未实际回滚新安装 |
| 保护验证 | 22 个既有工作项文件未变，全部 Git 引用未变，能力清单未变，全局登记簿未启用；业务源码未修改 |

## 未覆盖

本轮未重新执行完整源码回归、长期场景试用、外部项目迁移或生产验证。仅升级程序不代表项目资料能随程序回滚；当前项目原本已是 v7，退回 1.3.0 前须单独确认可用写入范围。

## Git 交付前核验（2026-12-14）

- 实时 `git ls-remote`：实验分支与本地 HEAD 均为 `95b480da7a1218473348d2d5f148b4ae8dfd594b`；main 为 `a0c45691a2bfc890ed91d5c84022549a63082914`，beta.2 标签对象为 `2f1aaaa094e37d2ccb65d74ab60db227190c89ea`、发行提交为 `ea7622b93decc3c2f4deb895c4f6c31625a37a46`。
- 差异审阅：仅 `.agent-workflow/` 记录、项目说明、模板审阅基线及根 `AGENTS.md`；产品源码、产品模板、版本号与发行配置无变更。
- 安装版 `check_workflow.py . --require-work-items --json`：`ok=true / issues=[]`；`release_package.py verify`：beta.2 / 92 文件通过；`git diff --check` 通过。
- GitHub Release 读回：beta.2 仍为非草稿预发布，压缩包 SHA-256 与安装记录一致，三个资产仍为 2026-12-11 上传的版本。
- CI 配置审阅：分支推送会运行检查并保存候选产物，权限为 `contents: read`，不创建或覆盖 GitHub Release。最终提交的 CI 须按该提交单独核对，不能复用发行提交或 `95b480d` 的结果。
