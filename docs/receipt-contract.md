# 回执 / 交付记录契约

> 规范层 · 七组字段、审计链、交付前自查清单
> 机读契约：`schemas/receipt.schema.json`（机读回执）｜`templates/receipt.template.json`（回执骨架）｜`templates/receipt.template.md`（交付记录骨架）
> 相关：`docs/task-contract.md`｜`docs/state-machine.md`｜`docs/acceptance.md`

---

## 0. 分工定案：交付记录与回执（v2.0.0）

| 文件 | 性质 | 内容 | 谁读 |
| --- | --- | --- | --- |
| 交付记录（`*.delivery.md`） | **人读正文** | 七组表格、证据表格、偏差说明、结论依据 | 人、reviewer |
| 回执（`*.receipt.json`） | **机读摘要** | 同一事实的字段化摘要，供校验与索引 | `conformance`、仪表盘、审计 |

- 同一 `taskId`、**两份文件**、指针互引：交付记录头部写 `receiptRef`，回执 `artifactRefs.deliveryRecord` 指回交付记录。
- 回执不再是"Markdown 里的表格"——那是 v1.4.0 的根本缺陷：表格无法被机器校验，也无从拦截占位。
- 两份文件必须对应同一次交付；任一份缺失或字段冲突即视为回执不成立。

---

## 1. 七组字段总览

回执是执行方交回的唯一正式机读产物。**七组字段一个都不能少**，缺项即视为回执不成立，验收不得据此判通过。字段的全量定义以 `schemas/receipt.schema.json` 为准，下表是口径清单。

| 组 | 字段 | 含义 |
| --- | --- | --- |
| 头部 | `contractRef` | 本回执遵循的契约引用（`urn:...:receipt:X.Y.Z`）；单一版本语义 |
| 头部 | `taskId` / `contextId` / `type` / `baselineRef` / `dependsOn` / `policyRefs` | 任务单标识原样带入，构成审计链入口 |
| 落地 | `changedFiles` | 实际改动清单（新增 / 修改 / 删除）；删除项附 `deletionChecks` |
| 落地 | `artifactRefs` | 工件指针（`taskSheet` / `deliveryRecord` / `reply` / `others`），不复制正文 |
| 证据 | `gateResults` | 门禁结果：命令、退出码、错误数、警告数、用例 / 文件计数、备注 |
| 证据 | `reproNotes` | 复现说明与失败项定性 |
| 范围 | `scopeCheck` | `in-scope` / `deviated` |
| 范围 | `parallelArtifactsExcluded` | 并行产物已排除（布尔显式） |
| 范围 | `noOutscopeRefactor` | 无相邻重构（布尔显式） |
| 契约 | `contractChecks` | 契约逐条比对结果（`pass` / `fail` / `not-applicable`） |
| 契约 | `fieldAlignment` | `aligned` / `misaligned`；共享字段对齐情况 |
| 遗留 | `backlogItems` / `openQuestions` / `manualReviewList` | 既有债、未决问题、人工复核 |
| 偏差 | `deviationTable` / `deviationAbsent` | 与任务单的出入说明；无偏差时 `deviationTable: []` + `deviationAbsent: true` |
| 结论 | `finalStatus` | 四个终态之一：`completed` / `failed` / `rejected` / `canceled` |
| 结论 | `reviewVerdict` | 三级结论：`passed` / `conditional-pass` / `rejected`（未验收为 `null`） |
| 结论 | `verdictRationale` / `failureReasonCode` / `cancellationReason` | 结论依据；非通过原因码；取消原因 |
| 溯源 | `modelIdentityRef` | 产出方模型身份引用（`MI-*`）；R2 且 `completed` 时必填且必须可解析（INV-30，见 `docs/model-identity.md`） |

> 字段名以本表与 schema 为准，模板占位与本表**逐字同名**，不允许另起别名。`schemaVersion` 字段已弃用，保留仅作兼容，不得替代 `contractRef`。

---

## 2. 头部：任务标识

回执头部携带与任务单一致的标识字段，构成审计链入口：

| 字段 | 要求 |
| --- | --- |
| `taskId` | 与任务单、状态索引、提交信息完全一致 |
| `contextId` | 同主题归组标识；返修任务沿用 |
| `type` | 与任务单一致 |
| `baselineRef` | 开工基线锚点 |
| `dependsOn` | 上游任务标识 |
| `policyRefs` | 被引用的策略锚点 |
| `finalStatus` | 终态：`completed` / `failed` / `rejected` / `canceled`（取消了就必须写 `cancellationReason`） |
| `reviewVerdict` | 三级结论：`passed` / `conditional-pass` / `rejected` |

> 标识不一致本身就是验收问题：`taskId` 必须贯穿任务单、回执、状态索引、提交信息与台账。

---

## 3. 逐组细则

### 3.1 落地

