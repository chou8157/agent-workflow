# 三路线实测与最终选型

## 实际交付

- 在 `experiments/global-registry-route-validation/` 完成扫描、JSON、SQLite 三个标准库原型，并建立统一黑盒契约、路线专项故障测试、组合测试和微基准。
- 实验只操作 pytest 临时目录或 `/private/tmp` 专属目录；未修改稳定版、安装版、现有 `experiments/frontier/` 或真实外部项目。
- 最终方案选择“只读扫描发现 + SQLite 唯一中央权威 + JSON 停写迁移/导出”，详见 `docs/research/2026-12-08-global-workflow-registry-route-selection.md`。

## 最终复跑

从仓库根目录实际执行：

```bash
python3 -B -m pytest \
  experiments/global-registry-route-validation/tests/test_routes.py \
  experiments/global-registry-route-validation/scan_route/test_scan_route.py \
  experiments/global-registry-route-validation/json_route/test_route.py \
  experiments/global-registry-route-validation/sqlite_route/test_route.py \
  experiments/global-registry-route-validation/tests/test_fusion.py \
  -q --junitxml experiments/global-registry-route-validation/results/final-routes.junit.xml
```

结果：`83 passed in 14.17s`，无失败、错误或跳过。其中包括公共黑盒 27 项、扫描专项 20 项、JSON 专项 20 项、SQLite 专项 14 项、组合 2 项。

```bash
python3 -B -m pytest \
  experiments/frontier/test_node_workflow.py \
  experiments/frontier/test_file_store.py \
  experiments/frontier/test_sqlite_store.py \
  experiments/frontier/test_storage_common.py \
  -q --junitxml experiments/global-registry-route-validation/results/final-frontier-reuse.junit.xml
```

结果：`179 passed, 2 skipped in 61.25s`。两项跳过是 PostgreSQL/Neo4j 服务环境未启用，不是本地 file/SQLite 功能失败。

## 性能证据

- 三路线分别完成 100 项目、99 条 `contains` 边的三轮浅层星形 DAG 微基准，每轮 `list`/`subtree` 各 20 次并核对结果数量。
- 从九份原始 JSON 重新计算，构建均值为扫描 5.243 秒、JSON 4.199 秒、SQLite 0.491 秒；list 均值为 26.09/34.96/18.94 毫秒，subtree 均值为 26.39/36.55/18.74 毫秒，与 `results/benchmark-summary.md` 一致。
- 首次 100 层链输入因扫描路线真实触发 `max_depth` 限制而失败；后续仅调整输入形状，没有放宽实现限制。微基准不是生产 SLO。

## 结论与边界

- SQLite 承担唯一在线权威，扫描仅负责候选发现，JSON 仅负责停写迁移和导出；禁止在线双写。
- 首版默认不启用，不自动扫描磁盘，不改变项目本地事实来源；正式接入估算 8–14 人日，先在真实项目副本中完成 P1 最小查询闭环。
- 当前证据不覆盖稳定版接入、真实项目副本、发行包、真实断电、整盘故障、网络文件系统、Windows、多用户、跨设备、多 worktree、深链和大规模压力。
