---
taskId: <任务标识>
contextId: <归组标识>
type: <任务类型>
baselineRef: <版本锚点>
dependsOn: []
policyRefs: []
finalStatus: <completed / failed / rejected>
reviewVerdict: <passed / conditional-pass / rejected>
---

# 交付记录 · <任务标题>

> 骨架模板：七组字段一个都不能少。字段口径见 docs/receipt-contract.md，核对口径见 docs/acceptance.md。
> 交付前自查见本文件末尾；任一字段留"待执行"占位即视为回执不成立。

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
| `finalStatus` | <completed / failed / rejected> |
| `reviewVerdict` | <passed / conditional-pass / rejected> |

## 1. 落地

| 类别 | 路径 | 用途 / 说明 |
| --- | --- | --- |
| 新增 | <路径> | <说明> |
| 修改 | <路径> | <说明> |
| 删除 | <路径> | <说明> |

- `changedFiles`：<实际改动清单，按新增 / 修改 / 删除分列>
- `artifactRefs`：
  - 任务单：<路径>
  - 交付记录：本文件
  - 回执原文：<路径>
  - 其他规格 / 报告：<路径>

## 2. 证据

| 闸门 | 实际命令 | 退出码 | 错误 | 警告 | 用例 / 文件数 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| <门禁 1> | <命令> | <码> | <数> | <数> | <数> | <机器状态 / 墙钟> |
| <门禁 2> | <命令> | <码> | <数> | <数> | <数> | <备注> |

- `gateResults`：<逐条门禁结果，含命令、退出码、错误 / 警告、计数>
- `reproNotes`：<关键路径如何复现；失败项定性；既有债基线与本次新增改动分开记录>

## 3. 范围

| 核对项 | 结果 | 说明 |
| --- | --- | --- |
| `scopeCheck` | <在 / 偏离> | <改动是否全部落在授权切片内> |
| `parallelArtifactsExcluded` | <是 / 否> | <并行产物是否已排除> |
| `noOutscopeRefactor` | <是 / 否> | <是否无相邻重构> |

## 4. 契约

| 核对项 | 结果 | 说明 |
| --- | --- | --- |
| `contractChecks` | <结果> | <契约逐条比对结果> |
| `schemaVersion` | <版本> | <本次遵循的契约版本> |
| `fieldAlignment` | <结果> | <共享字段对齐情况；真相源唯一> |

## 5. 遗留

- `backlogItems`：<既有技术债登记项：标识 / 影响面 / 排期>
- `openQuestions`：<未决问题与依赖外部输入的点>
- `manualReviewList`：<建议人工复核清单>

## 6. 偏差

| 任务单写法 | 现实情况 | 实际处理 | 理由 |
| --- | --- | --- | --- |
| <任务单怎么写> | <核实后的真实情况> | <改法> | <为什么选这个方案> |

- `deviationTable`：<与任务单的出入说明；无偏差填"无">

## 7. 结论

| 字段 | 内容 |
| --- | --- |
| `finalStatus` | <completed / failed / rejected> |
| `reviewVerdict` | <passed / conditional-pass / rejected> |
| `verdictRationale` | <五类核对各条结果摘要；打回时写明原因与待补动作> |

---

## 交付前自查

- [ ] 七组字段全部填写，无"待执行"占位；
- [ ] 任务标识、归组标识、基线锚点与任务单、状态索引一致；
- [ ] 工件指针路径真实存在；
- [ ] 门禁数字与现场可复现结果一致；
- [ ] 遗留项已登记，本次未就地清理；
- [ ] 偏差表已填（无偏差填"无"）；
- [ ] 状态索引已更新且迁移历史已追加；
- [ ] 提交信息草稿关联任务标识（对外发布由人决定）。
