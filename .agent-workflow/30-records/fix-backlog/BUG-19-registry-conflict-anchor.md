# BUG-19 身份冲突拒绝登记后仍改写既有锚点

| 定级 | 状态 | 发现及复现版本 | 修复版本 | 认领工作项 |
| --- | --- | --- | --- | --- |
| 必须修 | 已随版本发布 | 1.4.0-beta.2 | 1.4.0-beta.3（预发布） | `W-20261215-global-registry-evolution` |

## 问题与复现

在临时中央库登记 A，保留其原位置。另建有工作流的 D，锚点仅含 `schema_version=1` 及 A 的 `node_id`。保存原字节，执行 `register D`，核对退出码、中央列表、revision 和 D 的锚点。

预期拒绝冲突且保留 D 原有配置。实际中央正确拒绝，D 的文件已写入 `backend`、`registry` 和 `network_enabled=true`，造成已绑定的假象。未观察到中央把 A 迁往 D。

## 根因与修复约束

[登记实现](../../../experiments/frontier/global_registry.py)的 `_register` 先调用会写文件的 `_ensure_identity`，随后进入中央事务核对现有路径。建议分开拟定身份和写入，在持锁复核后再落盘。不得为撤销冲突覆盖外部新内容。中央繁忙或不可达时保留新身份用于补登记的既有语义需单测保护。

## 验收标准

- 同身份不同路径、同路径不同身份、墓碑补账、禁止自动迁址等确定性拒绝场景，原锚点逐字节不变，未建锚点时不新增，中央事实和 revision 不变。
- 正常首次登记、同项目重复登记、显式迁址、中央故障后补登记及并发竞争分别测试，不通过移除旧网络保护解决问题。

## 认领记录

2026-12-15 由 [W-20261215-global-registry-evolution](../work-items/W-20261215-global-registry-evolution/work-item.md) 认领，验收组 B1。尚未开始修复。

## 验证记录

2026-12-16 本项已随 [1.4.0-beta.3 预发布](../work-items/W-20261215-global-registry-evolution/progress/005-beta3预发布与下载核验.md)，发行提交 `52f6e9a`。

2026-12-15 开发分支隔离验证通过。身份和位置冲突拒绝后，原锚点和中央版本保持不变。缺少锚点且位置冲突时不创建文件。保留中央暂不可用后的补账路径。[验证范围](../work-items/W-20261215-global-registry-evolution/validation-log.md)。尚未发布。

2026-12-15 源码与安装包 CLI 均返回退出码 2。D 锚点新增三个字段，中央仍为 3 个项目、revision 6。[复现范围](../work-items/W-20261215-global-registry-evolution/validation-log.md)仅证明现状，修复未验收。
