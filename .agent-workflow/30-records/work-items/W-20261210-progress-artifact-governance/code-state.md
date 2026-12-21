# 代码与历史状态

- 当前分支：`feat-global-registry-p1-20261209`。
- 修复起点：`3caa634eb9d777c8f92fae221edf78950742cdbf`。
- 历史清理后基线：`81cb69d59711c855553103cc251a96741280ba27`；已应用并核对所有保护项。
- 隔离核验：57 个提交逐树比较，28 个需要重写；严格只删除 143 个冻结历史路径，其他文件字节、提交元数据与父子关系保留。
- main 保护值：`a0c45691a2bfc890ed91d5c84022549a63082914`。切换后核对所有其他 refs、配置及工作树字节。
- 修复 checkpoint：`873fe5f1e00773b1eabca3ec1ca4079c67024dd3`，父提交为上述清理后基线；81 个产品、测试与工作流文件按精确白名单提交。后续交接记录提交承接该实现，实际 HEAD 以 Git 为准。
- 远端交付：`0d4c5b6844ee85c8edde82fad95523dfa84a79fb` 已普通推送到 `origin/feat-global-registry-p1-20261209` 并建立 upstream；此前远端同名分支不存在。首次推送后独立读回远端分支与本地一致，远端 main 仍为上述保护值；后续仅补交接记录。
- 会话收尾基线：`e1adac3ff5508dcd22e4a69586312c63e3e01dad` 已推送，CI 48497637138 三环境全部成功。本轮其后的变更仅为最终交接记录；实际 HEAD 与记录提交 CI 单独读取，不借用该运行编号。

## 恢复与整合边界

- 完整仓库备份为 `/private/tmp/aw-pf003-20261210-r_2ddmr9/repository-before.bundle`；同目录 `workflow-before.tar.gz` 包含工作流和未跟踪现场。已核对 bundle 与 157 个清理文件的归档哈希。
- 临时目录可能被系统清理；此恢复点不是运行或接手前提。恢复前需保护当前修复提交与后续工作树修改，不能全量覆盖工作树。
- 其他 refs 仍持有旧祖先，未执行共享对象回收。当前分支可达历史干净，不等于整个 `.git` 物理删除旧对象。
- 普通 merge 会使旧 main 历史再次可达；未来整合需单独确定策略，不能以普通合并证明全仓历史干净。
- 下表对应旧文档中的 SHA；发行标签继续指向原始提交，不改写当时的 CI 或发布事实。

## 当前分支历史映射

| 原提交 | 清理后提交 |
| --- | --- |
| `43aeabc867ce793bd912fc4aea0d0cf9f8dbc868` | `4c803a20146b7ebf4cc04b728ee1efaa8fe90886` |
| `4b0373e5c5d33448b20bbd7f26e0cfd29da435b1` | `27010cbfaa0b890d7b3b3956606bad0c2d6d17c9` |
| `86d795ae43dfac51d0a0d11de2232ea887bef0f3` | `e2cdbcd6877a83c1c940aeafdfdd531b43f5981c` |
| `557b602178352d351e3cb854457c9aec0492719e` | `d259ebddca5374cffafbb952598eaaf004cda098` |
| `8ff643c1664e5dd17907267052d5dd9e28ff0706` | `fa80937f089498dad997f51a4be90614b088f65f` |
| `6f0b4d78768d617a82130d8d10f035fa755b374b` | `3215c00a6fc7686f65937378e5b91a5126d38502` |
| `845165d1512cdb54f7be35d771fea644bf1fad63` | `07895877b61f50c30d7449a5964745bae62b158d` |
| `7dda479cf804292919dbb8b4bbd7513f70f1e06b` | `96cab27ca07a2798e94742f6019dd337507b8fc0` |
| `b26caa492f124af6dd56895d2133e56a4b7a8d7e` | `d1bb51c5a4ecd6d15f6bd71e6d9007944e992c65` |
| `4b9848d30500617429cfb843ee7903733f552107` | `388d68228de42fd7d34ed019a16ff1cb190766e0` |
| `169119ed942d43c32da3571c4ccc78714d348901` | `115e4fd7deb13b6767833d6ce9bc9bb7e5014162` |
| `516e7b86c179b9293a2c55e1ccd7ab972167b3ac` | `c8c52144dd87d88fcede4cb4311caed195a9abac` |
| `4651f8c5cb9f58645499d020487fb0bbe79908ce` | `afa6821c40c7b05fc7c7b2b3e85c8c2faa60a7eb` |
| `566891748850eb602fd795483ab3f7b531911cea` | `a8a6f3b24092d6121adc2614e1b197de4ee42827` |
| `9b8f0cf40450abcc9c8e2581469b839d64f4e4a1` | `557f8e7c1d7ce0afe30f5b42cd91bdf27aeb70be` |
| `91990b7a1ff09beb44aaec23d6f1849112c87266` | `b2a1d7fc2bfb324454c693e37dd7d775db69195e` |
| `04e0be81f0e2b46c4693391a37c597048c61f7ef` | `43d6cea618671a268773e23fb4ce3c2073cbb128` |
| `15d893b65fa522341e7b1081c41ba4293e1092f0` | `0d73546a764bcc732b62eff8b164bcd9a73bb280` |
| `2b7afc3fac80673396ee21760028f9345d78c07b` | `8a9fcaf670a4a1b3a2e030a6404c984c9cfb34ab` |
| `686f78872dc028a9b2f637903f3ae511e4dd897b` | `d46803ff899aa89a7131332c0090c0acbe6b9962` |
| `3e8f33d41277c1c00e61aed60a9bea4c71bdd665` | `1cfc6d5e3b0ea4322df51e5634975d6fec7fb5dc` |
| `a0c45691a2bfc890ed91d5c84022549a63082914` | `f4ed362b8506f6ed59ba7c42e20dfff6025b9284` |
| `46df242156878738a9fdaaa84f7d8f8ecdf0d3b6` | `9db5f411d5eab72dbaac84076e02cdc75708c658` |
| `1c0db2d58ef716115d1e90f633a1b29adbffe5e6` | `d1932117a55da877eb9b9d04b872f429c0795fbb` |
| `1a4932a10ae5d09639a1bfe45997ac7d72a2420d` | `96e322b9d6257f3529d25ff74f6d1e160e903779` |
| `fa9f77b7f9283c67791a7461ca003896a907f463` | `4047d80ce795816c073d81553f476fe8afa8f731` |
| `fb0a372be6a1a661000eb99491516e54d3d58839` | `cbc656df7eff1abf69825acfdde586d4008ebcea` |
| `3caa634eb9d777c8f92fae221edf78950742cdbf` | `81cb69d59711c855553103cc251a96741280ba27` |

## 应用结果

2026-12-10 历史重写阶段已完成对象导入、当前分支引用比较更新及索引对齐。该阶段只有目标分支引用变化，其他全部 refs、Git 配置和工作树字节一致；当时修复尚未提交。后续获用户明确授权，以 `873fe5f` 完成本地修复 checkpoint，提交后重新核对 main、其他 refs、范围外文件及 143 个历史清理路径均保持预期。
