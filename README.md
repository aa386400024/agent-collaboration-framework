# agent-collaboration-framework

> 通用多 Agent 协作框架的**规范 + 契约 + 校验**仓：角色模型、任务契约、状态机（事件溯源）、回执契约、验收口径、可靠性、上下文与记忆、安全与策略、人在环、自治循环、演进路线，以及把这些规范变成可执行闸门的校验器。
>
> 版本 2.10.0 ｜ 形态：Markdown 规范 + JSON Schema（Draft 2020-12）+ 模板 + 校验器 + 生成物 + CI + 参考实现
>
> **只读一份的话读 `AGENTS.md`**：它是接入 Agent 的唯一入口（真相源优先级、接入步骤、不许做的事）。本文件是给人看的总览。
> 本仓库**包含**契约校验器与 CI 工作流，**不含**业务运行时、编排引擎、代理调度器与项目适配层的具体取值。

---

## 1. 框架定位

多 agent 协作里真正会失控的通常不是代码，而是**契约**：谁做什么、做到什么程度算完、凭什么说做完了、卡住了找谁拍板。本框架把这四件事定义成可机读、可核对、可追溯的契约，其余全部交给接入项目。

框架回答九个问题：

| # | 问题 | 规范 |
| --- | --- | --- |
| 1 | 谁来做 | 角色、职责、边界、隔离规则 —— `docs/roles.md` |
| 2 | 做什么 | 任务单字段组与工件模型 —— `docs/task-contract.md` |
| 3 | 做到哪一步 | 十态状态机、迁移规则与事件溯源 —— `docs/state-machine.md` |
| 4 | 怎么算交付 | 七组字段回执与交付记录 —— `docs/receipt-contract.md` |
| 5 | 凭什么信 | 五类验收与三级结论 —— `docs/acceptance.md` |
| 6 | 崩了怎么办 | 可靠性、死信与事件日志 —— `docs/reliability.md`；上下文与记忆 —— `docs/context-and-memory.md` |
| 7 | 谁能拍板 | 安全与策略 —— `docs/security-and-policy.md`；人在环 —— `docs/human-in-the-loop.md` |
| 8 | 怎么自动化 | 工具契约 —— `docs/tools.md`；自治循环 —— `docs/autonomous-loop.md` |
| 9 | 接入方怎么自证合规 | 适配层机检 —— `docs/adapter-conformance.md`；策略包 —— `docs/policy-packs.md` |

框架**不**回答：项目用什么语言、用什么命令、放在哪个目录、接什么存储。这些属于适配层，见 `adapters/README.md`。

**v2.10.0 的关键变化**：让看板数据块的产出步骤**可分发**。2.9.0 把「页面读哪些字段」写成了契约，但接入方要真产出一份数据块，仍得照着 §5 的六步从零写一遍导出器——读索引、读事件日志、算欠账、算摘要、填出生证明，每一步都可能写错，写错了也没有闸门会叫。本版给出参考实现 `tools/dashboard-export.mjs` 并打通分发链路：零外部依赖（只用 Node 内置模块）、参数化到任意接入仓（`--root` / `--manifest` / `--out` / `--framework`）、出生证明**实读**（git HEAD 与 `versions.json`，不再硬编码版本号——此前硬编码的版本号会在框架升版后悄悄过期且无人察觉）。接入方两条拿法：克隆框架仓直接用，或把某个版本的契约包整目录 vendor 进自己的仓，导出器就在包的 `tools/` 下，契约包校验逐文件核对它的 SHA-256。契约面**零变更**（`dashboard-block` 仍 1.0.0），本仓**仍不产出页面**；`tools/` 已纳入 V16 中性扫描——新目录不纳入扫描等于给它开绿灯。

**v2.6.1 的关键变化**：给一次**真实破坏性变更**补上迁移窗口。2.5.0 把 `gateProfile` 从自由文本收紧为受控词表，第一次拿真实接入仓（一个 NestJS 后端仓）跑适配层，31 个阻断里 29 张是写在 2.5.0 之前的 `gateProfile: light`、1 张是 `scope.amendments` 缺 `by`、1 项是 CI 未挂 `run_adapter`——当初合法，升级那刻集体违约。修法不是去改写历史单据，而是 `contract-enums.gateProfileAliases` 的**读时别名**（`light`→`fast`、`strict`→`full`）：schema 接受、判定按映射后的档位比较、接入层计数告警。边界是硬的——别名只迁词表不迁下限，R2 写 `light` 映射成 `fast` 照样低于 `full` 下限，反例 `alias-below-floor.md` 钉住这件事。同一版还修了 `contract_of_ref`：一次 `$id` 升版曾让 33 处历史引用变成「无法推断契约类型」，现在精确匹配失败会退到同一契约族，校验仍用当前 schema——放宽的是「这是哪种契约」，不是合规判定。

