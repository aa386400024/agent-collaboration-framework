---
taskId: "<任务标识，与任务单 / 状态索引 / 提交信息完全一致>"
contextId: "<归组标识>"
receiptRef: "<机读回执路径；本体结构见 templates/receipt.template.json 与 schemas/receipt.schema.json>"
deliveryRecordRef: "<本文件路径>"
---

# 交付记录 · <任务标题>

> 分工定案：**交付记录 = 人读正文（本文件）；回执 = 同一次交付的机读摘要（receiptRef 指向的 JSON）**。
> 两者同一 `taskId`、两个文件、指针互引。七组字段一个都不能少；任一字段留"待执行"占位即视为回执不成立。
> 字段口径见 `docs/receipt-contract.md`，核对口径见 `docs/acceptance.md`。

---

## 0. 任务标识（审计链入口）

| 字段 | 值 |
| --- | --- |
| `taskId` | <与任务单、状态索引、提交信息完全一致> |
| `contextId` | <归组标识> |
| `type` | <任务类型> |
| `baselineRef` | <开工基线锚点> |
| `dependsOn` | <上游任务标识> |
| `policyRefs` | <被引用的策略锚点> |

## 1. 落地

| 类别 | 路径 | 用途 / 说明 |
| --- | --- | --- |
| 新增 | <路径> | <说明> |
| 修改 | <路径> | <说明> |
| 删除 | <路径> | <说明；须附不再被引用的核对方式> |

- `artifactRefs`：任务单 `<路径>` / 交付记录 本文件 / 回执 `<receiptRef>` / 其他 `<路径>`

## 2. 证据

| 闸门 | 实际命令 | 退出码 | 错误 | 警告 | 用例 / 文件数 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| <门禁 1> | <命令> | <码> | <数> | <数> | <数> | <机器状态 / 墙钟> |

- `reproNotes`：<关键路径如何复现；失败项定性；既有债基线与本次新增改动分开记录>

## 3. 范围

| 核对项 | 结果 | 说明 |
| --- | --- | --- |
| `scopeCheck` | <in-scope / deviated> | <改动是否全部落在授权切片内> |
| `parallelArtifactsExcluded` | <true / false> | <并行产物是否已排除> |
| `noOutscopeRefactor` | <true / false> | <是否无相邻重构> |

## 4. 契约

| 核对项 | 结果 | 说明 |
| --- | --- | --- |
| `contractChecks` | <pass / fail / not-applicable> | <契约逐条比对结果> |
| `fieldAlignment` | <aligned / misaligned> | <共享字段对齐情况；真相源唯一> |

## 5. 遗留

- `backlogItems`：<既有技术债登记项：标识 / 影响面 / 排期>
- `openQuestions`：<未决问题与依赖外部输入的点>
- `manualReviewList`：<建议人工复核清单>

## 6. 偏差

| 任务单写法 | 现实情况 | 实际处理 | 理由 |
| --- | --- | --- | --- |
| <任务单怎么写> | <核实后的真实情况> | <改法> | <为什么选这个方案> |

无偏差时 `deviationTable: []` 且 `deviationAbsent: true`——禁止留空。

## 7. 结论

| 字段 | 内容 |
| --- | --- |
| `finalStatus` | <completed / failed / rejected / canceled> |
| `reviewVerdict` | <passed / conditional-pass / rejected / null> |
| `verdictRationale` | <五类核对各条结果摘要；打回时写明原因与待补动作> |
| `failureReasonCode` | <非 completed 时必填，取值见 contract-enums.failureReasonCodes> |
| `cancellationReason` | <canceled 时必填：谁取消、依据是什么> |

---

## 交付前自查

- [ ] 七组字段全部填写，无"待执行"占位；
- [ ] `taskId`、`contextId`、`baselineRef` 与任务单、状态索引三方一致；
- [ ] `receiptRef` 指向的机读回执已生成，且同 `taskId`；
- [ ] 工件指针路径真实存在；
- [ ] 门禁数字与现场可复现结果一致；
- [ ] 遗留项已登记，本次未就地清理；
- [ ] 无偏差已显式写 `deviationAbsent: true`；
- [ ] 状态迁移已写入事件日志，索引已重建；
- [ ] `python conformance/run.py` 全绿。
