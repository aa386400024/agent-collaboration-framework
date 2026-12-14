# 状态机

> 规范层 · 状态枚举、迁移路径、有效迁移约束、状态规则、协议映射注释
> 机读契约：`schemas/task-state-index.schema.json`（`status` 枚举与 `history` 记录）、`schemas/state-event.schema.json`（唯一写入面）
> 迁移表真相源：`schemas/contract-enums.json` 的 `transitions`；本文 §4.1 与它必须逐条一致，由 `conformance/run.py` 的 V14 与 INV-05 双重校验
> 相关：`docs/task-contract.md`｜`docs/reliability.md`｜`docs/human-in-the-loop.md`

---

## 1. 状态枚举

| 状态 | 类别 | 含义 | 典型进入原因 |
| --- | --- | --- | --- |
| `backlog` | 编排前置 | 待办，契约未补齐 | 目标登记 |
| `ready` | 编排前置 | 契约齐全、基线明确、依赖满足 | 契约补齐 / 上游完成 |
| `submitted` | 活跃 | 已提交给执行方并确认 | 派发 / 执行方回执 |
| `working` | 活跃 | 执行中 | 执行方开工 |
| `input-required` | 中断 | 需要补充输入或决策 | 缺信息 / 缺授权 / 缺裁决 |
| `completed` | 终态 | 验收通过（含附条件通过，遗留已登记） | 验收通过 |
| `failed` | 终态 | 错误结束，附原因 | 不可恢复错误 / 超时 |
| `canceled` | 终态 | 完成前取消，释放资源 | 人工取消 / 需求作废 |
| `rejected` | 终态 | 验收打回，附原因 | 验收不通过 |
| `auth-required` | 冻结预留 | 需要认证 / 授权（v2 冻结） | 当前形态禁止进入；需要授权一律走 `input-required` |

> **跨标准歧义警告**：A2A 协议里同名态 `auth-required` 是**活态**——它是需要客户端动作的中断态，合法后继是 `auth-required → working`（客户端拿到授权后恢复）。本仓恰好相反：冻结、禁止进入、出边为空。两边都叫这个名字，语义相反。**做 A2A 桥接时必须把 `auth-required` 映射为本仓的 `input-required`**，不能按同名直通——否则对方的"等客户端授权"会在本仓被当成"非法迁移"，而本仓的"缺授权"到对方那边又会被当成"可恢复态"继续推进。
>
> `auth-required` 为**冻结预留枚举值**：v2 起禁止进入（`contract-enums.frozenStatuses` 收录，`transitions['auth-required']` 为空数组）。保留是为了将来接入需要认证的外部代理时不必改契约；在此之前，任何"缺授权"都必须进入 `input-required` 并按 `schemas/escalation.schema.json` 提交升级消息。

---

## 2. 与标准协议状态值的映射

| 本框架状态 | 标准大写状态值 |
| --- | --- |
| `submitted` | `SUBMITTED` |
| `working` | `WORKING` |
| `input-required` | `INPUT_REQUIRED` |
| `auth-required` | `AUTH_REQUIRED`（预留） |
| `completed` | `COMPLETED` |
| `failed` | `FAILED` |
| `canceled` | `CANCELED` |
| `rejected` | `REJECTED` |
| `backlog` / `ready` | 无对应 —— 本框架额外增加的**编排前置**态 |

**映射原则**：本框架取标准状态集合的**子集**并增加两个编排前置态；一旦进入标准终态，其语义与标准协议一致。映射的唯一真相源是 `schemas/contract-enums.json` 的 `statusMap`：`backlog` / `ready` 映射为 `null`，**不得**为它们虚构 `DRAFT` / `QUEUED` 等协议值；schema 的 `status` 枚举处带有本映射的注释。

---

## 3. 状态分类

| 类别 | 状态 | 约束 |
| --- | --- | --- |
| 编排前置 | `backlog`、`ready` | 可在两者间来回；`ready` 必须满足"契约齐全 + 基线明确 + 依赖满足" |
| 活跃 | `submitted`、`working` | 活跃之间可往返 |
| 中断 | `input-required` | 解除后回到 `working` |
| 终态 | `completed`、`failed`、`canceled`、`rejected` | **不可变**，不得回到活跃态 |

