---
contractRef: "urn:agent-collaboration-framework:schema:task-sheet:1.3.0"
taskId: "EX-301"
contextId: "demo-context"
type: implementation
title: "示例任务：走完一次完整闭环"
status: backlog
baselineRef: "<baseline-ref>"
dependsOn: []
policyRefs:
  - "POLPACK-demo-governance#POL-01"
createdAt: "2026-12-10T09:00:00+08:00"
objective: "把「立项 → 派遣 → 回执 → 验收 → 归档」跑成一条可被机检的闭环，作为接入方的最小可跑样例"
successCriteria:
  - "状态事件日志与状态索引在三方校验下一致"
  - "回执的七组字段可被 conformance/adapter 直接求值"
outOfScope:
  - "不引入运行时调度器与代理实现"
references:
  - ref: "docs/receipt-contract.md"
    kind: spec
    note: "回执七组字段口径"
priorTasks: []
constraints:
  - "状态推进只能追加事件，不得手改索引"
scope:
  files:
    - "examples/adapter-demo/state"
    - "examples/adapter-demo/worklog"
  modules: []
  interfaces: []
exclusions:
  - "conformance/ 下的校验器实现"
requiredSkills: []
requiredTools: []
agentRole: executor
riskClass: R1
artifacts:
  - name: "闭环样例"
    path: "examples/adapter-demo"
    kind: document
artifactSchema: null
deliveryPath: null
gates:
  - command: "python conformance/run.py"
    check: "契约面自洽"
    threshold: "PASS"
  - command: "python conformance/rebuild_index.py --journal examples/adapter-demo/state/journal.jsonl --out /tmp/demo-index.json"
    check: "索引可由日志重建"
    threshold: null
evidenceFormat: "命令 + 退出码 + 检查项计数"
escalationTriggers: []
priority: null
deadline: null
retention: null
---

# 示例任务：走完一次完整闭环

这份任务单与同目录下的 `records/receipt-EX-301.json`、`state/journal.jsonl`、`state/task-state-index.json`
一起构成 `examples/example-adapter-manifest.json` 指向的最小可跑数据集：在仓库根执行

```bash
python -m conformance.adapter.run_adapter --manifest examples/example-adapter-manifest.json --root .
```

即可得到 `0 error`。样例只使用通用占位（`EX-301`、`demo-context`、`<baseline-ref>`），不含任何接入方的真实目录、命令或业务实体。