**v2.6.0 的关键变化**：让终审在**一人开发**下也能用，而不是一句「必须有人复核」把人卡死在门口。`approval` 1.2.0 新增 `reviewIndependence`（independent / self）与 `soloAttestation`，INV-29 随之从「一律禁止自签」改成「自签可以，但必须显式降级并带可判的补偿控制」：冷却期不得低于 `soloReviewFloor[riskClass]`（R1 4h / R2 24h）且**结论事件到签署的实际间隔不得小于声明值**、签后必须重跑门禁、R2 自签还必须写回滚方案；声明 `independent` 却实际自签，按谎报拒绝。这样改的理由很直接：**不可满足的约束不会被遵守，只会被绕过**——一律禁止自签，结果是把该标 R2 的标成 R1，或者干脆不写终审记录。自签不是「通过」，它是较低保证等级的一种合法状态，照实写下来比假装独立更有用。新增 `docs/solo-review.md` 把边界逐条写清。

**v2.5.0 的关键变化**：把「人的位置」与「模型的身份」这两条最容易被含糊过去的链补成机检。① **final-review 终审节点**（`approval` 1.1.0 新增 `approverKind`）：R2 交付进入 `completed` 必须有一条人工终审记录，终审人不得是该任务验收结论的出具方，附条件通过必须带 `validUntil`（INV-29）；② **模型身份契约**（`model-identity` 1.0.0，回执新增 `modelIdentityRef`）：R2 回执必须绑定可解析的模型身份——供应商、模型标识、版本、部署形态各占一个字段，悬空引用等于没有身份（INV-30）；③ **未消解分歧不得收尾**：交接件有 `disputes` 而无 `resolution` 时，同一任务不得 `completed`（INV-31）；④ **门禁分档**：`gateProfile` 从自由文本收紧为受控词表（fast / standard / full），显式声明不得低于 `gateProfileFloor[riskClass]`（INV-32），`run.py` 新增 `--profile` 与 `--with-adapter`，并新增 **V20（门禁分档完备）**——新增检查却忘了分档会直接让闸门失败。不变量从 28 条扩到 **32 条**，新增 1 份契约，其余变更为向后兼容的加法。

**v2.2.0 的关键变化**：把半个月实跑暴露的四处缺口收口——① scope 冻结后有了**受审计的原地追加通道**（`scope.match` 显式匹配语义 + `scope.amendments` 只增不减留痕 + `supersedeScope` 重签发范围关系）；② 校验器从"只校框架自身"扩展到**能校适配层真实数据**（`adapter-manifest` 清单 + `conformance/adapter` 入口 + `verified`/`rejected` 事件的 `payload.verdict` 条件必填）；③ `policyRefs` 从散文引用升级为**可执行策略包**（`policy-pack`）；④ 依赖钉版本（`requirements.txt`），干净环境可复现同一组数字。不变量从 23 条扩展到 28 条，新增 2 份契约，旧任务单与旧索引全部向后兼容。

**v2.1.0 的关键变化**：在 v2.0.0 的"必须过闸"基础上，新增风险分级（R0/R1/R2）、任务取代闭包、上游取代后的依赖转接、六段周期时间观测与执行器心跳会话；`task-sheet` 1.2.0、`task-state-index` 1.2.0、`executor-session` 1.0.0 同步落地，不变量从 16 条扩展到 21 条。所有新增字段均为可选，旧任务缺省按 R1、旧索引缺省 `timing` / `dependencyResolutions` 视为未观测。

---

## 1.1 与同类项目的分工（不是竞品对照表）

| 项目 / 标准 | 规范层 | 契约层（机读） | 一致性套件 | 编排运行时 | 与本仓的关系 |
| --- | --- | --- | --- | --- | --- |
| **本仓（ACF）** | 有（18 篇 + 32 条不变量） | 有（18 份契约 schema + 枚举真相源） | 有（`run.py` + `run_adapter` + `collect_reports` + 反例登记表） | **不做**（`NON-GOALS.md`） | — |
| A2A Protocol / A2A TCK | 有（协议规范） | 有（agent card） | 有（TCK，按 MUST / SHOULD / MAY 分级） | 不做 | 互操作标准；本仓 A 码分级借鉴其 `--level must` 的判级方式 |
| OpenWOP | 有 | 有（工作流契约） | 有 | 不做 | 其 `llms.txt` / `llms-full.txt` 是「规范即指令」的落法，本仓按同样思路生成入口件 |
| Agent Orchestra Protocol | 有（8 契约，每条带 honest limit） | 部分 | 有（CONFORMANCE 映射表 + 故障注入 gate） | 部分 | 与本仓最像；本仓的「每条护栏写 limit」与「变异测试」参考其做法 |
| CHAP | 有（core + profiles 分层） | 部分 | 开发中 | 不做 | 分层写法参考：Core 必读 + 按需 profile |
| LangGraph / CrewAI / ADK | 无（工程文档） | 无 | 无 | **有** | 互补层：它们解决「怎么跑」，本仓解决「凭什么说跑完了」 |

