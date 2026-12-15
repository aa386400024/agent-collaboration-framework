# 术语表

> 只定义本框架里有**特定含义**的词。通用词（任务、代理、文件）按通常理解即可。
> 术语与契约字段的关系见 `CONTRACTS.md`；语义规则见 `docs/` 对应篇章。

---

## 1. 载体与文件

| 术语 | 定义 | 不要混淆 |
| --- | --- | --- |
| 任务单（task sheet） | 定义一个工作单元的 Markdown 文件，字段全部在 `frontmatter`，正文只写解释 | 不是"任务的说明书"，它本身就是契约 |
| 回执（receipt） | 执行方交回的**机读 JSON**，七组字段的字段化摘要 | 不是交付记录，也不承载正文 |
| 交付记录（delivery record） | 执行方交回的**人读 Markdown**，七组表格与证据 | 与回执同 `taskId`、两份文件、指针互引 |
| 工件（artifact） | 承载交付物正文的文件；索引与回执只存指针 | 工件正文不复制进索引 |
| 状态索引（state index） | 运行态的只读投影，`tasks[]` / `archivedTasks[]` / `projection` | 不是写面；手改即 INV-15 违规 |
| 事件日志（journal） | `journal.jsonl`，一行一条状态事件，append-only | 唯一写面，删改即篡改审计 |
| 模板（template） | `templates/` 下的骨架文件；`frontmatter` 是 schema 实例 | 模板字段必须落在 schema 定义的路径内（V9） |

---

## 2. 状态与流程

| 术语 | 定义 |
| --- | --- |
| 状态机 | 十态枚举（含冻结的 `auth-required`）与 `transitions` 迁移表 |
| 立项快照 | 任务单上的 `status` 语义：立项时的状态，**不是**运行态真相 |
| 终态 | `completed` / `failed` / `canceled` / `rejected`，不可变、不重启 |
| 冻结态 | `auth-required`：枚举保留但禁止进入，出边为空。**与 A2A 同名态语义相反**（A2A 侧是活态、可进入、后继 `working`）；桥接时必须映射为本仓的 `input-required`，不得按同名直通 |
| 迁移 | 一条 `state-event` 引起的状态变化；必须命中 `transitions`（INV-05） |
| 裸中断 | 处于 `input-required` 却没有 `waitingOn` 或 `triggerReason`（INV-07） |
| 升级（escalation） | 需要人或上游决策时的中断，必须给**至少两个**可选方案 |
| 审批节点（approval node） | 7 个必须人批的时刻：`policy-exception` / `sensitive-action` / `route-selection` / `cross-task-change` / `verdict-arbitration` / `external-release` / `final-review`（高风险交付终审，`final-review` 可由一人开发者以 `reviewIndependence: self` 自签，但必须带补偿控制） |
| 死信（dead letter） | 反复失败或达返修上限的任务隔离标记；必须同时落终态（INV-08） |
| 返修（repair） | 打回后在同一 `contextId` 下**新开任务**，不是把旧任务改回 `ready` |

---

## 3. 校验与证据

| 术语 | 定义 |
| --- | --- |
| 不变量（invariant） | 必须恒成立的结构性条件，编号 INV-01…INV-32，目在 `schemas/invariants.yaml` |
| 反例（counterexample fixture） | `conformance/fixtures/invalid/` 下的违规样例；必须触发登记的预期错误码才算通过 |
| 入口件（entry doc） | `AGENTS.md` / `CONFORMANCE.md` / `llms.txt` / `llms-full.txt`：给接入 Agent 读的最小集。后三者由 `gen_docs.py` 从真相源渲染，手改即被 V18 判为漂移 |
| 护栏 limit | 每条护栏在注册表里登记的「它拦不住什么」。只写拦得住什么会让人高估覆盖面 |
| 判级（level） | 适配层 A 码的强制级别：`must` 阻断合并，`should` 仅作建议（`--level all` 下才阻断） |
| 护栏（guard） | V1–V22 二十二类机读检查（V15 在适配层执行，其余在 `conformance/` 执行）；编号真相源是 `conformance/guard-registry.json`，与 `docs/tools.md` §8 逐值对应（由 V17 校验） |
| 出生证明（provenance） | 报告里的 `repo` / `commit` / `frameworkVersion`：这份结论属于哪个仓、哪个提交、按哪个框架版本判的。缺任一项的报告不得进台账 |
| 台账（ledger） | `compliance/ledger.json`：由收件箱重算的跨项目状态表，含 `asOf`、超龄阈值与六种状态；派生视图，V19 校验其等于重算结果 |
| 回传（report back） | 接入仓把 `run_adapter --report-json` 的产物放进 `compliance/reports/`。不回传 ≠ 绿，而是「缺报」 |
| 闸门（gate） | 一次交付前必须跑通的检查集合；本仓的闸门是 `python conformance/run.py` |
| 投影（projection） | 由事件日志重建索引的过程；`projection` 块记录 `journalPointer` / `lastEventSeq` / `rebuiltAt` |
| 重建幂等 | 同一日志重建两次，除 `rebuiltAt` 外逐字节一致（INV-15 / INV-16） |
| 占位（placeholder） | 未填真实值的证据，如命令含 `<...>`、"待执行"；INV-12 直接判违规 |
| 三级结论 | `passed` / `conditional-pass` / `rejected`，与 `finalStatus` 是两个字段 |
| 自签（solo review） | 签发人同时是验收结论出具方的终审。合法但保证等级更低：必须声明 `reviewIndependence: self` 并带 `soloAttestation`（冷却期、签后重跑、R2 回滚方案）；声明 `independent` 而实际自签按谎报拒绝（INV-29） |

---

## 4. 角色与组织

| 术语 | 定义 |
| --- | --- |
| 角色（role） | 5 值：`orchestrator` / `executor` / `reviewer` / `researcher` / `critic` |
| `human` | 决策者；**不可派发**（`nonRoutableRoles`），只出现在决策、批准、裁决记录 |
| 能力声明（agent card） | 角色可被路由的结构化声明，含能力标签、工具、资源、边界、可用性 |
| 嵌套委派 | 子任务用 `parentTaskId` 指向父任务，沿链回溯根任务 |
| 协商轮 | reviewer 与执行者在打回前的意见交换，产物为意见交接件 |

---

## 5. 版本与兼容

| 术语 | 定义 |
| --- | --- |
| 版本三轴 | `framework` / `enums` / `contracts`，登记在 `schemas/versions.json` |
| `contractRef` | 数据携带的契约引用 `urn:...:<name>:<version>`，取代已弃用的 `schemaVersion` |
| 破坏性变更 | 删字段、收窄枚举、改语义；须主版本递增并给迁移方式 |
| 准破坏性变更 | 语义未变但默认行为可能变（如 `finalStatus` 加 `canceled`），须显式声明影响 |
| `unknownEnumPolicy` | 适配层声明遇到未知枚举值的策略：`tolerant`（默认，识别为未识别并告警）或 `strict`（直接拒绝） |

---

## 6. 一句话对照

- 任务单是**要做什么**；回执是**做完了、结论是什么**；交付记录是**给人看的同一事实**；工件是**实际做出来的东西**。
- 事件日志是**写**；状态索引是**读**；投影是**从写到读**的那一步。
- 护栏查**结构**；不变量查**关系**；验收查**语义**。三者不能互相替代。
