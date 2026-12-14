# QUICKSTART — 10 分钟接入

> 目标：让一个新项目在 10 分钟内跑通一次"立项 → 派发 → 回执 → 验收 → 归档"的闭环，并且每一步都能被机器校验。
> 详细规则见 `docs/`，契约清单见 `CONTRACTS.md`，术语见 `GLOSSARY.md`。

---

## 0. 前置

| 项 | 要求 |
| --- | --- |
| python | >=3.11, <3.14（CI 跑 3.11 / 3.12 / 3.13 三档矩阵） |
| 依赖 | `jsonschema`（>=4.23,<5）、`pyyaml`（>=6.0.2,<7），区间在 `requirements.txt` |
| 版本控制 | 可用 git（V11 闸门依赖 `git status`） |

```bash
python -c "import jsonschema, yaml; print(jsonschema.__version__)"
python conformance/run.py            # 先确认基线全绿
python -m conformance.adapter.run_adapter \
  --manifest examples/example-adapter-manifest.json --root .   # 适配层入口：仓内示例应 0 error
python conformance/gen_docs.py       # 入口件（CONFORMANCE / llms / llms-full）应与仓内一致
```

---

## 1. 先跑通，再改造（最小可跑闭环）

不要从 205 行的映射规范读起。仓里已经有一份**能跑通的**闭环，先让它绿，再把自己的取值换进去：

| 三件套 | 位置 | 作用 |
| --- | --- | --- |
| 清单 | `examples/example-adapter-manifest.json` | 声明目录映射、状态面、门禁、策略包、能力支持度 |
| 状态面 | `examples/adapter-demo/state/journal.jsonl` + `task-state-index.json` | 6 条事件走完 `backlog → ready → submitted → working → completed`，索引由日志投影而来 |
| 单据 | `examples/adapter-demo/worklog/task-sheet-EX-301.md` + `records/receipt-EX-301.json` | 一张任务单配一份回执，七组字段齐全 |

```bash
# 1) 适配层合规（当前应 0 error / 0 warn）
python -m conformance.adapter.run_adapter --manifest examples/example-adapter-manifest.json --root .

# 2) 想把它接进 CI：加 --report-json，机器面就不用从文本里抠数字了
python -m conformance.adapter.run_adapter --manifest examples/example-adapter-manifest.json --root . \
  --report-json /tmp/adapter-report.json
```

换成自己的项目时，只改清单里的 `directories` / `statePlane` / `gates` / `policies` 四处；任务单、回执、事件的字段一律不动——那是契约，不是配置。

---

## 2. 三分钟：声明适配层

复制 `adapters/README.md` §4 的骨架，填上八类映射项：`projectId`、`directories`、`tools` / `gates`、`policyAnchors`、`frameworkVersionRange`、`roleBindings`、`statePlane`、`conformance`。

- `directories.stateJournal` 指向 `journal.jsonl`，`directories.stateIndex` 指向投影文件；
- `statePlane.lock` 选一种互斥方式（`file-lock` / `single-writer` / `serial-queue`）；
- `conformance.unknownEnumPolicy` 默认写 `tolerant`。

---

## 3. 三分钟：立项

1. 复制 `templates/task-sheet.template.md`，改名 `TASK-001.<slug>.md`；
2. 填写 `frontmatter`：`taskId` / `contextId` / `type` / `title` / `status: backlog` / `createdAt`（带时区）/ `objective` / `successCriteria` / `scope.files` 或 `exclusions` / `gates[]`；
3. 校验单张任务单：

```bash
python conformance/run.py --verbose
```

> `frontmatter` 就是 schema 实例。正文只写解释，不要复制字段值——重复即漂移，冲突一律以 `frontmatter` 为准。

---

## 4. 两分钟：状态推进

每次状态变化**只做一件事**：向 `journal.jsonl` 追加一条事件，然后重建索引。

```bash
# 1) 追加事件（一条 JSON 一行，字段见 schemas/state-event.schema.json）
#    必填：eventId / eventSeq / type / taskId / from / to / actor / at / idempotencyKey
# 2) 重建投影
python conformance/rebuild_index.py --journal state/journal.jsonl --out state/index.json
# 3) 校验
python conformance/run.py
```

不要手改 `index.json`：它是投影，手改会被 INV-15 抓住（重建结果与提交内容不一致）。

---

## 5. 一分钟：交付与验收

1. 执行方产出两份文件：`RECEIPT-001.receipt.json`（机读，按 `schemas/receipt.schema.json`）与 `TASK-001.delivery.md`（人读，按 `templates/receipt.template.md`）；
2. 两份文件同 `taskId`，指针互引：交付记录写 `receiptRef`，回执 `artifactRefs.deliveryRecord` 指回交付记录；
3. 回执必须写：`contractRef`、七组字段、`finalStatus`（四终态）、`reviewVerdict`、`gateResults`（命令 / 退出码 / 错误 / 警告 / 用例数）；
4. reviewer 按 `docs/acceptance.md` 的 2.0 映射表逐类核对；
5. 通过则事件日志追加 `submitted → completed`（只能 reviewer 触发），打回则 `submitted → rejected` 并在同 `contextId` 新开返修任务。