本仓的定位差异只有一句：**把「谁做、做到哪算完、凭什么说做完了、卡住找谁」写成机读契约，并用闸门证明契约生效**；编排与调度交给平台，不在这里重复一遍。

---

## 2. 三层模型

| 层 | 位置 | 内容 | 谁维护 |
| --- | --- | --- | --- |
| **规范层** | 本仓库 `docs/` | 语义规则、不变量、边界 | 框架维护者 |
| **契约层** | 本仓库 `schemas/` `templates/` | 机读 schema、枚举真相源、模板 | 框架维护者 |
| **适配层** | 各接入项目 | 项目标识、目录映射、工具与闸门命令、策略锚点、版本区间 | 接入项目 |

- 规范层说：任务单必须有 `baselineRef` 这个版本锚点；
- 契约层说：`baselineRef` 是字符串，`status` 只能取枚举里的十个值；
- 适配层说：本项目的版本锚点取哪个版本控制标识，闸门命令是什么。

**硬不变量**：通用层契约面（`schemas/`、`templates/`、`examples/`、`adapters/`、`docs/`、`tools/` 与根治理件）不出现任何项目特定取值。项目标识、目录布局、工具链命令、锁文件名、本机绝对路径一律只允许出现在适配层；`examples/` 与 `conformance/fixtures/` 只用中性占位。
>
> 这条规则自 v2.2.2 起由 **V16（通用层中性占位）** 机检兜底：判据以**形态**为主（具体项目目录布局、工具链命令、本机绝对路径、`<owner>__<repo>@<commit>` 形式的真实回传实例），另保留一份**已知标识的兜底名单**（N-01）——名单只能拦住已经泄漏过一次的名字，它不是判据，`limit` 写在 `conformance/neutrality-rules.json` 里；`reviews/` 与 `CHANGELOG.md` 作为历史证据与发版记录不参与扫描——把真实数字与接入方名称从证据里抹掉，等于销毁证据。

---

## 3. 目录导览

