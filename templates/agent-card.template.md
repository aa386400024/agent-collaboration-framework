---
agentId: "<代理稳定标识>"
role: executor
skills:
  - "<能力标签 1，用于匹配任务 requiredSkills>"
tools:
  - workspace-read
  - workspace-write
  - gate-execution
resources:
  - "<可访问资源范围 1（路径 / 模块 / 作用域标识）>"
limits:
  canDo:
    - "<可独立完成的事项 1>"
  cannotDo:
    - "<明确不承担的事项 1>"
  requiresApproval:
    - "<须审批后执行的事项 1>"
availability: available
gateAssurance:
  bypassProhibited: true
  remoteProtection:
    status: unavailable
    localFallback:
      - "<本地/流程降级措施 1（远端保护不可用/未知时至少一项）>"
note: "<兼任事实与制衡手段；其他补充说明>"
---

# <代理标识与角色一句话说明>

> 单载体原则：frontmatter 是能力声明的机读本体，字段口径见 `docs/roles.md` §5，机读契约见 `schemas/agent-card.schema.json`。
> `role` 只能取 5 个可派发角色；`human` 不是可派发角色，写在 `limits` 或适配层的人机分工里，不写进本枚举。

---

## 1. 能力标签

`skills` 用于路由匹配任务单的 `requiredSkills`；标签写"做什么"，不写"用什么工具"。

## 2. 允许工具

`tools` 只能取 `docs/tools.md` §2 的类别；能力声明的工具清单与工具契约的 `allowedRoles` 双向约束。

## 3. 资源范围

`resources` 写清可访问范围；范围之外的路径即便工具允许也不得触达。

## 4. 已知边界

`limits.canDo / cannotDo / requiresApproval` 三分法：能做、不做、需批准。边界写不清的代理不能接收 `sensitive` 工具。

## 5. 可用性

`availability` 取 `available / busy / offline / unavailable`；`offline` 与 `unavailable` 不应被派单，编排者在派单前必须核对。

## 6. 门禁保障

`gateAssurance` 是可选但建议必填的交付门禁声明：`bypassProhibited` 只接受真（禁止 `--no-verify`、停用钩子、跳过 required checks）；`remoteProtection.status` 取 `enforced / unavailable / unknown`，后两者必须带非空 `localFallback`。字段口径见 `docs/security-and-policy.md` §8。

---

## 附：能力声明自检

- [ ] 必填字段齐全：`agentId`、`role`、`availability`；
- [ ] `role` 是 5 个可派发角色之一，未写 human；
- [ ] 工具类别与资源范围与权限模型一致；
- [ ] 能做 / 不能做 / 需批准三组边界齐全；
- [ ] 兼任角色已注明制衡手段（同一代理不得既执行又验收同一任务）；
- [ ] `gateAssurance.bypassProhibited` 为真，未声明可绕过门禁；
- [ ] 远端保护不可用/未知时 `localFallback` 非空，不存在无防护真空；
- [ ] `python conformance/run.py` 全绿。