---

## 4. 迁移路径

```text
backlog ──► ready ──► submitted ──► working ──► submitted(回执) ──► completed
                ▲            │           │                          │
                │            └──► input-required ──► working         ├─ rejected
                │            │                                        └─ failed
                └────────────┴──────────────────────────────── canceled
```

### 4.1 有效迁移表

| 原状态 | 可迁移到 |
| --- | --- |
| `backlog` | `ready`、`canceled` |
| `ready` | `submitted`、`backlog`、`canceled` |
| `submitted` | `working`、`ready`（释放）、`completed`（验收通过）、`rejected`（验收打回）、`canceled`、`failed`、`input-required` |
| `working` | `submitted`（回执）、`ready`（租约释放）、`input-required`、`failed`、`canceled` |
| `input-required` | `working`、`ready`、`failed`、`canceled` |
| `completed` / `failed` / `canceled` / `rejected` | 无（终态不可变） |

> `rejected` 的后续动作**不是**迁移回 `ready`，而是在同一 `contextId` 下**新开一个任务**。索引中保留被拒任务作为不可变记录，新任务通过 `priorTasks` 指向它。
>
> `submitted → completed` 只能由 reviewer 在五类核对与三级结论完成后触发；执行者不得自行把任务置为 `completed`。
> `working → ready` 只允许在租约超时或执行方失联后的**显式释放**时发生，必须写 `releaseReason`；它不是"退回重做"的捷径。

---

## 5. 状态规则

| # | 规则 | 说明 |
| --- | --- | --- |
| 1 | **终态不可变** | 四个终态不重启；细化与返修在同一 `contextId` 下新开任务 |
| 2 | **有效迁移** | 不允许终态回到活跃态；`input-required` 解除后回到 `working` |
| 3 | **依赖解锁** | `dependsOn` 中全部上游 `completed` 才解锁下游；上游进入其他终态时按规则 13 处理，不得静默阻塞 |
| 4 | **版本锚点** | 任务记录开工基线 `baselineRef`，须为可解析锚点（`<tag>@<commit>` / 40 位 SHA / 适配层等价形式）；优先用任务分支切出点 / merge-base，不得用登记动作后移动的仓库 HEAD 冒充基线；验收核对不得基于过期基线 |
| 5 | **中断可追溯** | `input-required` 必须记录等待项与触发原因 |
| 6 | **迁移留痕** | 每次迁移在状态索引的 `history` 追加一条记录（时间、原状态、新状态、执行者） |
| 7 | **领取留痕** | 领取时写入 `claimedAt` 与领取者；释放时同样留痕。`claimedAt` 不得晚于 `deadline`（INV-06），晚于则租约已失效，不得领取 |
| 8 | **归档只读** | 归档记录只保留任务标识、终态与工件指针 |
| 9 | **终态工件只登记已交付** | 终态任务只登记已交付的工件指针；清单之外的半成品文件不登记为交付工件（见 §5.1） |
| 10 | **单写者与事件驱动** | 状态变化只能通过向事件日志追加一条 `state-event` 发生；索引由日志投影重建，禁止手改（见 §8） |
| 11 | **死信隔离** | 反复失败或达返修上限的任务标记 `deadLetter` 并进入终态；禁止借 `input-required` 长期占位、日后复活 |
| 12 | **中断必有决断材料** | `input-required` 必须同时具备 `waitingOn`、`triggerReason` 与升级消息（至少两个可选方案），否则视为裸中断 |
| 13 | **上游非 `completed` 的解锁策略** | 上游 `failed` / `canceled` → 下游按适配层策略自动 `canceled`（默认）或转人工；上游 `rejected` → 下游不得解锁，须等同一 `contextId` 的返修任务（经 `priorTasks` 关联）`completed` 后再解锁；上游有 `supersededBy` 后继任务时，下游必须按 `dependencyResolutions` 显式转接到后继任务（`basis=superseded`），不得静默阻塞或连带取消 |
| 14 | **归档唯一触发** | 终态 + 回执与交付记录成对 + 保留窗口到期，三条同时满足才可归档；归档后 `tasks[]` 与 `archivedTasks[]` 的 `taskId` 集合不相交 |
| 15 | **范围追加不改状态（v2.2）** | `scope-amended` 事件只允许从 `ready` / `working` 触发且 `from=to`，净效果是不改变状态；它只允许增加范围，删除或改写既有范围必须走重签发。事件必须带 `reason` 与 `payload.amendments`，与任务单 `scope.amendments` 一一对应（INV-24 / INV-28） |
| 16 | **验收结论必须落在事件上（v2.2）** | `verified` 与 `rejected` 事件必须携带 `payload.verdict`（`result` 取 `reviewVerdicts`），`rejected` 另需非空 `failureReasonCode`（INV-27）；结论只写在回执或聊天文本里，状态面就算不出失败原因分布与返修率。该要求由不变量强制且只对 `contract-enums.json` 中 `verdictRequiredSince` 之后的事件生效——schema 层保持 `verdict` 可选，历史日志必须能原样重放；切换前的事件是历史债务，不追溯、不改写 |

