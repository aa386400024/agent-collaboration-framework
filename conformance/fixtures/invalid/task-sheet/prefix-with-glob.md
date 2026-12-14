---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-702"
contextId: "scope-match-demo"
type: implementation
title: "反例：声明 prefix 语义却写通配符条目"
status: ready
baselineRef: null
dependsOn: []
supersedes: []
supersededBy: null
createdAt: "2026-12-09T09:05:00+08:00"
objective: "演示 scope.match 与条目写法不一致时被拦下"
successCriteria:
  - "match=prefix 时条目不得含通配符"
scope:
  match: prefix
  files:
    - "src/**/*.ts"
  amendments: []
exclusions:
  - "不改运行时"
riskClass: R1
---

# 反例：匹配语义与条目形式不一致

守卫按 prefix 解释 `src/**/*.ts`，只会把它当成一个字面目录前缀；
执行方按 glob 理解，认为 `src/a/b.ts` 已覆盖。两边都"有依据"，冲突只能靠人裁决。
正确做法是把 `match` 改成 `glob`。