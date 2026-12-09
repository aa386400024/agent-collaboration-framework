---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.3.0"
taskId: "EX-720"
contextId: "scope-count-demo"
type: implementation
title: "索引与任务单的追加次数对不上"
status: working
baselineRef: null
dependsOn: []
supersedes: []
supersededBy: null
createdAt: "2026-12-09T07:00:00+08:00"
objective: "演示追加次数投影不一致时被拦下"
successCriteria:
  - "索引 scopeAmendmentCount 必须等于任务单追加条数"
scope:
  match: prefix
  files:
    - "docs/runbooks"
  amendments:
    - at: "2026-12-09T07:30:00+08:00"
      by: "executor"
      reason: "漏列发布脚本"
      addedFiles:
        - "scripts/release.sh"
      approvalRef: null
exclusions:
  - "不改运行时"
riskClass: R1
---

# 索引少记了一次追加

任务单里有一次追加，索引里 scopeAmendmentCount 仍是 0。
投影漏更新时，"这单到底有没有扩过范围"会变成两套答案。