### 5.1 终态任务的工件归宿

`canceled` / `failed` / `rejected` 三个终态任务同样受「不可变」约束（见 §6），其工件口径固定如下：

| 项 | 规定 |
| --- | --- |
| 登记范围 | 只登记任务单 `artifacts` 清单内、且已实际交付的工件 |
| 半成品 | 清单之外的半成品文件**不**登记为交付工件，也不写入归档条目 |
| 归档条目 | 只记录终态与已交付工件指针；字段口径见 `docs/task-contract.md` §6.1 |
| 排除责任 | 半成品由编排者在**提交分组前**识别并排除，不得混入交付提交；识别判据见 `docs/reliability.md` §6 |

---

## 6. 任务不可变原则

- 每个任务是**清晰、不可变的工作单元**：进入终态后不重启；
- 需求变化、缺陷返修、跟进拆分，都必须在同一 `contextId` 下**发起新任务**；
- 这样做的收益：状态不混杂；历史结论可回溯；审计链不断；并行调度不会踩到已完结任务。

---

## 7. 与状态索引的对应

| 状态机概念 | 索引字段 |
| --- | --- |
| 当前状态 | `tasks[].status` |
| 领取信息 | `tasks[].claimedAt`、`tasks[].agent` |
| 依赖 | `tasks[].dependsOn` |
| 租约到期点 | `tasks[].deadline` |
| 工件指针 | `tasks[].artifacts.taskSheet` / `artifacts.deliveryRecord` / `artifacts.reply` |
| 验收结论 | `tasks[].verdict.result` / `verdict.rationale` / `verdict.failureReasonCode` |
| 中断等待 | `tasks[].waitingOn` / `tasks[].triggerReason` |
| 死信 | `tasks[].deadLetter` / `tasks[].deadLetterReason` |
| 迁移历史 | `tasks[].history[]`（元素含 `at` / `from` / `to` / `by` / `reason`） |
| 范围追加次数 | `tasks[].scopeAmendmentCount`（须等于任务单 `scope.amendments` 条数，INV-28） |
| 归档 | `archivedTasks[]`（元素含 `taskId` / `status` / `artifacts`，`additionalProperties: false`） |
| 投影来源 | `projection.journalPointer` / `projection.lastEventSeq` / `projection.rebuiltAt` |

---

## 8. 事件溯源与投影（v2.0.0）

状态平面是**事件溯源**的：

| 概念 | 落地位置 | 约束 |
| --- | --- | --- |
| 唯一写面 | `state/journal.jsonl`（JSON Lines，一行一条 `schemas/state-event.schema.json`） | 只追加，不修改、不删除；删除行等于篡改审计 |
| 只读投影 | `state/index.json`（`schemas/task-state-index.schema.json`） | 带 `projection` 块时禁止手改；缺失表示该部署未启用事件溯源 |
| 重建 | `python conformance/rebuild_index.py --journal <日志> --out <索引>` | 同一日志重建必须逐字节一致（`rebuiltAt` 除外），由 INV-15 校验 |
| 幂等 | `eventSeq` / `eventId` / `idempotencyKey` 三重唯一 | 重复投递不产生第二条事件（INV-16） |
| 并发 | 单写者：日志写入必须持锁或用单一写入进程 | 多写者不合并、不重排；冲突时以 `eventSeq` 小者为先并重新投递 |

