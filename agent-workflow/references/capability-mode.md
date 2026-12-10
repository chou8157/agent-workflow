# 能力启用模式

工作流按能力模块渐进生长，不在初始化时复制所有目录。核心能力包括 `core`、`work-items`、`decisions`、`contracts`、`knowledge`、`evidence`、`delivery`、`audit` 和 `shared-workflow`。

- 默认 `minimum` 只启用 `core + work-items`。
- Profile 是初始化或追加能力的快捷参数；清单中的 `profile` 仅保留初始化标签，实际能力以 `enabled` 为准，扩展后不要求两者相等。
- 启用能力时自动补齐显式依赖，并写入 `.agent-workflow/.capabilities.json`。
- `check` 只检查已启用能力；`suggest` 只读提出建议；`enable` 只补齐缺失文件，不覆盖已有内容。
- 已有项目通过 `enable delivery audit` 一次增加多个能力，也可分次启用；`enable --profile standard` 追加对应预设，保留已有能力、原 profile 和扩展元数据。执行前说明请求能力、必要依赖及主要补写范围，已有授权覆盖时不重复审批。
- 清单缺失沿用旧项目兼容行为；合法旧清单缺 version 仍可读且不强行补写。已有清单必须包含 enabled 列表；若指定 version，只支持整数 1。损坏或不支持的配置应先停止处理，不以默认值覆盖或降写。
- 清单读取只校验，不自动补依赖或迁移；启用时才按既有规则补依赖。重复启用无新增内容时不重写清单。单进程预检和字段保留不等于并发更新或 I/O 失败事务保证。

标准流程：`扫描项目 -> 给出能力建议 -> 用户确认 -> 启用能力 -> 补齐结构 -> 自检`。

`global-registry` 是默认关闭的可选能力，依赖 `core`；三个 profile 均不包含它，不复制额外模板。显式启用后复用或创建 `.frontier-node.json`，本地清单写入成功后尝试补登记；失败以警告返回，之后显式 `reconcile`。重复 enable 无新增能力时不重试中央操作。

新建项目可追加 `--capability global-registry`；已有项目使用 `capability_context.py PROJECT enable global-registry`。中央仅由全局 CLI 的 `init` 显式初始化，启用能力不隐式建空库。基础脚本缺少组合模块时保持本地成功并提示使用完整包。

检查只核对本地锚点，不访问中央库；`--fix-low-risk` 不创建身份或补登记。统一升级在本地事务提交后补账；直接 `upgrade_workflow.py apply-safe` 保持本地操作。完整包的详细命令见 `references/registry-mode.md`。
