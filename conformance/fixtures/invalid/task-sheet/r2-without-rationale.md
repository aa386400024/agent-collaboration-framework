---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.3.0"
taskId: "EX-401"
parentTaskId: null
contextId: "risk-demo"
type: implementation
title: "反例：R2 未写风险依据"
status: backlog
baselineRef: null
dependsOn: []
supersedes: []
supersededBy: null
policyRefs: []
createdAt: "2026-11-23T09:00:00+08:00"
objective: "验证 R2 任务必须写明风险定级依据"
successCriteria:
  - "conformance 必须报 INV-17"
outOfScope:
  - "不修改运行时"
references: []
priorTasks: []
constraints: []
scope:
  files:
    - "schemas/task-sheet.schema.json"
  modules: []
  interfaces: []
exclusions:
  - "不改 conformance"
requiredSkills: []
requiredTools: []
agentRole: executor
artifacts: []
artifactSchema: null
deliveryPath: null
gates: []
evidenceFormat: null
riskClass: R2
riskRationale: null
gateProfile: null
escalationTriggers: []
priority: null
deadline: null
retention: null
---

# 反例：R2 未写风险依据

`riskClass: R2` 但 `riskRationale: null`，INV-17 必须拒绝。
