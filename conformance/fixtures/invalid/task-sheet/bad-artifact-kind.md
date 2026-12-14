---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-303"
contextId: "demo-context"
type: documentation
title: "反例：工件类型不在枚举内"
status: backlog
createdAt: "2026-11-16T01:00:00+08:00"
objective: "验证工件类型枚举"
successCriteria:
  - "校验必须报错"
scope:
  files:
    - "docs/task-contract.md"
artifacts:
  - name: "示例产物"
    path: "docs/example.md"
    kind: asset
gates:
  - command: "python conformance/run.py"
    check: "契约面自洽"
    threshold: null
---

# 反例：工件类型不在枚举内
