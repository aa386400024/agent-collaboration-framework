# 回执 / 交付记录契约

> 规范层 · 七组字段、审计链、交付前自查清单
> 机读载体：`templates/receipt.template.md`（模板骨架）｜`docs/acceptance.md`（五类核对口径）
> 相关：`docs/task-contract.md`｜`docs/state-machine.md`｜`docs/acceptance.md`

---

## 1. 七组字段总览

回执是执行方交回的唯一正式产物。**七组字段一个都不能少**，缺项即视为回执不成立，验收不得据此判通过。

| 组 | 字段 | 含义 |
| --- | --- | --- |
| 落地 | `changedFiles` | 实际改动清单，区分新增 / 修改 / 删除 |
| 落地 | `artifactRefs` | 工件指针，不复制正文 |
| 证据 | `gateResults` | 门禁结果：命令、退出码、错误数、警告数、用例 / 文件计数 |
| 证据 | `reproNotes` | 复现说明与失败项定性 |
| 范围 | `scopeCheck` | 改动是否全部落在授权切片内 |
| 范围 | `parallelArtifactsExcluded` | 并行产物是否已排除 |
| 范围 | `noOutscopeRefactor` | 是否无相邻重构 |
| 契约 | `contractChecks` | 契约逐条比对结果 |
| 契约 | `schemaVersion` | 本次遵循的契约版本 |
| 契约 | `fieldAlignment` | 共享字段的对齐情况 |
| 遗留 | `backlogItems` | 既有债登记项 |
| 遗留 | `openQuestions` | 未决问题 |
| 遗留 | `manualReviewList` | 建议人工复核清单 |
| 偏差 | `deviationTable` | 与任务单的出入说明 |
| 结论 | `finalStatus` | 任务终态 |
| 结论 | `reviewVerdict` | 验收结论（三级之一） |
| 结论 | `verdictRationale` | 结论依据 |

> **说明**：本节表格是回执字段的**规范清单**，模板骨架中的占位必须与本表**逐字同名**，不允许另起别名。`.md` 全文出现的 `taskId`、`contextId`、`type`、`baselineRef`、`dependsOn`、`policyRefs` 属于任务单标识字段，随任务单原样带入回执头部，见 §2。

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
| `finalStatus` | 终态：`completed` / `failed` / `rejected` |
| `reviewVerdict` | 三级结论：`passed` / `conditional-pass` / `rejected` |

> 标识不一致本身就是验收问题：`taskId` 必须贯穿任务单、回执、状态索引、提交信息与台账。

---

## 3. 逐组细则

### 3.1 落地

- `changedFiles`：按新增 / 修改 / 删除分列，路径写实际落点；删除项要注明"不再被引用"的核对方式。
- `artifactRefs`：只写指针（任务单、交付记录、回执原文、其他规格与报告），**不复制正文**；交付记录本身用自指或显式路径标明。
- 临时产物、构建缓存、本地配置、锁文件一律不得进入清单。

### 3.2 证据

- `gateResults`：每条门禁一行，字段为命令、退出码、错误数、警告数、用例 / 文件计数、备注（机器状态、墙钟）。
- `reproNotes`：关键路径如何复现；失败项必须定性（确定性缺陷 / 偶发波动）；既有债基线与本次新增改动**分开记录**。
- 数字必须能由命令重新跑出来复现，**不留"待执行"占位**。

### 3.3 范围

- `scopeCheck`：改动是否全部落在任务单授权切片内。
- `parallelArtifactsExcluded`：其他执行者或脚本的产物未混入本次变更集。
- `noOutscopeRefactor`：未顺手重构相邻旧文件，未扩任务范围。

### 3.4 契约

- `contractChecks`：契约条目逐条比对结果。
- `schemaVersion`：本次遵循的契约版本号；版本随数据下发。
- `fieldAlignment`：共享字段对齐情况；真相源唯一，消费端不复算口径。

### 3.5 遗留

- `backlogItems`：既有技术债登记项（标识 / 影响面 / 排期），本次不就地清理。
- `openQuestions`：未决问题与依赖外部输入的点。
- `manualReviewList`：建议人工复核清单。

### 3.6 偏差

- `deviationTable`：四列 —— 任务单写法 / 现实情况 / 实际处理 / 理由。
- 发现任务单与现实不符时：**先取证核实真实链路**，选合理方案，再在本表写明；不默默改、不降级质量。
- 无偏差填"无"，不留空。

### 3.7 结论

- `finalStatus`：任务终态。
- `reviewVerdict`：`passed`（五类全清）/ `conditional-pass`（主体合格、遗留已登记且不阻塞）/ `rejected`（落地缺口 / 证据不实 / 越界 / 契约未对齐）。
- `verdictRationale`：五类核对各条结果摘要；打回时写明原因与待补动作。

---

## 4. 审计链

同一个 `taskId` 必须贯穿以下位置，保证结论可回溯：

1. 任务单头部；
2. 交付记录标题与正文；
3. 回执文件；
4. 状态索引的 `tasks[]` 与 `history[]`；
5. 版本控制提交信息；
6. 台账 / 阶段清单的更新记录行。

> 任一环节缺失即视为审计链断裂，验收应记入 `contractChecks` 的不通过项。

---

## 5. 交付前自查清单

- [ ] 七组字段全部填写，无"待执行"占位；
- [ ] `taskId` / `contextId` / `baselineRef` 与任务单、状态索引一致；
- [ ] `artifactRefs` 中的路径真实存在；
- [ ] `gateResults` 的数字与现场可复现结果一致；
- [ ] `backlogItems` 已登记，本次未就地清理；
- [ ] 状态索引已更新且 `history` 已追加迁移记录；
- [ ] `deviationTable` 已填（无偏差填"无"）；
- [ ] 提交信息草稿关联 `taskId`（对外发布由人决定）。