- `changedFiles`：按新增 / 修改 / 删除分列，路径写实际落点；删除项要注明"不再被引用"的核对方式。
- `artifactRefs`：只写指针（任务单、交付记录、回执原文、其他规格与报告），**不复制正文**；交付记录本身用自指或显式路径标明。
- `changedFiles.deletionChecks`：每个删除项都要写"不再被引用"的核对方式（检索命令或等价手段）；没核对过的删除不得进入清单。
- `changedFiles.commits`（**可选扩展字段**）：本次交付对应的提交 SHA 列表（7–40 位小写十六进制）。声明后，文件域残留校验改按**提交事实**比对，不再拿工作树套单个任务——同一批次多任务并行时，别人的未提交改动不得算到本单头上。不声明则退回工作树比对；声明了却解析不到提交即视为无证据，不得冒充通过。
- 临时产物、构建缓存、本地配置、锁文件一律不得进入清单。

### 3.2 证据

- `gateResults`：每条门禁一行，字段为 `command` / `exitCode` / `errors` / `warnings` / `specFiles` / `machine` / `wallClock` / `note`；不适用项显式写 `null`。
- `reproNotes`：关键路径如何复现；失败项必须定性（确定性缺陷 / 偶发波动）；既有债基线与本次新增改动**分开记录**。
- 数字必须能由命令重新跑出来复现，**不留"待执行"占位**；命令含 `<...>` 占位即 INV-12 违规。

### 3.3 范围

- `scopeCheck`：`in-scope` / `deviated`。
- `parallelArtifactsExcluded`：布尔值。其他执行者或脚本的产物未混入本次变更集时显式写 `true`。
- `noOutscopeRefactor`：布尔值。未顺手重构相邻旧文件、未扩任务范围时显式写 `true`。
- 三条合起来构成 INV-13：任一条不成立，`reviewVerdict` 不得为 `passed`。

### 3.4 契约

- `contractChecks`：契约条目逐条比对结果，每条 `item` + `result`（`pass` / `fail` / `not-applicable`）+ `note`。
- `schemaVersion`：**已弃用**（v2 起改用 `contractRef`）。保留字段仅为向前兼容；填写时不得替代 `contractRef`。
- `fieldAlignment`：`aligned` / `misaligned`；`misaligned` 必须写明差异字段与真相源。真相源唯一，消费端不复算口径。

### 3.5 遗留

- `backlogItems`：既有技术债登记项（标识 / 影响面 / 排期），本次不就地清理。
- `openQuestions`：未决问题与依赖外部输入的点。
- `manualReviewList`：建议人工复核清单。

### 3.6 偏差

- `deviationTable`：四列 —— 任务单写法 / 现实情况 / 实际处理 / 理由。
- 发现任务单与现实不符时：**先取证核实真实链路**，选合理方案，再在本表写明；不默默改、不降级质量。
- 无偏差：`deviationTable: []` **且** `deviationAbsent: true`；只留空数组不留布尔视为未确认（INV-14 家族口径）。

### 3.7 结论

- `finalStatus`：四个终态之一。
- `reviewVerdict`：`passed`（五类全清）/ `conditional-pass`（主体合格、遗留已登记且不阻塞）/ `rejected`（落地缺口 / 证据不实 / 越界 / 契约未对齐）；未经验收的 `failed` 任务允许为 `null`。
- `verdictRationale`：五类核对各条结果摘要；打回时写明原因与待补动作。
- `failureReasonCode`：`finalStatus` 为 `failed` / `rejected` 时必填，取值见 `contract-enums.failureReasonCodes`（11 个）。
- `cancellationReason`：`finalStatus` 为 `canceled` 时必填，写明谁取消、依据是什么。

---

## 4. 审计链

同一个 `taskId` 必须贯穿以下位置，保证结论可回溯：

1. 任务单头部；
2. 交付记录标题与正文；
3. 回执文件（`receiptRef` / `artifactRefs.deliveryRecord` 互引）；
4. 状态索引的 `tasks[]` 与 `history[]`（由事件日志投影）；
5. 事件日志的 `taskId` 与 `idempotencyKey`；
6. 版本控制提交信息；
7. 台账 / 阶段清单的更新记录行。

> 任一环节缺失即视为审计链断裂，验收应记入 `contractChecks` 的不通过项。

### 4.1 回执冻结与不可变

- **先冻结后验收**：机读回执必须随实现提交进入任务记录包（按内容哈希寻址），验收只接受已冻结副本；不得在验收/归档阶段补写记录包。
- **原地改写禁止**：同一 `receiptId` 的内容变化只能生成带 `<sha8>` 后缀的新副本，保留原文件；manifest 的 `sha256` 指向提交时内容。
- **归档只写状态面**：任务归档只追加事件与索引投影，不回写任务单、manifest 或已提交回执。记录包状态以索引与事件为准。

---

## 5. 交付前自查清单

- [ ] 七组字段全部填写，无"待执行"占位；
- [ ] `contractRef` 已写，`taskId` / `contextId` / `baselineRef` 与任务单、状态索引三方一致；
- [ ] `receiptRef` 指向的机读回执已生成，且与交付记录同 `taskId`；
- [ ] `artifactRefs` 中的路径真实存在；
- [ ] `gateResults` 的数字与现场可复现结果一致；
- [ ] `backlogItems` 已登记，本次未就地清理；
- [ ] 无偏差已显式写 `deviationAbsent: true`；
- [ ] 状态迁移已写入事件日志，索引已重建（`python conformance/rebuild_index.py`）；
- [ ] 提交信息草稿关联 `taskId`（对外发布由人决定）；
- [ ] `python conformance/run.py` 全绿。
