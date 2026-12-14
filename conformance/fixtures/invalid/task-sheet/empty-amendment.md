---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-701"
contextId: "scope-amendment-demo"
type: implementation
title: "反例：原地追加既没写理由也没新增条目"
status: working
baselineRef: null
dependsOn: []
supersedes: []
supersededBy: null
createdAt: "2026-12-09T09:00:00+08:00"
objective: "演示 scope 追加留痕不完整时会被 INV-24 拦下"
successCriteria:
  - "追加必须有理由与新增条目"
scope:
  match: prefix
  files:
    - "docs/runbooks"
  amendments:
    - at: "2026-12-09T08:00:00+08:00"
      by: "executor"
      reason: "   "
      addedFiles: []
      approvalRef: null
exclusions:
  - "不改运行时"
riskClass: R1
---

# 反例：scope 追加留痕不完整

这条 amend 同时违反三件事：没写理由、没有新增条目、时间早于任务单创建。它必须被拦下——
否则"原地追加"会退化成随手改范围，比整单重签更危险。