# 私有仓下的分支门禁：从「事后报警」到「事前准入 + 事后对账」（v2.2.x 补充）

> 适用场景：集成分支必须过 required checks，但托管平台的服务端分支保护不可用（私有仓 + 免费计划、内网自建 Git、平台能力缺失）。
> 定位：本文是 `docs/security-and-policy.md` §8.1 / §8.2（INV-22 / INV-23）的落地说明，不新增不变量，不改变契约。

## 1. 问题形状

很多团队第一次接框架时都会落到这个组合：仓库私有、平台免费计划、集成分支靠 PR 合并。此时 `required_status_checks` 在服务端设不上——调用分支保护 API 会直接返回：

```
403 Upgrade to GitHub Pro or make this repository public to enable this feature.
```

后果不是「少一道门」，而是**门只存在于一条路径上**。真实世界里至少有三条路能绕开：

1. 网页点 Merge（不经过本地发布工具，不校验任务状态、不等检查）；
2. 本地手工 `git push origin <集成分支>`；
3. 平台外提交（别的机器、别的工具直接推）。

三种绕法的后果是同一种：事件链与状态面被写坏，而后知后觉。这类事故的典型特征是「合完之后才有人发现索引少了几条」——本框架自己的适配层就因此丢过两次账。

## 2. 两层结构（缺一不可）

| 层 | 位置 | 作用 | 局限 |
| --- | --- | --- | --- |
| 事前准入 | 发布工具（PR → 合并的那条唯一路径） | 没有 required 清单全绿就拒绝合并 | 只约束走工具的人 |
| 事后对账 | 集成分支的 push 流水线 | 每个新提交必须能追溯到「PR 已合并 + 合并时检查全绿」 | 事后，不能阻止，只能点名 |

只做第一层，等于把门建在一条小路上；只做第二层，等于门永远开着但有人记账。两层加起来，才在没有服务端能力的前提下拿到最接近「强制」的效果。

**必须写清楚的边界**：第二层不是拦截。它让绕过必须留下痕迹、并被流水线点名变红，但不阻止动作发生。任何把它描述成「已拦截」的文档都是在骗自己——`gateAssurance.remoteProtection.status` 该写 `unavailable` 就得写 `unavailable`，降级承接写进 `localFallback`（INV-23）。

## 3. 事后对账的判定口径

对集成分支上的每个提交，要求同时满足：

1. 能查到关联 PR；
2. 该 PR 已合并（`merged_at` 非空）；
3. PR 的 base 就是本集成分支；
4. **合并那一刻**，该 PR HEAD 的必需检查全部存在且全绿。

前三条对应「手工直推 / 平台外提交 / 从别的分支误合」，第四条对应「有 PR 但没等检查」。

### 3.1 时间口径是唯一的坑

第 4 条一定要按 `merged_at` 截断：平台会把 PR 关闭后触发的 run（`pull_request: closed`、分支删除前后的残留）也挂到同一个 head sha 上。用「同名检查取最新一次」的常规口径去判历史，会得到大量假红灯——本框架适配层第一版对最后 10 个提交报了 9 处违规，全部来自合并之后才结束的 run。

正确做法是：只保留 `completed_at <= merged_at` 的 run，再按同名取最新。这条必须进单测，否则半年后会有人「修」掉它。

### 3.2 历史豁免：基线而不是白名单

门生效前的提交必然追溯不上（那时没有这道检查）。两种处理方式：

- 白名单：一份提交 sha 列表，越积越长，最后没人敢删——不推荐；
- 基线：只放一个 sha，审计只覆盖 `基线..分支`。文件不存在/为空视为无基线（用于排查）；基线不是分支祖先（被 rebase 改写）时**硬失败**，不静默降级。

基线的维护成本要正视：它需要随版本前移，最理想是由发布工具在合并成功后自动前移，否则窗口会越拉越长。

## 4. 怎么复用到别的项目

判定逻辑与仓库无关，只有两个输入：提交列表、每个提交的 PR 与检查信息。实现上建议拆成两半：

- **纯函数**：给定 `[{sha, pulls:[{number, merged, mergedAt, baseRef, checkRuns}]}]`，返回违规列表与违规码。可单测、可嵌入任何流水线，不依赖网络。
- **取数层**：平台 API 归一化成上面的形状。GitHub 是 `commits/{sha}/pulls` + `commits/{headSha}/check-runs`；GitLab / Gitea / 自建服务照同样形状适配即可。

违规码建议固定成封闭集合（`no-pr` / `pr-not-merged` / `wrong-base` / `checks-not-green`），让报告可被机器消费，也让新增绕过形态必须显式加码。

流水线接线要点：

- 只在 push 到集成分支时跑（PR 上的提交还没合并，审计没有意义）；
- 权限只读：`contents: read` + `checks: read` + `pull-requests: read`；
- 报告里带上「处置建议」——发现违规后先跑事件链校验与台账校验，再补记录，而不是先怀疑检查。

## 5. 参考实现

`mofang-nestjs` 适配层（`framework-evolution` 线，AF-991 / AF-992）是可工作的参考：

- 事前：`scripts/orchestration/branch-protection.mjs` 的 `INTEGRATE_REQUIRED_CONTEXTS`，由 `pr-release merge` 强制；
- 事后：`scripts/orchestration/bypass-audit.mjs`，接入 `.github/workflows/ledger.yml` 的 push 事件；
- 基线：`docs/team/agent-orchestration/bypass-audit-baseline.txt`。

该实现刻意不硬编码仓库与清单：仓库由远端推断，必需检查直接复用同一常量，判定函数是导出纯函数。

## 6. 什么情况下可以不要第二层

只有一种：服务端 required checks 真的可用（付费计划、企业版、或平台原生支持）。判断标准不是「文档写了」而是「API 返回成功」。拿不到成功返回，就老老实实按本文两层走，并在能力声明的 `gateAssurance` 里如实体现在 `remoteProtection.status = unavailable`、`localFallback` 非空。