```text
agent-collaboration-framework/
├── README.md                  # 本文：定位、三层模型、导览、快速上手
├── CHANGELOG.md               # 语义化版本记录（版本闸门会校验）
├── CONTRACTS.md               # 契约清单、真相源表、变更流程
├── GLOSSARY.md                # 术语表：任务单/回执/交付记录/投影/死信/不变量…
├── QUICKSTART.md              # 10 分钟接入路径
├── NON-GOALS.md               # 非目标清单：明确不做的事与替代路径
├── CODEOWNERS                 # 契约、校验器、台账与证据的责任人（单人 owner 的现实写在文件头）
├── CONTRIBUTING.md            # 参与方式：先反例后条款、改真相源再重生成、本地验收命令
├── SECURITY.md                # 安全面与报障路径：契约被绕过、门禁被静默关掉、供应链
├── requirements.txt           # 校验器依赖的兼容区间（不钉补丁号，理由写在文件里）
├── pyproject.toml            # python 支持区间与 lint 口径的唯一真相源（不发布到 PyPI）
├── .editorconfig              # 换行/编码口径，与 .gitattributes 一致
├── LICENSE                    # MIT License（版权人 Zoran, 2026）
├── AGENTS.md                  # 接入 Agent 的唯一入口（真相源优先级 / 接入步骤 / 禁止项 / 验收命令）
├── CONFORMANCE.md             # 条款 → 执行点 → 反例的机检映射表（生成物，勿手改）
├── llms.txt                   # 一页索引：读什么、按什么顺序、哪些话是命令（生成物）
├── llms-full.txt              # 规范合订本：各篇章节骨架 + 可判定条款（生成物）
├── .github/workflows/contracts.yml  # CI：每次 push/PR 跑契约闸门
├── docs/                      # 规范正文（19 篇 + RFC）
│   ├── roles.md               # 角色模型、隔离规则与能力声明
│   ├── task-contract.md       # 任务单字段组、工件模型、单载体原则
│   ├── state-machine.md       # 状态枚举、迁移表、事件溯源与投影
│   ├── receipt-contract.md    # 回执七组字段与交付记录分工
│   ├── acceptance.md          # 五类核对、脚本化分界、三级结论
│   ├── reliability.md         # 租约、重试、死信、事件日志、崩溃恢复
│   ├── context-and-memory.md  # 上下文隔离与记忆分层
│   ├── security-and-policy.md # 权限、策略与审计链
│   ├── human-in-the-loop.md   # 人在环模式、升级消息与审批节点
│   ├── tools.md               # 工具类别、声明结构、权限收口、V1–V21 护栏
│   ├── autonomous-loop.md     # 环上循环、返修限次、死信、夜间交付包
│   ├── evolution.md           # 四级演进路线与仓库边界
│   ├── dashboard-contract.md  # 看板数据块：静态可视化页面的数据来源与区块规则
│   └── rfc/
│       └── RFC-0001-event-sourced-state.md  # 为什么改用事件溯源
├── schemas/                   # JSON Schema（Draft 2020-12）与真相源
│   ├── task-sheet.schema.json          # 1.4.1 任务单（frontmatter 即实例）
│   ├── task-state-index.schema.json    # 1.3.0 状态索引（日志的投影）
│   ├── executor-session.schema.json    # 1.0.0 执行器会话心跳
│   ├── state-event.schema.json         # 1.1.0 状态事件（唯一写面）
│   ├── receipt.schema.json             # 1.1.0 机读回执（含 modelIdentityRef）
│   ├── escalation.schema.json          # 1.0.0 升级消息
│   ├── approval.schema.json            # 1.2.0 审批记录（含 final-review 终审）
│   ├── delivery-package.schema.json    # 1.1.0 夜间交付包
│   ├── tool-contract.schema.json       # 1.1.0 工具声明（8 类）
│   ├── tool-audit-event.schema.json    # 1.0.0 工具调用审计事件
│   ├── agent-card.schema.json          # 1.3.0 能力声明（含门禁保障与模型身份引用）
│   ├── review-handover.schema.json     # 1.2.0 意见交接件
│   ├── protocol-view.schema.json       # 1.0.0 协议视图
│   ├── adapter-manifest.schema.json    # 1.2.0 适配层清单（含 conformance.ci 门禁取证 / roleBindings / policyAnchors）
│   ├── adapter-report.schema.json       # 1.1.0 适配层报告（回传契约：出生证明 + 结论 + 人工项）
│   ├── policy-pack.schema.json         # 1.1.0 策略包（可执行项目级断言 + exemptions 豁免登记）
│   ├── model-identity.schema.json      # 1.0.0 模型身份（供应商 / 版本 / 部署形态）
│   ├── dashboard-block.schema.json     # 1.0.0 看板数据块（八核心区块 + 六能力区块 + 欠账判定）
│   ├── contract-enums.json             # 枚举与标识模式真相源（非 Schema）
│   ├── invariants.yaml                 # 32 条不变量的规范目录
│   └── versions.json                   # 三轴版本：framework / enums / contracts
├── templates/                 # 模板骨架（frontmatter 全量承载字段）
│   ├── task-sheet.template.md
│   ├── tool.template.md
│   ├── agent-card.template.md
│   ├── review.template.md
│   ├── receipt.template.md    # 人读交付记录
│   └── receipt.template.json  # 机读回执
├── tools/                     # 参考实现（构建期跑一次，不是运行时；随 tag 分发，接入方可 vendor）
│   └── dashboard-export.mjs   # 看板数据块导出器：零依赖 + 参数化 + 出生证明实读
├── adapters/                  # 适配层规范（只定义映射项，不含取值）
│   └── README.md
├── examples/                  # 中性占位样例（全部过 schema 校验）
│   ├── adapter-demo/          # 最小可跑闭环：1 张任务单 + 6 条事件 + 1 份回执 + 1 个策略包 + 投影索引
│   │   ├── worklog/           # task-sheet-EX-301.md 与 records/receipt-EX-301.json
│   │   ├── state/             # journal.jsonl 与由它投影出的 task-state-index.json
│   │   └── policies/          # demo-governance.policy.json
│   ├── example-task-state-index.json
│   ├── example-state-event.json
│   ├── example-tool-contract.json
│   ├── example-tool-audit-record.json
│   ├── example-agent-card.json
│   ├── example-executor-session.json
│   ├── example-review-handover.json
│   ├── example-protocol-view.json
│   ├── example-receipt.json
│   ├── example-escalation.json
│   ├── example-approval.json
│   ├── example-delivery-package.json
│   ├── example-adapter-manifest.json
│   └── example-policy-pack.json
├── compliance/                # 跨项目合规台账（回传的落点，非通用层）
│   ├── registry.json          # 准入清单：只有登记在这里的仓才进榜
│   ├── reports/               # 报告收件箱：接入仓 CI 回传的 adapter-report.json
│   ├── ledger.json            # 生成物：由收件箱重算的台账（V19 校验，勿手改）
│   └── DASHBOARD.md           # 生成物：人读看板（V19 校验，勿手改）
├── reviews/                   # 架构审查报告与机械核对证据（非规范正文，不计入 docs 篇数）
│   ├── 2026-11-16-架构审查与企业级优化方案.md
│   ├── 2026-11-16-缺陷闭环台账.md   # 26 条缺陷逐条证据与归属
│   └── evidence/              # 审查脚本与原始输出
└── conformance/               # 契约校验器（本仓的可执行部分）
    ├── run.py                 # 入口：静态检查 + fixtures + 不变量 + CHANGELOG 闸门
    ├── gen_docs.py            # 从真相源渲染 AGENTS 之外的入口件（CONFORMANCE / llms / llms-full）
    ├── checks.py              # V1–V21 检查实现（V15 在适配层）与 32 条不变量求值
    ├── acf_core.py            # schema 注册表、frontmatter/journal 加载器
    ├── state_projection.py    # 事件日志 → 状态索引的纯函数投影
    ├── rebuild_index.py       # 投影重建 CLI
    ├── ledger.py              # 台账口径的唯一实现：收件箱 → 台账 → 看板（CLI 与 V19 共用）
    ├── collect_reports.py     # 台账入口：收报告 / 重算 / --check 防漂移 / --strict 周检
    ├── expected.json          # 52 个反例的预期错误码
    ├── guard-registry.json    # 护栏编号真相源（V1–V21），V17 逐值比对文档与代码
    ├── neutrality-rules.json  # V16 的判据数据：项目标识 / 目录布局 / 工具链命令 / 绝对路径
    ├── adapter/               # 适配层合规入口：A 码分级（must / should）、JUnit / HTML 报告、CI 挂载取证
    ├── tests/                 # 单测 + 变异测试：锁定易回归判定，并验证「挖掉某条判定会被抓到」
    ├── README.md              # 校验器用法、fixtures 约定、新增检查流程
    └── fixtures/              # valid/ 与 invalid/ 两类可执行样例
```

