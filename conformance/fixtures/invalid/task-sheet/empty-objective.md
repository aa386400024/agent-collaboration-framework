---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-302"
contextId: "demo-context"
type: documentation
title: "反例：目标为空"
status: backlog
createdAt: "2026-11-16T01:00:00+08:00"
objective: null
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

# 反例：目标为空
