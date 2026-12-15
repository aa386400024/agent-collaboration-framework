# AGENTS.md — 给接入 Agent 的唯一入口

> 本仓当前 **framework 2.13.2**（enums 2.4.1）。这个数字必须与 `schemas/versions.json` 一致，由 V18 校验。
>
> 你（Agent）如果只读一份文件，读这一份。它告诉你：从哪取权威值、按什么顺序读、按什么步骤接、
> 哪几件事做了就算失败。

---

## 0. 这个仓是什么，不是什么

**是**：规范（Markdown）+ 机读契约（JSON Schema 2020-12）+ 模板 + 可执行闸门（`conformance/`）+ 适配层合规校验（`conformance/adapter/`）+ 参考实现（`tools/`，构建期一次性运行，只读状态面、写一份产物）。

**不是**：运行时。不做调度、编排、会话隔离、业务实现——这些是平台层的事，本仓只定「谁做、做到哪算完、凭什么说做完了、卡住找谁拍板」。`tools/` 里的导出器是构建期跑一次的脚本，不是常驻服务。

判断依据：如果一个问题能用「把规则写成机读契约，再用闸门证明规则生效」解决，它属于本仓；如果它需要调模型、管进程、做重试调度，它不属于本仓（见 `NON-GOALS.md`）。

---

## 1. 真相源优先级（冲突时左边赢）

按顺序取，**冲突时以靠前的为准**：

1. `schemas/versions.json` —— 三轴版本（framework / enums / contracts）与兼容区间
2. `schemas/contract-enums.json` —— 枚举、状态迁移表、标识模式的唯一真相源
3. `schemas/invariants.yaml` —— 32 条不变量的规范目录（每条带实现指针与反例）
4. `conformance/guard-registry.json` —— 护栏编号（V1–V22）与每条护栏「拦不住什么」
5. `CONFORMANCE.md` —— 条款 → 执行点 → 反例的映射表（**生成物**，用于核对，不作真相源）
6. `compliance/registry.json` —— 台账准入清单（哪些仓的回传被承认）；`compliance/ledger.json` 与 `DASHBOARD.md` 是它的派生视图，只用于看状态
7. `docs/` 正文 —— 语义解释与取舍理由
8. `README.md` 概述 —— 只用于建立印象，**不得**作为取值的依据
9. 旧会话、旧文档副本、已生成的 bundle、别人的转述 —— **不作为依据**

两条由此推出的硬规矩：

- **不得从旧会话、旧文档副本或已生成的产物推断当前协议。** 版本号、枚举值、护栏编号、目录约定，一律回上面的 1–4 取。
- **生成物不许手改。** `CONFORMANCE.md`、`llms.txt`、`llms-full.txt` 由 `python conformance/gen_docs.py` 从真相源渲染；`compliance/ledger.json` 与 `DASHBOARD.md` 由 `python conformance/collect_reports.py` 从收件箱重算。手改前者被 V18 抓，手改后者被 V19 抓。

---

## 2. 读什么（最小必读集）

Core 四篇，接入前必须读：

- `docs/task-contract.md` —— 任务单与工件模型（单载体原则：frontmatter 是唯一数据源）
- `docs/state-machine.md` —— 状态机与事件溯源（索引是投影，不是真相）
- `docs/receipt-contract.md` —— 回执与验收结论（没有回执等于没交付）
- `docs/acceptance.md` —— 验收口径与判定顺序

治理与工具：

- `CONTRACTS.md` —— 契约怎么改、新护栏怎么加（**反例优先**，见 §3）
- `conformance/README.md` —— 校验器怎么跑、错误码怎么读
- `docs/agent-onboarding.md` —— **要把某个项目接进来就读这一份**：**自包含**的接入手册（清单骨架 / 契约版本 / 命令 / 占位符 / 失败处置全在文内，拿到它即可起步，不必再翻仓里别的文件）；机读副本 `docs/agent-onboarding.json`，两者由 V22 机检同源

按需（用到哪条读哪条，不要一次全读）：`docs/human-in-the-loop.md`、`docs/policy-packs.md`、`docs/reliability.md`、`docs/context-and-memory.md`、`docs/security-and-policy.md`、`docs/autonomous-loop.md`、`docs/evolution.md`、`docs/tools.md`、`docs/adapter-conformance.md`、`docs/compliance-ledger.md`、`docs/private-repo-branch-guard.md`、`docs/roles.md`。

一次吞全文的场合：直接读 `llms-full.txt`（合规摘编：每篇的章节骨架 + 可判定条款），读完再回原文档确认上下文。

---

