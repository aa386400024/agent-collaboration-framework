---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.4.0"
taskId: "EX-790"
contextId: "demo-context"
type: implementation
title: "反例：把真实项目的目录与工具链当成通用取值"
status: backlog
baselineRef: "<baseline-ref>"
dependsOn: []
policyRefs: []
createdAt: "2026-12-10T09:00:00+08:00"
objective: "演示 V16 能拦住从真实项目直接复制过来的任务单"
successCriteria:
  - "中性占位检查报出 V16"
outOfScope:
  - "不做任何真实业务改动"
references: []
priorTasks: []
constraints: []
scope:
  files:
    - "docs/worklog"
    - "src/api"
  modules: []
  interfaces: []
exclusions: []
requiredSkills: []
requiredTools: []
agentRole: executor
riskClass: R1
artifacts:
  - name: "改动说明"
    path: "docs/worklog"
    kind: document
artifactSchema: null
deliveryPath: null
gates:
  - command: "pnpm lint:fast"
    check: "静态检查无回归"
    threshold: "PASS"
evidenceFormat: "命令 + 退出码"
escalationTriggers: []
priority: null
deadline: null
retention: null
---

# 反例：把真实项目的目录与工具链当成通用取值

这张任务单的字段全都合规（schema 会通过），问题只在取值本身：`docs/worklog` 是某个接入项目的
目录布局，`pnpm lint:fast` 是它的工具链命令。通用层的样例与反例一旦钉死这类取值，换一个技术栈
的接入方就得先改样例才敢用框架。

V16 应当报出两条命中，而不是让这张单静默通过。