阅读顺序建议：`AGENTS.md` → `QUICKSTART.md` → `docs/roles.md` → `docs/task-contract.md` → `docs/state-machine.md` → `docs/receipt-contract.md` → `docs/acceptance.md`；其余按需查阅。

---

## 4. 快速上手

### 4.1 跑一次闸门（30 秒）

```bash
python conformance/run.py            # 全量（= --profile full）：静态检查 + fixtures + 不变量
python conformance/run.py --profile fast      # 低风险档（R0：文档/注释类改动，只跑结构面与 fixtures）
python conformance/run.py --profile standard  # 中风险档（R1：普通实现/修复）
python conformance/run.py --with-adapter      # 追加适配层校验：A 码纳入同一份计数与退出码
python conformance/run.py --verbose  # 打印每一项，含通过项
python conformance/run.py --changelog-gate  # 本地提交前：读工作区改动，改规范面必须同带 CHANGELOG
python conformance/run.py --changelog-base origin/<base>  # CI 用：与基线比对改动集（本地复现用 HEAD~1；基线==HEAD 会被判「基线无效」）
python conformance/run.py --report-json out.json      # 结构化结果：CI 归档 / 趋势对比 / 回传（含 profile 与 skippedStages）
python -m unittest discover -s conformance/tests -v  # 校验器单测
python conformance/gen_docs.py       # 改完真相源后重生成入口件（不改就漂移，V18 会拦）
python -m conformance.adapter.run_adapter --manifest examples/example-adapter-manifest.json --root .  # 适配层合规（仓内可直接跑通）
python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --level must \
  --report-json r.json --report-junit r.xml --report-html r.html   # 接入验收：报告即凭证
python conformance/collect_reports.py         # 跨项目台账：收件箱 → ledger.json + DASHBOARD.md
python conformance/collect_reports.py --check # 防漂移：仓内台账/看板必须等于收件箱重算结果（V19 同口径）
python conformance/collect_reports.py --strict  # 周检：陈旧 / 缺报 / 非法 / 未登记一并算失败
```

分档只决定**跑哪些阶段**，不改变判定强度：每一档内部都是全量判定、失败即阻断，跳过的阶段在输出与报告里显式标注 `SKIP` 与 `skippedStages`——「没跑」必须看得见，不能等于「通过了」。档位表在 `conformance/tiers.json`，完备性由 V20 守着。

依赖只有 python（支持区间 `>=3.11, <3.14`，CI 跑 3.11/3.12/3.13 矩阵）与 `jsonschema`、`pyyaml`，区间写在 `requirements.txt`：`pip install -r requirements.txt` 装得上的是**区间内最新**的一组版本，不是某一次的历史版本——所以「装完就复现同一组数字」只在同一份锁文件下成立：CI 每次运行都把实际装到的版本归档为 `deps.lock.txt`（artifact，随 run 保留），要复现某次结论就按那份锁文件装。**区间不钉补丁号**：钉死补丁会在本地与 CI 之间制造假红（某个补丁没有新 python 的预编译包时，装不上的是环境，不是契约）。闸门输出的三类数字是本仓的交付证据：**检查项总数**、**失败项**、**fixtures 通过数**。

