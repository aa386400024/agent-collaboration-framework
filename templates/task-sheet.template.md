---
taskId: <任务标识，形如 XX-000>
contextId: <归组标识；同主题多任务共用，返修任务沿用>
type: <implementation / review / investigation / documentation / fix / verification>
title: <一句话标题>
status: <backlog / ready / submitted / working / input-required / completed / failed / canceled / rejected>
baselineRef: <版本锚点；无则留空>
dependsOn: []
policyRefs: []
createdAt: <YYYY-MM-DD>
---

# <任务标题>

> 本模板是骨架。头部字段与正文各节共同构成任务契约；字段口径见 docs/task-contract.md，机读契约见 schemas/task-sheet.schema.json。
> 通用层不规定目录名与命令：凡涉及具体路径与命令的取值，一律由适配层声明后填入。

---

## 1. 目标与验收

- `objective`：<做什么，一句话>
- `successCriteria`：
  - <验收标准 1，逐条可判定>
  - <验收标准 2，逐条可判定>
- `outOfScope`：
  - <明确排除项 1>

## 2. 上下文

- `references`：
  - `references[].ref`：<引用工件的路径或标识>
  - `references[].kind`：<document / dataset / schema / code / report / spec / test / other>
  - `references[].note`：<为什么需要这条引用>
- `priorTasks`：
  - <前置任务标识>
- `constraints`：
  - <硬约束 1，逐条可检查>

## 3. 切片范围

- `scope`：
  - `scope.files`：
    - <纳入的文件或路径模式>
  - `scope.modules`：
    - <纳入的模块>
  - `scope.interfaces`：
    - <纳入的接口>
- `exclusions`：
  - <排除项 1>

> 切片是授权边界：验收会逐条比对改动是否落在本节范围内（见 docs/acceptance.md）。

## 4. 能力要求

- `requiredSkills`：
  - <能力标签>
- `requiredTools`：
  - <所需工具类别；具体工具由适配层声明>
- `agentRole`：<orchestrator / executor / reviewer / researcher / critic>

## 5. 交付物

- `artifacts`：
  - `artifacts[].name`：<产物名称>
  - `artifacts[].path`：<产物落点；具体目录由适配层声明>
  - `artifacts[].kind`：<document / dataset / schema / code / report / spec / test / other>
- `artifactSchema`：<产出结构标识；无结构化约束则留空>
- `deliveryPath`：<交付落点；具体目录由适配层声明>

## 6. 质量门禁

- `gates`：
  - `gates[].command`：<检查命令；具体命令由适配层声明>
  - `gates[].check`：<检查项：这个检查验证什么>
  - `gates[].threshold`：<阈值；不适用则留空>
- `evidenceFormat`：<证据格式约定，例如命令加退出码加计数>

> 每条门禁必须同时给出命令、检查项与阈值三要素；验收会按此表抽跑复现。

## 7. 风险与升级

- `escalationTriggers`：
  - <触发条件 1，逐条可判定>

## 8. 调度

- `priority`：<优先级>
- `deadline`：<截止时间；同时是领取租约的到期点>
- `retention`：<保留策略>

---

## 附：立项前自检

- [ ] 头部必填字段齐全：任务标识、归组标识、类型、标题、状态、创建日期；
- [ ] 基线锚点已写明，或明确留空的原因；
- [ ] 依赖已标注，且上游确实已完成；
- [ ] 切片写清了纳入与排除；
- [ ] 门禁每条都有命令、检查项、阈值；
- [ ] 升级触发条件可判定；
- [ ] 角色已指派，且执行者与验收者不是同一角色。
