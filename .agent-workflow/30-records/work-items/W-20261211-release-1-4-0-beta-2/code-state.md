# 代码与发布状态

核对日期：2026-12-11。

## 固定发行来源

| 对象 | 已确认结果 |
| --- | --- |
| 实验分支 | `feat-global-registry-p1-20261209` |
| beta.2 发行提交 | `ea7622b93decc3c2f4deb895c4f6c31625a37a46` |
| beta.2 annotated tag | `2f1aaaa094e37d2ccb65d74ab60db227190c89ea`，peeled commit 为上行发行提交 |
| beta.1 保留提交 | `766fabc6c3f85a0028f38b583cfc17888c94ea79` |
| main 保持提交 | `a0c45691a2bfc890ed91d5c84022549a63082914` |
| 已推送的包验证记录 | `8ffa1e863a6ce4ccd3c7ec694ce6efba405cdc56`，不是发行来源 |
| 后续收口记录 | 承载本文件及活动证据的提交继续保留在实验分支；以该文件 Git 历史和实际远端读回识别，不移动发行标签 |

## Release 与资产

- [GitHub 预发布](https://github.com/chou8157/agent-workflow/releases/tag/v1.4.0-beta.2)：`isPrerelease=true`，`isDraft=false`；发布于 `2026-12-11T13:28:19Z`。
- 三个资产：`agent-workflow-1.4.0-beta.2.tar.gz`（148053 字节）、同名 `.sha256`、`release-notes.md`；已实际下载并核对三个远端 digest。
- 压缩包 SHA-256：`7fdaf5f1a57aa5af14321658e49a0dec546f2d113a1b0822e40683e078a4c6a0`。
- manifest SHA-256：`817327723dc3b0c8a5907974529b9bf627a9cf8e36091ac3518e0b333eeb1607`。
- payload SHA-256：`792d08b80fe7ddaf59fc85177f18c4063ac7744282b5778172f604d1d26f5882`。
- 下载包为 `1.4.0-beta.2` / preview / v7 / 92 文件，源码状态 `dirty=false`。
- API 的 `targetCommitish=main` 是创建 Release 时的默认元数据；实际标签早已存在并固定到 ea7622b，远端 main 未变化，不能把该字段解释为已合并主线。

## CI 与安装边界

- 发行 SHA 的[标签 CI 48789657290](https://github.com/chou8157/agent-workflow/actions/runs/48789657290)三环境成功；同 SHA 的分支运行 48789645078 也为 success。
- 记录 SHA 8ffa1e8 的[CI 48790414227](https://github.com/chou8157/agent-workflow/actions/runs/48790414227)三环境成功。
- 承载后续收口资料的提交单独核对其 CI，不借用发行 SHA 的结果。
- 真实安装只读 verify 为 `1.3.0` / 87 文件；本次更新与回滚只在隔离副本中执行。完整范围见[验证记录](validation-log.md)。
