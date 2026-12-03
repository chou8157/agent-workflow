# CI 兼容问题诊断与最小修复

- 日期：2026-12-03；开发基线 845165d；继续 fix-phase1-capability-init-20261202。
- 用户已授权单独修复 CI，第二阶段实现与验收 checkpoint 保留，第三阶段未开始。

## 已核对的假设与证据

1. 试跑工具依赖 macOS 路径：run_trial 将 TemporaryDirectory 的 dir 写死为 /private/tmp。模拟该路径不可用时，新增成功/失败清理场景均先因 FileNotFoundError 停止，修复前结果为 2 failed、5 passed；不是回归测试本身要求新 helper 导致的导入失败。
2. 试跑业务主链普遍损坏：原有 5 项测试在未修复 macOS 源码上通过；旧 Ubuntu 两组 CI 均仅同一试跑测试失败。支持平台依赖定位，不足以声称所有真实环境无问题。
3. macOS 测试用例失败：旧 job steps=[]，日志报告执行器配置不受支持，测试尚未开始。官方当前 runner-images 表和 hosted runners 文档列出 macos-15，支持切换固定标签；真正能否调度必须远端验收。
4. 发行输入不一致：旧 Ubuntu 的“检查发行输入”成功、回归失败后包构建被跳过；没有证据将本次失败归因于发行版本或包内容。

## 最小修复与影响

- real_project_trial.py：移除 TemporaryDirectory 的专属目录参数，交由标准库选择系统临时目录，遵循 TMPDIR 等环境约定；保留隔离目录唯一性、上下文退出清理、原始来源只读、脱敏输出和退出码。
- release-check.yml：仅将 macos-14 改为 macos-15；Ubuntu 22.04/Python 3.8、Ubuntu 24.04/Python 3.12、macOS/Python 3.12 三组覆盖保持。触发方式、权限、回归、构建与产物上传步骤不变。
- 新增两个参数化回归场景：成功和副本创建故障；使用含中文/空格的系统临时目录，模拟 Linux 缺少 /private/tmp，断言清理、原来源哈希和输出脱敏。
- run_trial 是维护者试跑工具，不在 build_release.RUNTIME_MODULES 中；不修改安装包运行逻辑或包清单。
- 不创建宿主机 /private/tmp，不扩大权限，不删除测试，不跳过失败环境，不更改第三阶段、事务、业务状态或实际安装。

## 已执行验证

- 未修复原集合：5 passed，4.70 秒。
- 加入路径回归、未修复源码：2 failed、5 passed，7.52 秒，见 baseline-regression.log。
- 最小修复后同一集合：7 passed，9.42 秒，见 targeted-py38.log。
- 工作流 YAML 解析通过，仍为 3 组矩阵、7 个步骤。
- Python 3.8 编译试跑及三项基础脚本通过，缓存位于临时目录。
- 官方标签依据见 runner-support.json；原始远端日志保留在第二阶段工作项。

## 验收与回退边界

基础与 Python 3.8/3.12 完整回归分别记录。远端结果须绑定本项修复后的提交，核对三组运行、回归、构建和产物步骤；本地通过不能替代。出现新失败先读取精确日志，不能自动删减测试或修改相邻运行协议。

本项最终单独提交，可在同一开发分支按授权通过反向提交撤回本项修改；不使用 reset、强制推送或改写第一/二阶段提交。正式发布、合并 main 和安装仍不在本项范围。