事件类型 15 种，取值与语义以 `schemas/contract-enums.json` 的 `eventTypes` 为准；`created`、`dead-lettered`、`archived`、`scope-amended` 四类事件的 `from`/`to` 不参与迁移合法性校验（初始化、状态补充与原地追加），其余事件必须命中 `transitions[from]`。`scope-amended` 额外受规则 15 约束（只能从 `ready` / `working` 触发且 `from=to`）。

**重建即验收**：索引是否可信，不看它写了什么，看"删掉它能不能重建出来"。重建不一致一律视为索引被手改，交付不成立。

### 8.1 状态面存储锚点（实现约束）

状态平面不是代码产物。`journal` / `index` / 运行态 / 归档说明**不得只存在于 git 工作树**：适配层必须把它们锚定到工作树外的本机持久目录（例如按仓库路径哈希的 `%LOCALAPPDATA%/<product>/<repo-hash>/`），仓库内文件只能作为镜像或首次种子。

理由：状态平面是单写者的本机事实，而分支检出会把工作树整体回退到旧基线。若状态只跟工作树走，`git switch` 就会让 active 任务消失、归档任务变成 unknown，随后触发重复登记、重复换号与重复重建分支——这是实现违约，不是状态机设计问题。

实现要求：

- CLI / PR 工具启动时先用锚点恢复工作树镜像；命令结束把镜像写回锚点。
- `CI=1` 或显式 state-free 模式禁用锚点，CI 不访问本机状态。
- 任务编号在进入任一终态（completed / rejected / canceled / failed）即写入锚点侧的退役台账，永久不复用；记录目录被清理、分支被删除都不放号。

---

## 9. 任务关系与周期时间投影（v2.1）

### 9.1 取代关系

`supersedes` / `supersededBy` 是**立项时的静态 provenance**，不通过状态迁移事件表达。约束：

- 双向闭合：`A.supersedes` 含 B ⇒ `B.supersededBy=A`；只写一边视为关系不成立（INV-18）。
- 被取代任务必须已处于终态；不能用取代关系把活跃任务“逻辑删除”。
- 取代不是返修：返修用 `priorTasks`，取代用于“旧任务不再交付、由新任务承接其目标或依赖”。
- 索引不需要保存关系副本；适配层按任务单重建关系图，禁止手改索引补关系。

### 9.2 依赖转接

上游进入 `failed` / `canceled` / `rejected` 且存在 `supersededBy` 时，下游必须写 `dependencyResolutions[]`：

```json
{
  "upstreamTaskId": "AF-133",
  "resolvedTo": "AF-176",
  "basis": "superseded",
  "at": "2026-11-20T10:00:00+08:00",
  "reason": "AF-133 已取消，AF-176 承接确定性结构收口"
}
```

`basis=completed` 时可省略 `resolvedTo`；`basis=canceled/manual` 必须写 `reason`。没有转接记录的下游任务不得进入 `ready`。

### 9.3 周期时间

`timing` 是索引里的**派客观测投影**，不是第二份事件日志。六个观测点：

| 观测点 | 来源 | 用途 |
| --- | --- | --- |
| `queuedAt` | 进入 `ready` 的事件时间 | 排队等待 |
| `dispatchedAt` | 派发确认时间 | 派发延迟 |
| `firstProgressAt` | 执行器首次心跳 / 进度 | 执行启动延迟 |
| `receiptAt` | 回执落盘 | 执行总时长 |
| `verifiedAt` | 验收事件 | 评审延迟 |
| `mergedAt` | 合并 / 发布确认 | CI 与合并延迟 |

分段耗时写 `stageDurationsMs`：`queue` / `dispatch` / `execute` / `review` / `ci` / `merge`。适配层必须能回答“这个任务的时间花在哪一段”，否则不得宣称已完成吞吐治理。

