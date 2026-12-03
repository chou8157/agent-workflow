# 第二阶段本地 Git checkpoint

- 日期：2026-12-03；用户明确授权“行，进入 Git checkpoint”。
- 分支：fix-phase1-capability-init-20261202；基线提交：8ff643c1664e5dd17907267052d5dd9e28ff0706。
- 实现提交：6f0b4d78768d617a82130d8d10f035fa755b374b，包含 4 个运行文件、6 个测试文件、3 个使用说明文件。
- 已核对暂存及已提交文件与审查快照逐字节一致，4 个运行文件和 7 份原始测试日志的 SHA-256 与验收记录一致。
- 原有 11 个工作项的 159 个受管文件保持；本地 main、其他分支、远端引用及标签保持，仅推进当前开发分支。
- 本轮没有重新执行全量测试；原验收为基础 433 passed，Python 3.8.3/3.12.1 各 1040 passed、38 skipped，87 文件候选包 verified。
- 本次仅本地 checkpoint，未推送、合并 main、安装、发布或开始第三阶段；远端 CI、38 项跳过和 R06-01/R06-02 等限制继续保留。

## 归档方式

- 第一笔提交保存实现、回归测试和使用说明；第二笔提交保存架构/方案入口、项目状态、工作项、验证日志及独立证据。
- 第二笔提交包含本记录，因此不在正文写入自引用提交号；通过本文件的 Git 历史定位。最终两个提交号及工作区检查结果在会话交付中列出。
- 精确暂存文件清单，不使用 git add .；保留 acceptance-evidence.json 和先前进展中的历史快照。
- 机器证据：[git-checkpoint-evidence.json](git-checkpoint-evidence.json)。此文件记录实现提交之后、资料提交之前的保护核查，不冒充远端 CI 结果。

## 后续

单独处理已定位的 CI 临时目录与 runner 兼容问题，再按授权推送并取得精确提交的远端矩阵结果；第三阶段、合入 main、安装和发布仍分别安排。

## 本轮归档检查

- 安装版与候选版 check_workflow.py --require-work-items --json 均返回 ok=true、issues=[]。
- 当前待归档 Markdown 的 29 条本地文件链接有效；git diff --check 通过。
- 当前运行源码未变，因此复用原始验收日志并核对哈希，不把本轮静态归档检查计为一次新的全量回归。

- 全量暂存检查补充：3 份原始 pytest 失败日志共含 35 处输出自带行尾空格（2a-baseline.log、2b-baseline.log、baseline-additional.log）；保留原字节及 SHA-256，不清洗证据。除这三份原始日志外，全部暂存路径的 git diff --cached --check 通过。
- 两条活动证据的行范围哈希均有效；哈希计算保留行末换行。
