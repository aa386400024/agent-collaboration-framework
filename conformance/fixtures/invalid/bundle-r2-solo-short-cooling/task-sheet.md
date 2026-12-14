---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-633"
contextId: "invalid/bundle-r2-solo-short-cooling"
type: implementation
title: "反例：自签声明冷却期却立刻放行"
status: completed
baselineRef: null
dependsOn: []
supersedes: []
supersededBy: null
policyRefs: []
createdAt: "2026-12-14T09:00:00+08:00"
objective: "验证「填了冷却期但没等」会被拦截"
successCriteria:
  - "conformance 必须按本目录 expected.json 给出的错误码判定"
outOfScope: []
references: []
priorTasks: []
constraints: []
scope:
  files:
    - "conformance/fixtures"
  modules: []
  interfaces: []
exclusions: []
requiredSkills: []
requiredTools: []
agentRole: executor
artifacts: []
artifactSchema: null
deliveryPath: null
gates: []
evidenceFormat: null
riskClass: R2
riskRationale: "触及契约面与验收口径"
gateProfile: full
escalationTriggers: []
priority: null
deadline: null
retention: null
---

# 反例：自签声明冷却期却立刻放行

本目录用于验证 2.5.0 的终审、模型身份、分歧与门禁档判定。
