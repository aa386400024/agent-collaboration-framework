---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-712"
contextId: "scope-delta-demo"
type: implementation
title: "继任单：重签实现登录态刷新，但没声明范围关系"
status: backlog
baselineRef: null
dependsOn: []
supersedes:
  - "EX-711"
supersededBy: null
createdAt: "2026-12-09T08:30:00+08:00"
objective: "承接 EX-711 的登录态刷新"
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

# 继任单缺少范围关系声明

它到底是"原范围再加一个文件"还是"缩到只有 auth"，从任务单上看不出来。
缺少 supersedeScope 时，取消重签会掩盖真正的漏列——这正是要拦的点。