---

## 6. 一分钟：接进 CI

`.github/workflows/contracts.yml` 已经给出模板：checkout → 装依赖 → 单测 → `run.py --changelog-base`（CI 必须带基线）→ 适配层入口自检 → 归档结构化报告。接入项目只需把仓路径与分支过滤改成自己的。

**接入仓还要多挂一条**（A8 是 must 级）：在清单里声明 `conformance.ci.workflowPath`，并让该 workflow 真的调用 `run_adapter`、且没有 `continue-on-error` 之类的吞失败写法。声明「已挂 CI」不算数，A8 只认文件。

```bash
python -m conformance.adapter.run_adapter --manifest <清单> --root . --level must \
  --report-json acf-report.json --report-junit acf-report.xml
```

**接完之后还有一步，别漏**：把 `acf-report.json` 回传到 `compliance/reports/`，并在 `compliance/registry.json` 里登记你这个仓，然后跑 `python conformance/collect_reports.py`。一次性接入不等于持续合规——回传断了，看板上不是「绿」，而是「缺报」或「陈旧」。口径见 `docs/compliance-ledger.md`。

本地提交前的最小动作：

```bash
python conformance/gen_docs.py            # 改了真相源就先重生成入口件，否则 V18 失败
python conformance/collect_reports.py     # 动了收件箱或准入清单就重算台账，否则 V19 失败
python conformance/run.py --changelog-gate     # 工作区有未提交改动时用这个
python conformance/run.py --changelog-base HEAD~1  # 已经提交了，就与上一个提交比（基线别用 HEAD：diff 恒空会判「基线无效」）
```

干净 checkout（CI、或你刚提交完）下 `--changelog-gate` 读到的是空改动集，V11 会直接判「无法判定」而不是放行——恒真的护栏不是护栏。

改了 `docs/`、`schemas/`、`templates/`、`examples/`、`adapters/`、`conformance/`、`CONTRACTS.md`、`GLOSSARY.md`、`QUICKSTART.md`、`CODEOWNERS` 任一项，就必须同时改 `CHANGELOG.md`，否则 V11 直接失败。改了真相源（契约 / 枚举 / 不变量 / 护栏）还要重跑 `gen_docs.py`，否则 V18 失败——**这两条是「改了东西」与「改动被承认」的分界**。

---

## 7. 13 项自查（交付前逐条打勾）

- [ ] 任务单 `frontmatter` 字段齐全，`successCriteria` 至少一条；
- [ ] `createdAt` 是带时区的 `date-time`；
- [ ] 事件日志追加了本次迁移，索引已重建；
- [ ] 回执七组字段齐全，无 `<...>` 占位；
- [ ] `finalStatus` 与 `reviewVerdict` 分开填；
- [ ] `canceled` 有 `cancellationReason`，`failed` / `rejected` 有 `failureReasonCode`；
- [ ] 交付记录与回执同 `taskId`、指针互引；
- [ ] 归档只留 `taskId` / `status` / `artifacts`；
- [ ] 反例 fixture 确实触发了预期错误码（看 `--verbose` 输出）；
- [ ] `python conformance/gen_docs.py` 无差异，`python conformance/run.py` 全绿，数字已记进交付记录；
- [ ] 接入仓：`run_adapter --level must` 报告为绿，且 `A8` 通过（workflow 文件真的在调校验命令）；
- [ ] 报告里的 `M1`–`M4`（人工核验项）有人看过并留了结论；
- [ ] 报告已回传（`compliance/reports/` 有你这个仓的文件），`collect_reports.py` 里你是「绿」而不是「缺报」。

---

## 8. 常见失败

| 现象 | 原因 | 处置 |
| --- | --- | --- |
| `V14 枚举镜像不一致` | 改了 `contract-enums.json` 但没同步 schema 镜像 | 逐处同步 `enum`，不要改判定逻辑 |
| `V12 版本三轴不一致` | schema `$id` 版本与 `versions.json` 不同 | 两处同时改，并在 CHANGELOG 记条目 |
| `INV-15 索引与日志投影不一致` | 手改了 `index.json` 或投影器漂移 | 删索引重建；若仍不一致，查 `state_projection.py` |
| `INV-07 裸中断` | `input-required` 没写 `waitingOn` / `triggerReason` | 补字段并附升级消息（≥2 方案） |
| `V5 含 CRLF` | Windows 编辑器或 PowerShell 重定向写入 | 统一 LF，勿用 `>` 重定向写仓内文件 |
| `V3 工件指针不存在` | 回执 `artifactRefs` 指向未生成的交付记录 | 先产出文件，再写指针 |
