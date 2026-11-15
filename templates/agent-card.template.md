---
agentId: <代理稳定标识>
role: <human / orchestrator / executor / reviewer / researcher / critic>
availability: <available / busy / offline / unavailable>
---

# <代理标识与角色一句话说明>

> 本模板是骨架。头部字段与正文各节共同构成能力声明；字段口径见 `docs/roles.md` §5，机读契约见 `schemas/agent-card.schema.json`。
> 通用层不规定目录名、命令与路径：凡涉及具体取值，一律由适配层声明后填入。

---

## 1. 能力标签

- `skills`：
  - <能力标签 1，用于匹配任务 requiredSkills>

## 2. 允许工具

- `tools`：
  - <工具类别标识；对齐 docs/tools.md §2 类别>

## 3. 资源范围

- `resources`：
  - <可访问资源范围 1（路径 / 模块 / 作用域标识）>

## 4. 已知边界

- `limits.canDo`：
  - <可独立完成的事项 1>
- `limits.cannotDo`：
  - <明确不承担的事项 1>
- `limits.requiresApproval`：
  - <须审批后执行的事项 1>

## 5. 备注

- `note`：<兼任事实与制衡手段；其他补充说明>

---

## 附：能力声明自检

- [ ] `agentId`、`role`、`availability` 必填字段齐全；
- [ ] 工具类别与资源范围与权限模型一致；
- [ ] 边界事项（能做 / 不能做 / 需批准）已分清；
- [ ] 兼任角色已注明制衡手段；
- [ ] 未在通用层写入项目取值、命令名或路径。