### 4.2 接入一个项目

0. 先让仓内的示例闭环跑绿，再换自己的取值——`python -m conformance.adapter.run_adapter --manifest examples/example-adapter-manifest.json --root .` 应为 `0 error`；三件套（清单 / 状态面 / 单据）都在 `examples/adapter-demo/`，见 `QUICKSTART.md` §1；
1. 读 `docs/roles.md`，确认角色分工与验收独立性要求；
2. 按 `adapters/README.md` 声明八类映射项，并落成 `adapter-manifest` 清单（形状见 `examples/example-adapter-manifest.json`，可运行数据见 `examples/adapter-demo/`）；清单是框架侧能读到的唯一落地声明，未声明的能力按 `unsupported` 处理；
3. 复制 `templates/task-sheet.template.md` 立项，`frontmatter` 即 schema 实例；
4. 复制 `templates/receipt.template.md`（人读）与 `templates/receipt.template.json`（机读）；
5. 每次状态变化向 `state/journal.jsonl` 追加一条事件，用 `python conformance/rebuild_index.py` 重建索引；
6. 按 `docs/acceptance.md` 五类核对验收，按 `docs/receipt-contract.md` 七组字段回收；
7. 把 `python conformance/run.py --changelog-base origin/<base>` 与 `run_adapter --level must` 都挂进 CI，并在清单的 `conformance.ci` 里声明 workflow 路径——**声明「已挂 CI」不算数，A8 只认文件**。
8. **把报告回传**：CI 里把 `--report-json` 的产物放进框架仓的 `compliance/reports/`，并确认 `compliance/registry.json` 有你这一行。一次性接入不等于持续合规：没有回传，看板上就是「缺报」，而不是「绿」。细则见 `docs/compliance-ledger.md`。

### 4.3 单个任务的最小闭环

```text
backlog ──► ready ──► submitted ──► working ──►（回执）submitted ──► completed
                                        │                     └──► rejected
                                        └──► input-required ──► working
```

闭环五步：立项（`backlog` → `ready`）、派发（`ready` → `submitted`）、开工（`submitted` → `working`）、回执（`working` → `submitted`）、验收（`submitted` → `completed` 或 `rejected`）。每一跳都写一条 `state-event`，索引只是它的投影，详见 `docs/state-machine.md` §8。

### 4.4 一次交付必须留下什么

- 一张**任务单**（frontmatter 字段齐全、契约明确）；
- 一份**交付记录**（人读七组表格）；
- 一份**回执**（机读 JSON，与交付记录同 `taskId`、指针互引）；
- 一条**事件日志记录**与由它重建的**状态索引**；
- 可复现的**闸门证据**（命令、退出码、数字）。

---

## 5. 契约与校验

| 契约 | Schema | 校验对象 |
| --- | --- | --- |
| 任务单 | `schemas/task-sheet.schema.json` | 任务单 frontmatter（单载体原则） |
| 状态索引 | `schemas/task-state-index.schema.json` | 运行态指针、归档指针、投影元信息、依赖转接、周期时间 |
| 状态事件 | `schemas/state-event.schema.json` | 事件日志的每一行 |
| 执行器会话 | `schemas/executor-session.schema.json` | ack / heartbeat / progress / cancel / terminal 心跳 |
| 回执 | `schemas/receipt.schema.json` | 机读回执（七组字段） |
| 升级消息 | `schemas/escalation.schema.json` | 中断时提交的升级消息 |
| 审批记录 | `schemas/approval.schema.json` | 7 个审批节点的决策（含 final-review 终审） |
| 交付包 | `schemas/delivery-package.schema.json` | 夜间循环结束的汇总 |
| 工具声明 | `schemas/tool-contract.schema.json` | 8 类工具、授权角色、副作用 |
| 审计事件 | `schemas/tool-audit-event.schema.json` | 每次工具调用 |
| 能力声明 | `schemas/agent-card.schema.json` | 角色、能力、工具、可用性 |
| 意见交接件 | `schemas/review-handover.schema.json` | 协商轮意见与裁决 |
| 协议视图 | `schemas/protocol-view.schema.json` | 状态映射与任务视图 |
| 适配层清单 | `schemas/adapter-manifest.schema.json` | 目录映射、状态面、工具与角色、门禁、策略包、能力支持度 |
| 适配层报告 | `schemas/adapter-report.schema.json` | 回传契约：出生证明（repo / commit / frameworkVersion）+ 结论与计数 + 人工核验项 |
| 策略包 | `schemas/policy-pack.schema.json` | 项目级可执行断言（范围完整性、门禁完整性、字段存在性、风险下限） |
| 模型身份 | `schemas/model-identity.schema.json` | 供应商、模型标识、版本、部署形态、准入口径；回执与能力声明以 `modelIdentityRef` 指向它 |
| 看板数据块 | `schemas/dashboard-block.schema.json` | 静态可视化页面的唯一数据源：八个核心区块恒在、六个能力区块由 `capabilities` 一一控制、欠账判定带依据与出处、数据块自带出生证明（仓 / 提交 / 索引摘要 / eventSeq 对账） |

