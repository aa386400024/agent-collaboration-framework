---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "<任务标识，形如 XX-000>"
parentTaskId: null
contextId: "<归组标识；同主题多任务共用，返修任务沿用>"
type: implementation
title: "<一句话标题>"
status: backlog
baselineRef: null
dependsOn: []
policyRefs: []
createdAt: "2026-01-01T09:00:00+08:00"
objective: "<做什么，一句话>"
successCriteria:
  - "<验收标准 1，逐条可判定>"
outOfScope:
  - "<明确排除项 1>"
references:
  - ref: "<引用工件的路径或标识>"
    kind: document
    note: null
priorTasks: []
supersedes: []
supersededBy: null
supersedeScope: null
supersedeScopeRationale: null
constraints:
  - "<硬约束 1，逐条可检查>"
scope:
  match: prefix
  files:
    - "<纳入的文件或路径模式>"
  amendments: []
  modules: []
  interfaces: []
exclusions:
  - "<排除项 1>"
requiredSkills: []
requiredTools: []
agentRole: executor
artifacts:
  - name: "<产物名称>"
    path: "<产物落点；具体目录由适配层声明>"
    kind: document
artifactSchema: null
deliveryPath: null
gates:
  - command: "<检查命令；具体命令由适配层声明>"
    check: "<这个检查验证什么>"
    threshold: null
evidenceFormat: "<例如：命令 + 退出码 + 错误数 / 警告数>"
riskClass: R1
riskRationale: null
gateProfile: null
escalationTriggers:
  - "<触发条件 1，逐条可判定>"
priority: null
deadline: null
retention: null
---

# <任务标题>

> 单载体原则：本文件的 YAML frontmatter 就是任务单的机读本体，字段口径见 `docs/task-contract.md`，机读契约见 `schemas/task-sheet.schema.json`。
> 正文只写解释、依据与取舍；正文里出现的字段说明不构成第二份数据，冲突时以 frontmatter 为准。
> `status` 是立项快照，立项后不再回写：运行态以状态索引为准（见 `docs/task-contract.md` §6.3）。

---

## 1. 目标与验收

`objective` 写一句话目标；`successCriteria` 逐条可判定，验收时逐条核对；`outOfScope` 是与目标层的边界，和 §3 的 `exclusions` 互补。

## 2. 上下文

`references` 每条都要写清"为什么需要它"；`priorTasks` 只在返修或接续时填写；`constraints` 是硬约束，逐条可检查。

## 3. 切片范围

`scope` 与 `exclusions` 共同构成授权边界：验收会逐条比对改动是否落在本节范围内（见 `docs/acceptance.md`）。
切片写不清就别派单——模糊的切片等于没有边界。

`scope.match` 声明条目的匹配语义：`prefix`（缺省，目录覆盖其下文件）、`exact`（逐字符相等）或 `glob`（含通配符）。同一条目在不同任务里采用不同语义，是"守卫认为没覆盖、人认为已覆盖"的根源。

派单后发现漏列路径，走 `scope.amendments` 原地追加（只增不减、必带理由、R2 需 `approvalRef`），不要整单作废重签——重签每发生一次，就多一份记录包和一次队列重排（见 `docs/task-contract.md` §3.10）。

## 4. 能力要求

`requiredSkills` 用于路由匹配；`requiredTools` 只能取 `docs/tools.md` §2 的类别；`agentRole` 是承接角色，human 不可派发。
嵌套委派时填 `parentTaskId`，沿链回溯到根任务。

## 5. 交付物

`artifacts` 逐项写明名称、落点与类型；`artifactSchema` 给结构化产出的字段契约；`deliveryPath` 给交付落点。

## 6. 质量门禁

每条门禁三要素：命令、检查项、阈值。阈值不适用时显式写 `null`，不要省略——省略会让"不适用"和"没想清楚"无法区分。

## 7. 风险与升级

`riskClass` 决定门禁档：R0 文档/注释，R1 普通实现，R2 核心/临床/安全/迁移。R2 必须写 `riskRationale`，并显式指定 `gateProfile` 或接受适配层推导。`supersedes` / `supersededBy` 用于任务取代关系；被取代任务必须终态且双向闭合。重签发时 `supersedeScope` 必填：`superset`（范围只增）、`narrowed` 或 `disjoint`，后两者必须写 `supersedeScopeRationale` 说明被剔除部分由谁承接。

`escalationTriggers` 逐条可判定；命中即进入 `input-required` 并按 `schemas/escalation.schema.json` 提交升级消息。

## 8. 调度

`priority`、`deadline`（同时是领取租约到期点）、`retention`（归档依据）由编排者填。

---

## 附：立项前自检

- [ ] frontmatter 必填字段齐全：`taskId`、`contextId`、`type`、`title`、`status`、`createdAt`；
- [ ] `objective` 非空，`successCriteria` 至少一条；
- [ ] 切片写清 `scope.files`、`scope.match` 与 `exclusions`，能据此判断"越界/未越界"；
- [ ] 门禁每条都有命令、检查项、阈值（不适用写 `null`）；
- [ ] `riskClass` 已定级；R2 已写 `riskRationale`；
- [ ] 若声明 `supersedes` / `supersededBy`，双方任务单已双向闭合，且已填 `supersedeScope`；
- [ ] 升级触发条件可判定；
- [ ] 执行者与验收者不是同一角色；
- [ ] `python conformance/run.py` 全绿。
