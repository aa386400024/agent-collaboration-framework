---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.1"
taskId: "EX-203"
contextId: "demo-context"
type: documentation
title: "示例任务：别名被映射后仍低于下限"
status: backlog
riskClass: R2
gateProfile: light
baselineRef: "<baseline-ref>"
dependsOn: []
policyRefs: []
createdAt: "2026-11-16T01:00:00+08:00"
objective: "把任务单字段集合冻结为机读契约，并让模板可以从契约生成"
successCriteria:
  - "schemas/task-sheet.schema.json 通过 Draft 2020-12 元校验"
  - "templates/task-sheet.template.md 的 frontmatter 字段全部能在 schema 中找到"
outOfScope:
  - "不引入运行时调度器"
references:
  - ref: "docs/task-contract.md"
    kind: spec
    note: "字段口径来源"
priorTasks: []
constraints:
  - "不得删除既有字段，只允许新增与语义收窄"
scope:
  files:
    - "schemas/task-sheet.schema.json"
    - "templates/task-sheet.template.md"
  modules: []
  interfaces: []
exclusions:
  - "docs/ 之外的正文改动"
requiredSkills: []
requiredTools: []
agentRole: executor
artifacts:
  - name: "任务单契约"
    path: "schemas/task-sheet.schema.json"
    kind: schema
artifactSchema: null
deliveryPath: null
gates:
  - command: "python conformance/run.py"
    check: "契约面自洽"
    threshold: null
evidenceFormat: "命令 + 退出码 + 检查项计数"
escalationTriggers: []
priority: null
deadline: null
retention: null
---

# 示例任务：别名被映射后仍低于下限

反例 fixture：R2 写 `gateProfile: light`。别名被读成 fast，而 R2 的下限是 full，所以照样违约。
这条反例存在的意义只有一个：证明迁移窗口不是放水口。
