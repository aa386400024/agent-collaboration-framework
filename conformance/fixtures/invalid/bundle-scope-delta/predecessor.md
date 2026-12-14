---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-711"
contextId: "scope-delta-demo"
type: implementation
title: "被取代单：实现登录态刷新"
status: canceled
baselineRef: null
dependsOn: []
supersedes: []
supersededBy: "EX-712"
createdAt: "2026-12-09T08:00:00+08:00"
objective: "实现登录态刷新"
successCriteria:
  - "刷新逻辑可用"
scope:
  match: prefix
  files:
    - "src/auth"
  amendments: []
exclusions:
  - "不改网关"
riskClass: R1
---

# 被取代单

按取消流程闭合，后继单是 EX-712。