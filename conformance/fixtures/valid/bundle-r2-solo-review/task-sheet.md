---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-630"
contextId: "valid/bundle-r2-solo-review"
type: implementation
title: "正例：一人开发自签终审（显式降级 + 补偿控制）"
status: completed
baselineRef: null
dependsOn: []
supersedes: []
supersededBy: null
policyRefs: []
createdAt: "2026-12-14T09:00:00+08:00"
objective: "验证 solo 自签路径在补偿控制齐备时可通过"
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

# 正例：一人开发自签终审（显式降级 + 补偿控制）

本目录用于验证 2.5.0 的终审、模型身份、分歧与门禁档判定。
