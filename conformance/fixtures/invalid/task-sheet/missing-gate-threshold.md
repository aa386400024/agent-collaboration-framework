---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.2.0"
taskId: "EX-301"
contextId: "demo-context"
type: documentation
title: "反例：门禁缺阈值字段"
status: backlog
createdAt: "2026-11-16T01:00:00+08:00"
objective: "验证门禁三要素缺一即不合法"
successCriteria:
  - "校验必须报错"
scope:
  files:
    - "docs/task-contract.md"
gates:
  - command: "python conformance/run.py"
    check: "缺 threshold"
---

# 反例：门禁缺阈值字段
