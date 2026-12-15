# 验证记录

## 2026-12-15 开发前基线

- 当前分支 `feat-global-registry-p1-20261209`，HEAD `f48b331`。与 `bc38072` 相比前一 checkpoint 仅更新五份工作流文档。`git diff v1.4.0-beta.2 HEAD -- agent-workflow experiments/frontier` 为空。
- 复核此前 `bc38072` 隔离实验记录。用 `v1.3.0` 创建的旧库有一个父节点、十个分散子节点和两条带证据活动。旧版和当时源码同窗汇总均读取 11/11，活动来源一致。另有两个新登记项目。拒绝直接换库后原报告仍成功，两库节点和边、中央 revision 及 172 份非数据库文件摘要不变。本轮没有重新生成这套大样本。13 个项目、10 条边是合并预期。
- 本轮执行 `python3.10 -B -m pytest -q -p no:cacheprovider experiments/frontier/test_global_registry.py experiments/frontier/test_global_registry_cli.py experiments/frontier/test_light_cli.py`，49 passed。该结果只覆盖原有测试。

## 本轮新增隔离验证

使用临时 HOME 与临时 `AGENT_WORKFLOW_REGISTRY_HOME`，不接触用户登记库。使用 `experiments/frontier/fixtures/p4/nodes` 的项目副本布置父、子、独立项目三个同级目录，再单独用虚构项目对照源码 CLI 和已安装 beta.2 CLI。

| 验证 | 实测结果 |
| --- | --- |
| 发现与绑定 | 只扫父目录仅找到父项目，标为 `independent_network`。显式直接登记被拒绝，父子锚点字节不变。 |
| 半切换 | 手工布置临时目标已有两节点及其边、仅父节点指向目标的现场。`aggregate` 从 `full` 2/2 变为 `partial` 1/2，子节点绑定不一致。双方指向目标后恢复 2/2。解除关系后中央仍有 3 个项目，父级只汇总自己。此为合成状态对照，不是迁移实现验收。 |
| 跨版本 | 从 `v1.3.0` 读取 `sqlite_store.py`、`storage_common.py` 到临时目录，旧适配器 `apply` 能向临时中央库追加第二父级。注销子项目后旧适配器快照仍含该节点，当前适配器投影已排除。未据此推断所有旧客户端行为。 |
| 两套 CLI | 源码和安装包分别在空临时环境复现 [BUG-18](../../fix-backlog/BUG-18-registry-parent-bypass.md) 与 [BUG-19](../../fix-backlog/BUG-19-registry-conflict-anchor.md)。前者增加第二父级后 `doctor` 仍为 `ok`，后者中央拒绝但本地身份文件新增三个字段。 |

未执行功能修复、成功迁移、进程中断及恢复演练、全量回归、实际项目切换或发行验收。上述现状作为新增测试的对照。

## 2026-12-15 需求确认后的文档核验

- 工作区和基于 `f48b331` 的临时副本均通过安装版 `check_workflow.py --require-work-items --json`，未报告结构问题。工作项保持 `planned`。
- 按 23 份候选文件核对提交范围，排除本机能力配置、身份、接入工作项与两个公共文件中的接入段落。临时副本通过补丁应用及空白检查。工作区 185 处、候选副本 183 处本地链接可定位。
- 看板 21 项中 12 项待认领、4 项由本工作项认领、5 项已随版本发布。此轮核验限于规划与交接材料，未执行产品回归或实际升级迁移。
