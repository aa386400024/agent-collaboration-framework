---
toolId: "<工具唯一标识，形如 TOOL-READ-WORKSPACE>"
category: workspace-read
description: "<工具职责，一句话>"
sideEffect: read-only
allowedRoles:
  - orchestrator
  - executor
resources:
  - "<可作用的资源范围 1（路径 / 模块 / 作用域标识）>"
inputs:
  description: "<输入用途说明>"
  params:
    - name: "<参数名称>"
      type: "<参数类型>"
      required: true
      description: "<参数用途>"
outputs:
  description: "<输出用途说明>"
  result: "<成功返回结构说明>"
  errors:
    - "<可出现的错误形态 1>"
audit:
  actorRef: "<调用方角色或执行方标识>"
  correlationId: "<关联任务单 / 交付记录 / 回执的标识>"
  recordedAt: "<ISO 8601 时间，带时区>"
---

# <工具类别与职责一句话标题>

> 单载体原则：frontmatter 是工具声明的机读本体，字段口径见 `docs/tools.md`，机读契约见 `schemas/tool-contract.schema.json`。
> `category` 只能取 `docs/tools.md` §2 的 8 个类别；`sideEffect` 只能取 `read-only / restricted-write / sensitive`。

---

## 1. 职责与资源范围

`description` 写一句话职责；`resources` 写清能碰哪里——不能碰的地方不必列，越界由 `conformance` 之外的门禁拦。

## 2. 输入契约

`inputs.params` 逐项写明名称、类型、是否必填与用途；参数类型用通用描述，不写具体语言类型。

## 3. 输出契约

`outputs.result` 写成功返回结构；`outputs.errors` 列可出现的错误形态，验收会按此判断"报错是否已知形态"。

## 4. 权限与副作用

`sideEffect` 为 `sensitive` 时必须写明审批节点（取值见 `docs/human-in-the-loop.md` §5），且每次调用都要落 `schemas/tool-audit-event.schema.json` 记录。
`allowedRoles` 是白名单：不在名单里的角色一律不可调用，越权调用记入审计链并判 `denied`。

## 5. 调用审计

`audit.actorRef`、`audit.correlationId`、`audit.recordedAt` 三件套保证每次调用都能回溯到具体任务；缺一件即视为审计断链。

---

## 附：工具声明自检

- [ ] 必填字段齐全：`toolId`、`category`、`sideEffect`、`allowedRoles`；
- [ ] `category` 命中 8 类之一，`sideEffect` 命中 3 级之一；
- [ ] 角色白名单之外的角色明确不可调用；
- [ ] 敏感操作写明审批节点与审计记录要求；
- [ ] 输入参数与输出错误形态已列清；
- [ ] `python conformance/run.py` 全绿。
