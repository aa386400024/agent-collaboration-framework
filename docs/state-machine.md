# 状态机

> 规范层 · 状态枚举、迁移路径、有效迁移约束、状态规则、协议映射注释
> 机读契约：`schemas/task-state-index.schema.json`（`status` 枚举与 `history` 记录）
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
| `auth-required` | 预留 | 需要认证 / 授权 | 当前形态不使用，枚举保留 |

> `auth-required` 为**预留枚举值**：本形态不启用，保留是为了将来接入需要认证的外部代理时不必改契约。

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

**映射原则**：本框架取标准状态集合的**子集**并增加两个编排前置态；一旦进入标准终态，其语义与标准协议一致。schema 的 `status` 枚举处带有本映射的注释。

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
| `submitted` | `working`、`ready`（释放）、`canceled`、`failed`、`input-required` |
| `working` | `submitted`（回执）、`input-required`、`failed`、`canceled` |
| `input-required` | `working`、`ready`、`failed`、`canceled` |
| `completed` / `failed` / `canceled` / `rejected` | 无（终态不可变） |

> `rejected` 的后续动作**不是**迁移回 `ready`，而是在同一 `contextId` 下**新开一个任务**。索引中保留被拒任务作为不可变记录，新任务通过 `priorTasks` 指向它。

---

## 5. 状态规则

| # | 规则 | 说明 |
| --- | --- | --- |
| 1 | **终态不可变** | 四个终态不重启；细化与返修在同一 `contextId` 下新开任务 |
| 2 | **有效迁移** | 不允许终态回到活跃态；`input-required` 解除后回到 `working` |
| 3 | **依赖解锁** | `dependsOn` 中全部上游 `completed` 才解锁下游 |
| 4 | **版本锚点** | 任务记录开工基线 `baselineRef`；验收核对不得基于过期基线 |
| 5 | **中断可追溯** | `input-required` 必须记录等待项与触发原因 |
| 6 | **迁移留痕** | 每次迁移在状态索引的 `history` 追加一条记录（时间、原状态、新状态、执行者） |
| 7 | **领取留痕** | 领取时写入 `claimedAt` 与领取者；释放时同样留痕 |
| 8 | **归档只读** | 归档记录只保留任务标识、终态与工件指针 |
| 9 | **终态工件只登记已交付** | 终态任务只登记已交付的工件指针；清单之外的半成品文件不登记为交付工件（见 §5.1） |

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
| 验收结论 | `tasks[].verdict.result` / `verdict.rationale` |
| 迁移历史 | `tasks[].history[]`（元素含 `at` / `from` / `to` / `by`） |
| 归档 | `archivedTasks[]`（元素含 `taskId` / `status` / `artifacts`） |