`schemas/contract-enums.json` 是跨契约枚举与标识模式的**唯一真相源**：schema 里的 `enum` / `pattern` 是它的镜像，由 V14 逐值比对；`schemas/versions.json` 是版本的**唯一真相源**，由 V12 校验三轴一致；`schemas/invariants.yaml` 是不变量的**规范目录**，与 `conformance/checks.py` 的 32 条实现一一对应。

三条通用规则：

1. **字段可扩展，不删除既有字段**。新增能力以附加字段承载，既有字段语义与必填性保持稳定。
2. **单载体**。任务单、工具声明、能力声明、意见交接件的字段只存在于 frontmatter；正文只写解释，冲突以 frontmatter 为准。
3. **开放对象**。schema 的 `additionalProperties` 允许附加字段，但不得借它回填运行态字段或绕开校验。

---

## 6. 护栏与不变量

21 类机读护栏（V1–V21，逐条说明见 `docs/tools.md` §8，编号真相源是 `conformance/guard-registry.json`）：任务单契约、状态平面、工件指针、相对链接、编码、工具契约、其余契约族、不变量、模板漂移、README 覆盖、CHANGELOG 同步与顺序、版本三轴、事件日志重放幂等、枚举镜像、适配层合规、通用层中性占位、护栏编号自洽、对外入口自洽、合规台账自洽、门禁分档完备。

**每条护栏都在注册表里写了 `limit`（它拦不住什么）**，`CONFORMANCE.md` 第 2 节会把这张表原样列出来。只写拦得住什么，读者就会以为覆盖面比实际更大——这是护栏类文档最常见的失真方式，比写漏更糟。

最后五条是**护栏自身的护栏**：V16 管「通用层有没有悄悄混进某个项目的取值」，V17 管「编号口径有没有再次分裂成三套」，V18 管「对外入口件有没有与真相源脱钩」（`CONFORMANCE.md` / `llms.txt` / `llms-full.txt` 由 `gen_docs.py` 渲染，手改即失败；`AGENTS.md` 的版本、路径、命令必须真实存在），V19 管「跨项目台账与看板有没有与收件箱脱钩」（`compliance/ledger.json` 与 `DASHBOARD.md` 必须等于重算结果，未登记回传必须为零），V20 管「门禁分档有没有漏分」（新增一个检查阶段却忘了登记档位，它就会只在本人本地跑、在 CI 里从不跑，而「CI 绿」仍然成立）。判据写进代码而不是写进 README 的原因很朴素——规则自己不被闸门覆盖，是最容易被第一个读者指出的自相矛盾。

V19 刻意**不判「必须全员绿」**：台账记录的是真实状态，红与陈旧是合法状态（要修的是接入方，不是把台账改绿）。健康度由 `collect_reports.py --strict` 在周检里判，判定权留在 CI——这样框架仓的日常闸门不会被别人的红拖死，而周检又不会对「没人回传」失明。

32 条不变量（`schemas/invariants.yaml`）：v2.0.0 的 16 条覆盖任务单必填、状态词汇、迁移史、终态闭合、迁移合法、时间单调、中断可决断、死信隔离、依赖无环、归档只收终态、三方一致、证据无占位、结论与范围一致、非通过原因、索引投影忠实、日志唯一单调；v2.1.0 新增 5 条：风险分级可判定、取代关系双向闭合、上游被取代时依赖转接、周期时间单调、执行器会话心跳自洽；v2.1.0 未发版批次再增 2 条：交付门禁不可绕过（INV-22）、远端保护缺失时降级不真空（INV-23）；v2.2.0 新增 5 条：scope 原地追加只增不减（INV-24）、重签发必须声明范围关系（INV-25）、scope 匹配语义与条目形式一致（INV-26）、验收与驳回事件必须携带机读结论（INV-27）、索引追加次数与任务单一致（INV-28）；v2.5.0 新增 4 条：高风险交付必须由人终审（一人开发可自签但须显式降级并带补偿控制，INV-29）、高风险交付必须绑定可解析的模型身份（INV-30）、未消解分歧不得收尾（INV-31）、显式门禁档不得低于风险档（INV-32）。

