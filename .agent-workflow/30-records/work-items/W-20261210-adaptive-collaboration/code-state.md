# 代码状态

- 项目：agent-workflow。
- 分支：feat-global-registry-p1-20261209，沿用当前分支，未创建或切换。
- 实施起点：6a0ba7a594ca14cb2352850187e87829b77121bc；开工时工作树干净。
- 本次范围：协作参考和两处入口、use/record/finalize 规则衔接、收尾脚本及回归、提示数据和评估/兼容说明、当前工作项及 BUG-01/02 看板。
- 验收整改：收口快照保留根路径末尾换行，逐级检查父目录以避免沿链接读取仓库外文件；未改变 API/CLI、工作项状态格式和协作规则。
- 实现 checkpoint：`0b7e368bded8b3bc261fc1c88d499ca305277e40`，覆盖本需求 29 文件；提交树已逐文件核对。checkpoint 结果记录另随本轮记录提交进入 Git，见 [Git checkpoint](progress/005-Git-checkpoint.md)。
- 交付状态：本地 Git checkpoint 完成，尚未推送、合并、安装或发布。
- 实际安装：仍为 1.3.0/v6；本项候选在系统临时目录构建，未切换安装。
- 早期试用中的 Git 提交和推送发生于临时夹具与本地 bare 远端；本仓库交付证据以本文件列明的实际 checkpoint 为准。