## 3. 接入步骤（照做，不要自创顺序）

1. **先让示例跑绿**：在框架仓根执行
   `python -m conformance.adapter.run_adapter --manifest examples/example-adapter-manifest.json --root .`
   它必须 0 error。红了先修环境，不要带着红的环境开始改清单——否则你分不清是环境问题还是自己的问题。
2. **复制清单**：把 `examples/example-adapter-manifest.json` 复制到接入仓，逐项替换为接入仓的真实取值（目录映射、状态面路径、门禁命令、策略包、版本区间）。
3. **先声明未知**：拿不准的字段宁可显式声明（如 `unknownEnumPolicy: tolerant`）也不要留空；留空等于让闸门替你猜。
4. **跑接入检查**：
   `python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --level must --report-json acf-report.json`
5. **挂进 CI**：把同一条命令写进接入仓的 workflow，用 `--level must` 卡合并。声明「已挂 CI」不算数，报告里必须有 `A8` 通过。
6. **交付凭证**：`acf-report.json`（需要人读时加 `--report-junit` / `--report-html`）+ 逐条核对的 `CONFORMANCE.md` 第 1 节。
7. **回传（别漏这一步）**：把报告放进框架仓的 `compliance/reports/`，并在 `compliance/registry.json` 里确认有你这一行，然后跑 `python conformance/collect_reports.py`。**一次性接入不等于持续合规**：不回传，看板上不是「绿」，而是「缺报」；一周没新报告，就是「陈旧」。口径见 `docs/compliance-ledger.md`。
8. **（可选）出看板**：想要可视化页面就再引入配套渲染器仓 `https://github.com/aa386400024/dashboard-kit`（只渲染、不判合规），用本仓 `tools/dashboard-export.mjs` 产出数据块。**接入方两个仓都引入才对**：本仓给契约与导出器，渲染器给页面。完整步骤见 `docs/agent-onboarding.md`。

---

## 4. 不许做的事（做了就算失败）

- **不要把项目特定取值写进通用层。** 目录名、命令、包管理器、业务实体、真实任务标识只允许出现在接入仓的适配层清单里。`examples/`、`templates/`、`docs/`、`schemas/`、`tools/` 属于通用层，由 V16 扫描。
- **不要自称接好了。** 「Agents can work. They cannot declare success.」——对应本仓 INV-22（门禁不可绕过）与 INV-12（证据无占位）。唯一凭证是 `run_adapter` 的报告。
- **不要在没写证据的情况下新增条款或护栏。** 顺序是：注册表登记 → 证据 → 实现 → 文档表格。证据按类型选：**对象级**护栏（V1 至 V9、V14、V16）用 `conformance/fixtures/invalid/` 的反例 + `expected.json` 登记；**仓库级**护栏（V10 至 V12、V17 至 V22）用 `conformance/tests/` 的单测——它们校验的是整仓自洽，没有「一份坏契约」可造。反例不触发 = 护栏失效，`run.py` 会判它失效。
- **不要跳过 CHANGELOG 闸门。** 改了契约面或规范面就必须带 CHANGELOG 条目。本地提交前用 `--changelog-gate`（读工作区）；CI 与已提交的改动用 `--changelog-base <ref>`。**干净 checkout 下 `--changelog-gate` 会判「无法判定」**——这是刻意的：拿不到改动集时放行，等于把护栏改成绿灯装饰。同理，`<ref>` 解析出来就是 HEAD 时判「**基线无效**」而不是通过：diff 恒空与真·零改动在输出上一样，只有 `rev-parse` 能分辨。
- **不要手改生成物与数字。** 检查项总数、反例条数、单测条数这类数字，以 `run.py --report-json` 的输出为准。

---

## 5. 验收（四条命令，缺一不可）

```bash
# 1. 框架仓自身：契约面自洽 + 正例全绿 + 反例全部被拦（默认 full 档）
python conformance/run.py --report-json acf.json

# 1b. 低/中风险改动用分档跑，快但不松；高风险任务不许降到 fast/standard
python conformance/run.py --profile fast        # R0：文档、注释
python conformance/run.py --profile standard    # R1：普通实现、修复
python conformance/run.py --with-adapter        # 把适配层 A 码纳入同一份计数与退出码

# 2. 判据回归：检查器本身没被改坏
python -m unittest discover -s conformance/tests

# 3. 接入仓：报告为绿才算接好
python -m conformance.adapter.run_adapter \
  --manifest <接入仓清单> --root <接入仓> --level must --report-json acf-report.json

# 4. 跨项目台账：仓内台账/看板必须等于收件箱重算结果（V19 同口径）
python conformance/collect_reports.py --check
```

