---
handoverKind: review
contractRef: "urn:agent-collaboration-framework:schema:review-handover:1.2.0"
reviewId: "<意见交接件唯一标识>"
taskId: "<XX-000>"
contextId: "<归组标识>"
proposal: "<主张的做法与理由；一段话概述>"
risks:
  - "<识别到的风险或边界隐患 1>"
alternatives:
  - "<可行备选 1 及其取舍>"
disputes:
  - "<需要裁决的分歧点 1>"
recommendation: "<提交方建议的处置结论>"
createdBy: "<意见提交方标识>"
createdAt: "2026-01-01T09:00:00+08:00"
resolution: null
producedBy: "<来源方标识>"
producedAt: "2026-01-01T09:00:00+08:00"
note: null
---

# <被评议任务标识与意见主题一句话说明>

> 单载体原则：frontmatter 是意见交接件的机读本体，字段口径见 `docs/roles.md` §2.6，机读契约见 `schemas/review-handover.schema.json`。
> 本交接件承载方案意见与裁决，不替代验收三级结论（`docs/acceptance.md`）。

---

## 1. 建议方案（proposal）

## 2. 风险（risks）

## 3. 备选方案（alternatives）

## 4. 争议点（disputes）

## 5. 建议结论（recommendation）

## 6. 裁决（resolution）

未裁决时保持 `resolution: null`；已裁决时改为对象并写 `decision`、`rationale`、`resolvedBy`、`resolvedAt`。
裁决只回答"采纳 / 修改后采纳 / 不采纳"，不在这里给验收结论。

---

## 附：意见交接件自检

- [ ] 必填字段齐全：`reviewId`、`taskId`、`contextId`、`proposal`、`risks`、`alternatives`、`disputes`、`recommendation`、`createdBy`、`createdAt`；
- [ ] 五组意见字段无空缺；
- [ ] 已裁决时 `resolution.decision` 存在；未裁决时为 `null`；
- [ ] 意见与裁决区分清楚，未在本交接件中给出验收三级结论；
- [ ] `python conformance/run.py` 全绿。
