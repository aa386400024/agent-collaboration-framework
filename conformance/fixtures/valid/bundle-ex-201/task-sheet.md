---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.1.0"
taskId: "EX-201"
contextId: "demo-context"
type: documentation
title: "示例任务：冻结任务单字段"
status: backlog
baselineRef: "<baseline-ref>"
createdAt: "2026-11-16T01:00:00+08:00"
objective: "把任务单字段集合冻结为机读契约"
successCriteria:
  - "契约校验全绿"
scope:
  files:
    - "schemas/task-sheet.schema.json"
exclusions: []
gates:
  - command: "python conformance/run.py"
    check: "契约面自洽"
    threshold: null
---

# 示例任务：冻结任务单字段（配对用例）

本文件与同目录 receipt.json 成对，用于验证 INV-11：任务单与回执的 taskId / contextId / type / baselineRef 必须一致。
