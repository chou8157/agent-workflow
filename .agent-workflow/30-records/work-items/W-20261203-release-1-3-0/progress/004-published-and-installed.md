# 1.3.0 正式发行与安装

日期：2026-12-03（Asia/Shanghai）。本记录只描述已完成事实，后续 Git 归档另行核对。

1. 最终发行 SHA 9b8f0cf；准备分支快进 main 无冲突，main 和 v1.3.0 标签均推送，三环境 CI 通过。
2. Release 467735553 于 22:23:15 正式发布；实际压缩包、摘要和 notes 下载核验通过，随后设置 Latest 并读回。
3. 正式包为 1.3.0 / v6 / dirty=false，87 个清单文件校验通过；实际下载包在仓库外完成核心运行验证。
4. 正式下载包更新本机 skill 为 1.3.0，安装内容与下载包逐文件一致，quick_validate 通过；旧 1.2.0 完整备份保留。
5. 新安装版检查当前项目 status/plan 为 complete、结构 v6、无迁移或文档待审；安装更新及只读检查未改仓库原有 1444 个受管文件。

## 证据入口

- `release-ci-evidence.json`（历史文件，已清理）：最终候选、main、tag 的精确 SHA、任务和步骤结论。
- `final-package-isolation.json`（历史文件，已清理）：真实旧包至最终包的 51 命令隔离验收。
- `published-release.json`（历史文件，已清理）、`published-download-verification.json`（历史文件，已清理）：Release、摘要、实际下载和独立执行。
- `installed-verification.json`（历史文件，已清理）、`installed-project-status.json`（历史文件，已清理）、`installed-project-plan.json`（历史文件，已清理）、`installed-project-check.json`（历史文件，已清理）：真实安装、备份与项目复核。
- `installation-plan.json`（历史文件，已清理）、`writer-preflight.json`（历史文件，已清理）：安装前计划指纹、写入进程核查与证据边界。

## 未覆盖

38 项专用环境未验，未采集行/分支覆盖率；不把本机验收等同于外部项目或生产验收。后移问题及默认检查 0→1 的自动化影响见 validation-log.md 和 docs/compatibility.md。
