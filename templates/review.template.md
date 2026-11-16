---
reviewId: <意见交接件唯一标识>
taskId: <XX-000>
contextId: <归组标识>
createdBy: <意见提交方标识>
createdAt: <ISO 日期时间>
---

# <被评议任务标识与意见主题一句话说明>

> 本模板是协商轮意见交接件骨架。头部字段与正文各节共同构成意见契约；字段口径见 `docs/roles.md` §2.6，机读契约见 `schemas/review-handover.schema.json`。
> 本交接件承载方案意见与裁决，不替代验收三级结论（`docs/acceptance.md`）。通用层不规定目录名、命令与路径：凡涉及具体取值，一律由适配层声明后填入。

---

## 1. 建议方案（proposal）

- <主张的做法与理由；一段话概述>

## 2. 风险（risks）

- <识别到的风险或边界隐患 1>

## 3. 备选方案（alternatives）

- <可行备选 1 及其取舍>

## 4. 争议点（disputes）

- <需要裁决的分歧点 1>

## 5. 建议结论（recommendation）

- <提交方建议的处置结论>

## 6. 裁决（resolution，未裁决可省略本节）

- `decision`：<裁决结论>
- `rationale`：<裁决依据摘要>
- `resolvedBy`：<裁决方标识>
- `resolvedAt`：<ISO 日期时间>

---

## 附：意见交接件自检

- [ ] `reviewId`、`taskId`、`contextId` 与头部标识齐全；
- [ ] `proposal`、`risks`、`alternatives`、`disputes`、`recommendation` 五组意见字段无空缺；
- [ ] `createdBy`、`createdAt` 已填写；
- [ ] 已裁决时 `resolution.decision` 存在；未裁决时整体省略 `resolution`；
- [ ] 意见与裁决区分清楚，未在本交接件中给出验收三级结论；
- [ ] 未在通用层写入项目取值、命令名或路径。
