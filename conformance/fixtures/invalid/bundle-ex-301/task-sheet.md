---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.2.0"
taskId: "EX-301"
contextId: "ctx-A"
type: documentation
title: "反例：回执归组标识与任务单不一致"
status: backlog
createdAt: "2026-11-16T01:00:00+08:00"
objective: "验证三方一致性"
successCriteria:
  - "校验必须报错"
scope:
  files:
    - "docs/task-contract.md"
gates:
  - command: "python conformance/run.py"
    check: "契约面自洽"
    threshold: null
---

# 反例：回执归组标识与任务单不一致
