---
toolId: <工具唯一标识，形如 TOOL-READ-WORKSPACE>
category: <工作区读写 / 闸门执行 / 版本控制 / 检索 / 状态存储 / 归档 / 对外发布>
sideEffect: <read-only / restricted-write / sensitive>
allowedRoles: [<orchestrator / executor / reviewer / researcher / critic>]
---

# <工具类别与职责一句话标题>

> 本模板是骨架。头部字段与正文各节共同构成工具声明；字段口径见 `docs/tools.md`，机读契约见 `schemas/tool-contract.schema.json`。
> 通用层不规定目录名与命令：凡涉及具体路径与命令的取值，一律由适配层声明后填入。

---

## 1. 职责与资源范围

- `description`：<工具职责，一句话>
- `resources`：
  - <可作用的资源范围 1（路径 / 模块 / 作用域标识）>

## 2. 输入契约

- `inputs.description`：<输入用途说明>
- `inputs.params`：
  - `name`：<参数名称>
  - `type`：<参数类型说明>
  - `required`：<true / false>
  - `description`：<参数用途>

## 3. 输出契约

- `outputs.description`：<输出用途说明>
- `outputs.result`：<成功返回结构说明>
- `outputs.errors`：
  - <可出现的错误形态 1>

## 4. 权限与副作用

- `sideEffect`：<read-only / restricted-write / sensitive>
- 审批要求：<敏感操作写明审批节点；只读 / 受限写写约束与回溯要求>

## 5. 调用审计

- `audit.actorRef`：<调用方角色或执行方标识>
- `audit.correlationId`：<关联任务单 / 交付记录 / 回执的标识>
- `audit.recordedAt`：<ISO 时间戳>

---

## 附：工具声明自检

- [ ] `toolId`、`category`、`sideEffect`、`allowedRoles` 必填字段齐全；
- [ ] 副作用级别显式声明，且与资源范围匹配；
- [ ] 角色白名单之外的角色一律不可调用；
- [ ] 输入参数与输出错误形态已列清；
- [ ] 审计字段可回溯到具体任务；
- [ ] 未在通用层写入项目取值、命令名或路径。