三类退出码含义：`0` 通过；`1` 存在 error（阻断）；适配层 `--report-only` 下恒为 0，仅供取报告。台账的 `--strict` 只在周检用（把陈旧与缺报也算失败）。

分档不改变判定强度：每一档内部都是全量判定、失败即阻断；跳过的阶段在输出与报告里标 `SKIP` / `skippedStages`。**一份「跳过 12 个阶段」的 PASS 和一份「全跑了」的 PASS 不是同一个结论**，所以档位必须写进报告。

---

## 6. 常见误读（每条都被真实踩过）

| 误读 | 实际 |
| --- | --- |
| 「索引就是状态」 | 索引是事件日志的**投影**，可重建；真相是 append-only 的 journal |
| 「回执写 completed 就算完成」 | 回执必须有验收结论与门禁结果，缺一组即不成立（`docs/receipt-contract.md`） |
| 「V15 在 checks.py 里」 | V15（适配层合规）实现在 `conformance/adapter/run_adapter.py`，子码 A1–A10 |
| 「本地绿了 CI 就绿」 | 两者的改动集来源不同：CI 用 `--changelog-base` 比对基线，本地默认读工作区 |
| 「examples 是给人看的」 | 它是接入 Agent 抄的模板，所以必须可运行——这正是 2.2.2 修过的 P0 |
| 「护栏越多越安全」 | 每条护栏都写了它拦不住什么（`conformance/guard-registry.json` 的 `limit`）；不看 limit 会高估覆盖面 |
| 「接完就完事了」 | 接入结论是快照。不往 `compliance/reports/` 回传，看板上就是「缺报」；一周无新报告即「陈旧」——门禁停了不会自己报错 |
| 「看板上写绿就是绿」 | 台账是派生视图，`V19` 要求它逐字段等于收件箱重算结果；且它只证明「某提交上有一份形状合法的通过结论」，不证明报告未被伪造 |
| 「缺报大概是没配好吧」 | 缺报是这一层最重的信号：清单里登记了却没有任何合法报告，等于「这个仓最近没自证过」 |
| 「R2 我也能自己签」 | R2 交付进入 `completed` 必须有 `node: final-review` 且 `approverKind: human` 的审批记录，签发人还不得是该任务验收结论的出具方（INV-29）；附条件通过必须带 `validUntil` |
| 「我一个人开发，终审这条没法满足」 | 能满足，但要显式降级：声明 `reviewIndependence: self` 并给 `soloAttestation`（冷却期不低于 `soloReviewFloor` 且实际间隔不短于声明值、签后重跑、R2 写回滚方案）。一律禁止自签的结果不是更严，而是把 R2 标成 R1 或干脆不写终审 |
| 「小团队就填 independent 吧」 | `self` 的含义是「没有第二个人」，不是「懒得找人」。签发人与结论出具方是同一个 `by` 就该填 `self`；声明 independent 而实际自签，按谎报拒绝（INV-29） |
| 「模型是谁不重要」 | R2 回执必须带可解析的 `modelIdentityRef`（INV-30）；悬空引用与没填同罪——查不动和查错人一样坏 |
| 「分歧先记着，单子先收」 | 交接件有 `disputes` 而无 `resolution` 时任务不得 `completed`（INV-31）；分歧只有两种去处：被裁决，或别收尾 |
| 「改个注释也跑全量」/「R2 跑 fast 就行」 | 前者浪费、后者放水：档位由 `gateProfileFloor` 定下限（INV-32），显式降档会被拦；降档只减阶段，不减判定强度 |

---

## 7. 改了东西之后

改真相源（契约、枚举、不变量、护栏）→ 跑 `python conformance/gen_docs.py` 重新生成入口件 → 改了收件箱或 `compliance/registry.json` 就跑 `python conformance/collect_reports.py` 重算台账与看板 → 跑 §5 的四条命令 → 带 CHANGELOG 提交。顺序颠倒会被闸门拦下：`V11`（CHANGELOG 同步）、`V17`（编号口径）、`V18`（入口件与真相源）、`V19`（台账与收件箱）。

---

## 8. 版本与兼容

- 版本三轴见 `schemas/versions.json`；消费端按 `contractRef` 版本分派解析，`schemaVersion` 字段已弃用。
- 兼容区间以 `versions.json` 的 `compatibility` 为准；不在区间内的接入方必须显式声明 `unknownEnumPolicy`，默认 `tolerant`。
- 框架升级是攒批的：小修与护栏增补走 patch/minor，契约破坏性变更必须走 `CONTRACTS.md` 的 RFC 流程。
