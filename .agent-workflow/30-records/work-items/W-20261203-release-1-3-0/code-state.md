# 代码状态

- 发布准备与记录分支：chore-release-1-3-0；交付主线为 main，接手以实际 Git 状态为准。
- 创建基线：main/origin/main@4651f8c5cb9f58645499d020487fb0bbe79908ce。
- 本轮允许：版本、文档、工作流记录及发行验证所需的测试数据修正；没有产品运行逻辑变更。
- 初始工作树只有本轮发布工作项未跟踪；其余 tracked 文件及 refs/stash 已在临时 before.json 保护快照记录。
- 本节为准备时快照；最终提交、CI、主线整合和标签见下文。

- 首次 checkpoint：566891748850eb602fd795483ab3f7b531911cea；同名远端已推送，CI 47108661275 三环境通过。
- 最终冻结前追加本次 CI/干净候选证据及两处 Markdown 元数据对齐，运行包逻辑和模板不变。

## 正式发行与后续记录

- 冻结提交：9b8f0cf40450abcc9c8e2581469b839d64f4e4a1；从 4651f8c 快进 main 并推送，无冲突。
- 标签：v1.3.0；tag object bf3584011cd2668efd2a4f81e32893568f8e81e8，peeled commit 为上述冻结提交。
- 最终候选 / main / 标签 CI：47111222376 / 47118178807 / 47123271067，三环境全部成功，见 progress/release-ci-evidence.json。
- 发行资产已公开、下载核验通过、Latest 已读回；安装事务与备份见 progress/installed-verification.json。
- 发布后记录提交：91990b7a1ff09beb44aaec23d6f1849112c87266，已推送 chore-release-1-3-0 并快进推送 main；分支 CI 47137439535、main CI 47138508046 三环境成功。
- 最后收口提交仅更新完成状态和本次远端证据；其 SHA 可由本文件 Git 历史定位，交付时独立读回对应 CI，不以本文件中的既有运行替代，也不改动 v1.3.0 来源。
- 原开发分支、旧标签、stash 保留；不强推，不修改已发布资产，不删除备份。
