# 维护者发布指南

## 版本来源与规则

根目录 `VERSION` 是构建时产品版本的唯一输入。构建时自动生成包内 `VERSION`、manifest 版本、发行信息与发布说明。README 引用版本文件；介绍具体版本的新增能力或发布状态时，必须与使用指南、兼容说明一起核对，不能仅修改版本号。

- 修复兼容问题使用补丁版本，新增兼容能力使用次版本，破坏受支持契约时评估主版本。
- 预览版本使用 `-beta.N`，需要冻结候选验证时可使用 `-rc.N`；正式版移除预发布后缀，生成新的发行包。
- 已发布版本与标签不可换内容。保留 beta 原包，不通过改文件名或修改其 manifest 将旧包冒充正式包。
- 工作流结构由包内模板 `WORKFLOW_VERSION` 管理。项目结构、入口路由或强制规则变化才需要相应迁移；产品发版不会自动迁移所有项目。
- 历史 CHANGELOG、测试中的历史版本样例和原始证据保留当时版本，不全仓替换。

源码 main 是集成主线，发行标签采用 `v<产品版本>`。发布渠道由版本后缀派生为 `preview` 或 `stable`；包内 stable 只表示版本类型，不证明包已经发布。

## 准备候选

先按 [兼容与支持边界](compatibility.md) 逐项核对旧 CLI/API、退出码、配置和状态格式。记录正常对照、诊断变化和未覆盖调用者；测试通过不能自动证明所有旧自动化无影响。历史 1.3.0 的缺状态提醒与低风险补缺收紧仍需保留在升级说明；1.4.0 需说明结构 v7、旧产物对收口的影响、默认自动登记及交付审批限制。

修改 `VERSION` 后，同步 `agent-workflow/SKILL.md` 和 `experiments/frontier/skill/SKILL.md` 的 `metadata.version`（`metadata:` 下一行缩进两格，版本值用双引号），以及组合入口正文“本版是”所在行。保留历史版本说明。`check-release` 与 `build` 只核对，不改写入口。

验包时，早于 `2.0.0-beta.2` 的历史包可缺少版本块，从 `1.4.0-beta.2` 起仍需核对正文版本。`2.0.0-beta.2` 曾使用两代入口，仅 `890ecec` 和 `12e0191` 共用的原始入口摘要允许省略版本块。清单与入口一致性校验不能证明发行来源，仍须独立核对可信渠道提供的摘要。

在 CHANGELOG 首个章节记录本次变化及升级影响。候选封板可使用 `版本 - YYYY-MM-DD`；若仍处于持续编辑阶段才使用“未发布”。正式发布时日期填写实际发布日期，已冻结的版本说明不得再被后续提交改写。

将 `RUN_REPORT` 指向源码树外的新文件。按[用户视角验证说明](../experiments/frontier/VALIDATION.md)收集逐项结果和会话证据，封板前运行 `validation_gate`。缺少材料或检查未通过时保留缺口，暂缓放行。CI 负责保存各平台的测试报告，独立试用和证据核对另行完成。

2.0 RC 还需按[联合验收清单](../experiments/frontier/VALIDATION.md#20-rc-联合验收)运行 `rc_matrix catalog` 和 `rc_matrix check`。前者检查映射，后者复用登记簿门槛并核对同轮实测材料。按子项审阅原始依据，分别记录未测和试用补验范围。

```bash
python3 -B experiments/frontier/build_release.py check-release
python3 -B -m pytest tests experiments/frontier -q -rs -p no:cacheprovider \
  -p experiments.frontier.validation_run --validation-report "$RUN_REPORT"
```

普通回归与 CI 完整采集两个目录，默认关闭真实服务。对照上个候选的节点清单和[三组结果](../experiments/frontier/VALIDATION.md#如何阅读分组)，解释新增、移除或改名的用例。研究工具仍执行。每项跳过都要登记原因和处置，映射场景须实际通过。分组不改变门槛，也没有固定的允许跳过数量。

改动服务适配器、连接、读写或并发契约时补验受影响的真实后端。共享的路由、加入、退出或恢复影响两端时分别复核。准备[专用环境](../experiments/frontier/p2-services.md#连接与隔离)后，在上面的完整命令中追加 `--service-tests` 并使用新的报告路径。配置不全时逐端注明缺口，待补验后再判断相关兼容性。保留同一候选的新旧会话和独立探索要求。

构建输出放在源码仓库外，用 `PACKAGE_OUTPUT` 和 `ARCHIVE_OUTPUT` 指定新的绝对路径：

```bash
python3 -B experiments/frontier/build_release.py build \
  --output "$PACKAGE_OUTPUT" --archive "$ARCHIVE_OUTPUT"
python3 -B "$PACKAGE_OUTPUT/scripts/release_package.py" verify "$PACKAGE_OUTPUT"
```

普通构建允许制作本地候选。`release-info.json` 记录源码提交、是否有未提交内容，以及实际交付内容摘要；没有可识别的 Git 来源时提交和状态为 null。没有嵌入构建时间或本机绝对路径，同一输入可重复构建。

候选包必须在独立临时技能目录验证：首次安装、旧包到新包的 update、重复执行、rollback 和项目核心能力。检查结构与状态前后保持预期，禁止使用真实安装目录充当测试目录。

文档同步和本仓库工作流记录在封板前完成；真实安装在正式资产下载核验后更新。发行前使用当前已安装版本维护状态与活动，切换前结束旧写入，切换后统一使用新安装版。不要为了提前试用而把未发布候选覆盖到真实 skill 目录。

## 正式发行检查

准备精确的发布提交，确认本次变更和验证证据已经纳入审查。以待发布标签作为 `RELEASE_TAG`，再从干净提交构建：

```bash
python3 -B experiments/frontier/build_release.py check-release \
  --require-clean --expected-tag "$RELEASE_TAG"
python3 -B experiments/frontier/build_release.py build \
  --require-clean --expected-tag "$RELEASE_TAG" \
  --output "$PACKAGE_OUTPUT" --archive "$ARCHIVE_OUTPUT"
```

源码脏状态、未知 Git 来源或标签与 VERSION 不一致会阻断这一构建。发布前另确认 CHANGELOG 已填写真实日期，当前代码未自动发布标签或 Release。

完整包继续由 `agent-workflow/` 和 `experiments/frontier/` 组合生成。manifest 维持 v1 协议，新增发行信息作为普通交付文件纳入清单；旧包没有这些文件仍可校验。

## 发布与读回

完成发布授权后，建立与已验证提交一致的标签和 Release，附完整压缩包、摘要及包内生成的 `release-notes.md`。预发布标志应与版本后缀一致。

下载实际发行资产，重新校验摘要、包版本、结构版本及源码提交。核验通过后再更新对外的稳定发行入口。中断重试仅复用内容一致的既有资产，不覆盖不一致的已发布内容。

发行包准备、公开发布和本机安装是三个分别可验证的步骤。发布之后若需要更新本机，使用[安装更新流程](usage.md)，并单独核验结果。

发布完成后的安装与远端读回记录可作为后续文档提交；它不改变已冻结的发行标签和运行包。记录须注明发行 SHA、后续记录 SHA 和各自 CI，不能用后续 main 的文档提交冒充发行来源。

## 持续集成

仓库的发行检查工作流执行版本检查、自动化测试、构建、独立包校验，并保存候选压缩包与摘要供审查；它不会创建正式 Release 或更新用户安装。

声明支持的系统与 Python 版本通过矩阵验证。跳过项和尚未执行的远端矩阵仍需如实记录，不能用一次本机通过代替全部环境验收。