**每条不变量都必须有反例**：`conformance/fixtures/invalid/` 下的反例由 `conformance/expected.json` 给出预期错误码。三个数字容易对不上，这里先说清口径：**52 = `expected.json` 的登记条目数**（一条可以覆盖一个目录里的多个文件），**28 = `fixtures/invalid/` 的分组目录数**（目录型反例以 `/` 结尾），**70 = fixtures 总数 = 18 个正例 + 52 个反例**。反例不触发预期错误即视为护栏失效——这比"正例全绿"更能证明闸门真的在工作。校验器自身的关键判定（`if/then` 空真、枚举镜像、投影确定性、反例登记完整性、仓外输出）由 `conformance/tests/` 的单测锁定；更进一步的一层是 `tests/test_mutation.py` 的**变异测试**——把 schema 校验、某条不变量求值、中性占位扫描分别挖掉，断言对应反例集必须随之失守。它回答的问题比覆盖率更直接：**少了这条判定，有没有人发现。**

---

## 7. 版本与兼容性

- 版本三轴：`framework`（本仓整体）、`enums`（枚举真相源）、`contracts`（每份 schema 的 `$id` 版本），全部登记在 `schemas/versions.json`。
- 契约版本随数据下发（`contractRef`），消费端按版本分派解析；`schemaVersion` 字段已弃用。
- 通用层承诺**只增不删**；删除字段、收窄枚举或改变语义属准破坏性 / 破坏性变更，须在 `versions.json` 的 `breakingIn` 与 `CHANGELOG.md` 同时写明。
- 适配层必须声明 `unknownEnumPolicy`（`tolerant` / `strict`），默认 `tolerant`：读到未知枚举值按未识别处理并告警，不猜测、不静默丢弃。

---

## 8. 边界声明

- 本仓库是**规范 + 契约 + 校验**，不是运行时：不提供代理调度器、编排引擎与业务实现。
- 本仓库**包含**契约校验器（`conformance/`）与 CI 工作流（`.github/workflows/contracts.yml`）；v1.4.0 所称"不含运行时代码、CI 配置与依赖清单"自 2.0.0 起不再成立。
- 本仓库**厂商中立**：不绑定任何模型厂商、编排框架、协议实现；协议映射以 `schemas/protocol-view.schema.json` 表达。
- 本仓库**与任何业务无关**：不含业务实体、业务规则、业务数据与项目路径。
- 规范变更走 `docs/rfc/` 的 RFC 流程；契约与校验器变更走 `CONTRACTS.md` 的变更流程。

---

## 9. 治理件

| 文件 | 作用 |
| --- | --- |
| `AGENTS.md` | 接入 Agent 的唯一入口：真相源优先级、接入七步、禁止项、验收命令、常见误读 |
| `CONTRACTS.md` | 契约清单、真相源表、版本与变更流程、Core / 按需分层、新增护栏与反例的硬规定 |
| `GLOSSARY.md` | 术语定义（任务单、回执、交付记录、投影、死信、不变量、出生证明、台账…） |
| `QUICKSTART.md` | 10 分钟接入路径与最小闭环 |
| `CODEOWNERS` | 契约、校验器、治理件的责任人 |
| `CONFORMANCE.md` | 32 条不变量 → 执行点 → 反例的映射表（生成物，同时充当接入验收清单） |
| `llms.txt` / `llms-full.txt` | 给 Agent 的一页索引与合规合订本（生成物） |
| `compliance/registry.json` | 台账准入清单：哪些仓的回传被承认、多久算陈旧 |
| `compliance/DASHBOARD.md` | 跨项目合规看板（生成物，V19 校验），一眼看出「谁上周是绿的」 |
| `docs/compliance-ledger.md` | 回传契约、台账口径、状态判定与健康度分档（含它证明不了什么） |
| `docs/model-identity.md` | 模型身份与产物溯源：为什么 R2 回执必须引用它，以及它证明不了什么 |
| `docs/solo-review.md` | 一人开发下的终审：自签的声明、补偿控制、判定顺序与它证明不了什么 |
| `conformance/README.md` | 校验器用法、V1–V21 错误码、fixtures 约定、新增检查流程、单测与 V4 覆盖边界 |
| `NON-GOALS.md` | 非目标清单：11 项明确不做的事、边界与替代路径 |
| `reviews/2026-11-16-缺陷闭环台账.md` | 审查 26 条缺陷的逐条闭环证据与残留归属 |
| `docs/rfc/RFC-0001-event-sourced-state.md` | 状态平面改为事件溯源的决策记录 |
| `docs/private-repo-branch-guard.md` | 私有仓 / 服务端分支保护不可用时，如何用「事前准入 + 事后对账」两层满足 INV-22 / INV-23（含判定口径、时间边界与基线策略） |

---

## 10. 许可

本框架以 [MIT License](LICENSE) 发布，版权人 Zoran（2026）。接入项目在适配层保留各自许可；通用层规范、schema、模板与校验器的使用、修改与再分发遵循 `LICENSE`。
