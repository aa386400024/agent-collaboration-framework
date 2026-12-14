# 适配层清单与合规校验（v2.3.0）

## 0. 要解决的问题

框架仓的校验器只能校验框架自己的 fixtures：契约面自洽、正反例齐备，全部通过。但它看不到接入项目的真实数据——真实事件日志里 610 条验收事件没有结论、真实回执缺组、真实任务单把 `scope` 写成通配符却声明 `prefix`，这些都发生在框架仓之外。

结果是一种很舒服也很危险的错觉：**"框架全绿"被读成"落地没问题"**。

本机实测的反差就是例子：框架 565 项全绿的同一天，接入仓有 61 次驳回与 549 次验收事件的 `payload.verdict` 全为空，事后算不出失败原因分布；而这件事没有任何一个闸门会报。

`adapter-manifest` 与 `conformance/adapter` 就是补这个缺口的两个部件：一个把"接入项目如何落地"变成可机读声明，一个拿这份声明去校验真实数据。

## 1. 清单：唯一可机检的落地声明

清单是一份 JSON（形状见 `examples/example-adapter-manifest.json`），契约见 `schemas/adapter-manifest.schema.json`。必填九组：

| 组 | 关键字段 | 说明 |
| --- | --- | --- |
| 身份 | `projectId`、`schemaVersion` | 同一仓库内唯一 |
| 版本区间 | `frameworkVersionRange` | 形如 `>=2.2.0 <3.0.0`；仓库必须落在区间内，否则升级后清单没回填会被 A2 拦下 |
| 契约副本 | `vendoredContracts` | 采用 vendoring 时指向副本目录，必须与框架 tag 一一对应 |
| 目录映射 | `directories.taskSheets` / `deliveryRecords` / `receipts` / `stateIndex` / `stateJournal` / `artifacts` | 合规入口按这些根目录找事实；任务单默认只认 `task-sheet*.md`，可用可选字段 `taskSheetGlob` 覆盖（2.2.1 起） |
| 状态面 | `statePlane.journal` / `index` / `writer` / `lock` / `rebuildCommand` | `multi-writer` 必须声明锁与重建命令，否则无法证明可重建 |
| 校验入口 | `conformance.command` / `ciHook` / `unknownEnumPolicy` | `strict` 遇未知枚举即失败；`tolerant` 按未识别处理并告警 |
| 工具与角色 | `tools[].category` / `allowedRoles` / `sideEffect` | 未列出的类别视为不可用 |
| 门禁 | `gates[].command` / `check` / `threshold` | 项目级门禁矩阵 |
| 能力支持度 | `capabilities.*` = `supported` / `partial` / `unsupported` | **未声明按 unsupported 处理**：口头支持不算支持 |

另有两组可选但强烈建议：

- `policies[]`：启用的策略包（`packId` / `path` / `severity`），见 `docs/policy-packs.md`。
- `legacyTolerance`：历史债务容忍边界（见 §3）。

## 2. 合规入口：校验真实数据

```bash
python -m conformance.adapter.run_adapter --manifest <适配层清单路径> --root <接入仓根>
python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --since 2026-12-01
python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --report-only
python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --level must \
  --report-json r.json --report-junit r.xml --report-html r.html
```

### 2.1 判级：must 阻断、should 建议

A 码不是平铺的一堆错误，每条都有级别，登记在 `conformance/guard-registry.json` 的 V15 `levels` 里：

| 级别 | 含义 | 默认行为 |
| --- | --- | --- |
| `must` | 不做就不算接入（A1–A6、A8、A9、A10） | `--level must`（默认）下阻断合并 |
| `should` | 该做但可解释（A7 策略断言） | 单列为「建议」，不阻断；`--level all` 下才阻断 |

分级的理由：策略包是接入方自己写的项目级断言，它红不代表框架契约没落地，可能只是阈值还没谈拢。把「没谈拢」和「没接入」分成两级，报告才有可操作性。

A9 / A10 定 `must` 而不是 `should`，是因为它们的字段是**可选声明**：不写只留 warn，写了就得自洽。级别只在「已经声明」之后起作用，所以不会有存量仓被一次性判死的问题——这和 2.6.1 把词表收紧却不留迁移窗口是两件事。

### 2.2 报告三件套

| 输出 | 用途 |
| --- | --- |
| `--report-json` | 机读：`blocking` / `advisory` / `manualChecks` / 退出码。CI 归档、趋势对比、回传都读这一份 |
| `--report-junit` | 让 CI 界面直接显示结论，不必自建解析 |
| `--report-html` | 人读：结论在上、逐条证据在中、人工核验项在最后 |

三份都从**同一次运行**生成，避免「报告说绿、退出码是红」。

### 2.3 人工核验项（M1–M4）

