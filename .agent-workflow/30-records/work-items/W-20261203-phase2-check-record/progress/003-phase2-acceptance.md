# 第二阶段实施与验收

- 日期：2026-12-03；基线 HEAD：8ff643c；开发分支：fix-phase1-capability-init-20261202。
- 范围：2A 为 O04/O07，2B 为通过兼容门槛的 O23、O27 和 A03。版本仍为 1.2.0，模板结构仍为 v6。
- 运行实现仅修改 check_workflow.py、finalize_context.py、light_report.py、mvp_light.py。任务状态格式、状态转换、能力依赖、升级事务、发布/审批与实际安装保持原状。
- 2A 按路径/类型/补缺动作生成共同计划；模板资源与路径预检，文件仅新建。缺项目状态补中性 YAML；健康/重复调用零写入。checker 复用 task_context.read_state，任务缺状态默认提醒仅在明确启用能力时生效。
- 2B 从 Git NUL 流获取真实路径，普通指纹冻结，特殊路径兼容查找真实存在的旧 marker；新正文使用单独转义。Git 两次读取关闭可选索引刷新以保持只读，但不宣称原子快照或完整幂等。
- 报告只增加 scope 呈现参数：self 不适用，subtree 保留真实 0 和版本，缺失标未提供；来源结果值和关系库访问边界不变。当前架构及检查/收口文档同步，历史评估保持。

## 证据入口

- 2A：2a-baseline.log、2a-regression.log；正式测试最终 63 例，初始 61 例旧 HEAD 回归为 42 failed、19 passed；补充的模板类型和混合问题用例见 baseline-additional.log。
- 2B：2b-baseline.log、2b-independent-cases.json；另补真实 Git copy 样例，旧版返回 source→target 拼接串的失败证据见 baseline-additional.log。
- 阶段整体：base-suite.log、full-py312.log、full-py38.log（以真实终态输出为准），组合包见 candidate-package.json。
- CI：ci-preflight.json、ci-log-diagnosis.json、002-ci-diagnosis.md。用户 Chrome 登录有效，已取得完整日志；不再以无 gh/API Token 认定无法访问日志。

## 已解决

- O04：minimum 缺入口未补却新增其他模块、目录类型误判、中性状态骨架不完整、健康重复补缺写入范围失控。
- O07：checker 与权威状态读取不一致；合法旧日期和扩展字段不受影响。已确认的缺状态提醒契约落地，只提示预检。
- O23：已覆盖的特殊路径定位与呈现失真，以及本次路径修正引入的跨版本 marker 识别风险。
- O27/A03：本项目关系版本 None 的误导提示、当前架构事实过时。

## 仍存在与未覆盖

- R06-01 仍存在：工作流纳入 Git 时，旧/新实现双次 finalize 都可能记两条。R06-02 工作归属未解决，Git 快照不能证明属于本轮；稳定工作区与单写者是兼容查询前提。
- 第三阶段 O24/O03/O17 未实施；不把当前阶段当成交付输入、报告输出保护或审批/事务修复。
- 远端 CI 尚未重跑：Ubuntu 既有试跑工具硬编码 /private/tmp 的问题由本地注入定位；macOS runner 启动配置不受支持。38 项本地专用环境跳过不算通过。
- 未验所有真实项目、跨机器并发、断电、Windows 和任意文件名编码；本机尝试创建非 UTF-8 字节文件名被系统拒绝，因此不能声称已覆盖该路径类别。
- 没有采集行/分支覆盖率，不宣称百分比覆盖；补结构不等于恢复历史业务事实，提示待迁移不等于任务已迁移。
- 没有新增提交、推送、合并 main、发布或更新实际安装。本地候选包 dirty=true，不是正式发行资产。

## 后续顺序

1. 按实际授权做第二阶段 Git checkpoint，精确白名单包含实现、测试、说明与此工作项证据。
2. 单独处理 CI 兼容：试跑工具采用系统临时目录，并增加平台路径用例；核实可用 macOS runner 后调整单项配置。推送/触发远端验证另按授权执行，取得精确提交结果后才能补记矩阵通过。
3. 第二阶段交付与 CI 缺口确认后再安排第三阶段，按 3A 交付输入保护→独立验收→3B 报告输出保护推进；当前尚未开始第三阶段。