全自动化通过 ≠ 完全合规。报告固定单列四项：远端分支保护是否真开启（M1）、门禁失败是否真阻止合并（M2）、策略阈值是否仍与业务口径一致（M3）、`legacyTolerance` 是否只盖历史（M4）。这四项机器判不了，列出来比假装判过更诚实。

### 2.4 A8：门禁挂载取证

接入 Agent 最容易交付的一句话是「已挂 CI」。A8 把它变成文件判据：清单声明 `conformance.ci.workflowPath` → 文件存在 → 文件里真的调用了校验命令 → 没有 `continue-on-error: true` / `|| true` 这类吞失败的写法。四步任一不成立即 must 级 error。

这不是苛求：一次性接入 ≠ 运行时合规（N3）。接入是启动时的指令，闸门是持续约束，二者不能互相替代。

它做十件事：

| 阶段 | 校验 | 典型失败 |
| --- | --- | --- |
| A1 | 清单本身是否满足 `adapter-manifest` | 缺 `statePlane`、版本区间写成 `2.2.0` |
| A2 | 框架版本是否落在清单声明区间内 | 框架已到 2.2.0，清单仍写 `<2.2.0` |
| A3 | 事件日志：`eventSeq` 严格递增唯一、每条满足 `state-event`、`verified` / `rejected` 携带 `verdict` | 结论为空、驳回无 `failureReasonCode` |
| A4 | 状态索引满足契约、`tasks` 与 `archivedTasks` 不相交 | 同一 taskId 两处都在 |
| A5 | 任务单满足契约；INV-24 / INV-25 / INV-26 / INV-28 | 追加无理由、重签发未声明范围、`prefix` 写通配符 |
| A6 | 回执必备六组存在；`passed` 但 `scopeCheck` 越界 | 缺 `backlogItems`、越界判通过 |
| A7 | 策略包形状合法、逐条求值、豁免登记可核（引用必须存在、必须到期、过期按原级别阻断），僵尸规则给 warn | 缺迁移双登记点、R2 没挂契约校验门禁、豁免已过期、规则从未匹配到任何任务单 |
| A9 | 角色绑定自洽（2.8.0 起）：同一角色不得两个执行方；executor 与 reviewer 同一方必须显式 `separationOfDuty: waived` 且 waiver 有 `reason` + `approvedBy` | executor 与 reviewer 都写成 `solo-dev` 却没有 waiver |
| A10 | 规则锚点可达（2.8.0 起）：锚点文件存在、锚点原文逐字出现 | 文档改写后锚点悬空、锚点写的是 `§3` 这类会漂移的编号 |

范围覆盖判断按任务单声明的 `scope.match` 语义做**静态前缀**比较，不展开到具体文件：逐文件展开是适配层守卫的职责，框架只回答"这条范围是否覆盖了那个区域"。口径保守，宁可漏报也不误报。

## 3. 历史债务：一次划定，逐批清偿

收紧必填会让既有事件集体违规。处理方式不是"新规则不管旧数据"，也不是"永远豁免"，而是：

- 适配层在清单里声明 `legacyTolerance.verdictBefore`（`eventSeq` 上界）、`taskSheetBefore` / `receiptBefore`（时间上界）；
- 基准**之前**的同类问题计入"历史容忍"并单独打印条数；基准**之后**一律 error；
- 基准只能上调一次、不得反复外推；每次上调必须在 `note` 里写清偿计划。

这样"610 条结论为空"会变成一个可见、可追踪、会下降的数字，而不是一个谁都不提的黑洞。

2.2.1 起，切点之前任务单的 **schema 违规**也一并按历史债跳过（此前先做 schema 校验再判切点，结果历史单据仍被逐张判红）；切点之后照旧一律 error。裸日期（`2026-11-15`）按 UTC 解释，只用于和切点比较先后，不参与业务计时。

## 4. 采纳建议

1. 先只跑 `--report-only`，把当前 error 与历史债务数量记进交付记录；
2. 按 A1 → A3 → A5 → A6 → A9 → A10 → A7 的顺序收敛（清单形状最便宜，策略断言最贵；A9 / A10 在两个真实角色和几处锚点上就能填完）；
3. 把 `capabilities` 写成诚实值：`unsupported` 不是丢人，假装 `supported` 才是；
4. 挂进 CI 时只用 `--since <上次合并点>`，别让历史债务每天刷屏；同时在清单里补 `conformance.ci`，让 A8 能证明「真的挂了」而不是「说了挂了」。

> 命名与切点这两件事，第一次接真实仓库就会被教育。首个接入仓（一家私有业务仓，818 张任务单 / 3,931 条事件）跑出 522 个 error，其中 513 个是校验器自己的误判——这也解释了 2.2.1 为何只修工具、不动契约。项目名与路径属适配层取值，不在本仓登记。