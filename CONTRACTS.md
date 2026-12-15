# 契约清单与变更流程

> 本文件回答三件事：**有哪些契约**、**每份契约的真相源在哪**、**改契约要走什么流程**。
> 机读真相源：`schemas/versions.json`（版本三轴）｜`schemas/contract-enums.json`（枚举与模式）｜`schemas/invariants.yaml`（不变量）
> 校验入口：`python conformance/run.py`（详见 `conformance/README.md`）

---

## 1. 契约清单

| 契约 | Schema | 版本 | 载体 | 主要消费方 |
| --- | --- | --- | --- | --- |
| 任务单 | `schemas/task-sheet.schema.json` | 1.4.1 | Markdown frontmatter | 编排者、执行者、reviewer |
| 状态索引 | `schemas/task-state-index.schema.json` | 1.3.0 | JSON（投影） | 全体、仪表盘 |
| 状态事件 | `schemas/state-event.schema.json` | 1.1.0 | JSON Lines | 单写者、重建器 |
| 执行器会话 | `schemas/executor-session.schema.json` | 1.0.0 | JSON（运行态观测） | 编排者、执行器、回收器 |
| 回执 | `schemas/receipt.schema.json` | 1.1.0 | JSON | reviewer、审计 |
| 升级消息 | `schemas/escalation.schema.json` | 1.0.0 | JSON | 编排者、人 |
| 审批记录 | `schemas/approval.schema.json` | 1.2.0 | JSON | 审批人、审计 |
| 交付包 | `schemas/delivery-package.schema.json` | 1.1.0 | JSON | 人（晨间验收） |
| 工具声明 | `schemas/tool-contract.schema.json` | 1.1.0 | Markdown frontmatter / JSON | 工具层 |
| 审计事件 | `schemas/tool-audit-event.schema.json` | 1.0.0 | JSON | 审计 |
| 能力声明 | `schemas/agent-card.schema.json` | 1.3.0 | Markdown frontmatter | 编排者（路由） |
| 意见交接件 | `schemas/review-handover.schema.json` | 1.2.0 | Markdown frontmatter / JSON | 协商轮参与方 |
| 协议视图 | `schemas/protocol-view.schema.json` | 1.0.0 | JSON | 外部协议适配 |
| 适配层清单 | `schemas/adapter-manifest.schema.json` | 1.2.0 | JSON | 接入项目、框架升级评估 |
| 适配层报告 | `schemas/adapter-report.schema.json` | 1.1.0 | JSON | 框架侧台账（`compliance/`）、接入方 CI |
| 策略包 | `schemas/policy-pack.schema.json` | 1.1.0 | JSON | 适配层（项目级断言） |
| 模型身份 | `schemas/model-identity.schema.json` | 1.0.0 | JSON | reviewer、审计、台账 |
| 看板数据块 | `schemas/dashboard-block.schema.json` | 1.0.0 | JSON | 接入方的静态可视化页面（派生视图，非真相源） |

契约 `$id` 统一形如 `urn:agent-collaboration-framework:schema:<name>:<version>`；版本号必须与 `schemas/versions.json` 的 `contracts.<name>.version` 一致（V12）。

---

## 2. 真相源表

改一处、查一处，不允许"文档写一套、schema 写一套、代码写第三套"。

| 事实 | 唯一真相源 | 镜像与校验 |
| --- | --- | --- |
| 枚举取值（状态、角色、类别、原因码、审批节点…） | `schemas/contract-enums.json` | schema 内 `enum` 为镜像，V14 逐值比对 |
| `taskId` / `contractRef` 模式 | `schemas/contract-enums.json` | 各 schema 的 `pattern`，V14 比对 |
| 迁移表（谁能到谁） | `schemas/contract-enums.json.transitions` | `docs/state-machine.md` §4.1 文本、INV-05 求值 |
| 版本号 | `schemas/versions.json` | 各 schema `$id`、CHANGELOG 条目，V12 |
| 不变量语义 | `schemas/invariants.yaml` | `conformance/checks.py` 的 `invariants()`，V8 |
| 运行态（当前状态、领取、依赖） | 状态索引（由事件日志投影） | INV-15 重建一致 |
| 交付结论 | 回执 | INV-11 / INV-12 / INV-13 / INV-14 |
| 项目取值（目录、命令、工具、策略锚点） | 适配层声明 | 本仓不得出现（见 `adapters/README.md`） |
| 跨项目合规状态 | `compliance/registry.json`（准入）+ `compliance/reports/`（证据） | `compliance/ledger.json` 与 `DASHBOARD.md` 为派生视图，V19 校验其等于重算结果 |

> 记忆口诀：**枚举在 enums、版本在 versions、不变量在 yaml、状态在日志、结论在回执、取值在适配层。**

---

### Core 与按需（profile）分层

一次吞全部正文，抓错重点的概率不低。所以：**Core 是接入前必读，其余按需**。

| 层 | 内容 | 读它的判据 |
| --- | --- | --- |
| **Core** | `task-contract` / `state-machine` / `receipt-contract` / `acceptance` 四篇 + 本文件 | 只要接入就必须读：这四篇定义「做什么、做到哪、凭什么算完」 |
| 按需 | `human-in-the-loop`（升级 / 审批）、`policy-packs`（项目级断言）、`reliability`（死信 / 重试）、`context-and-memory`（隔离与记忆）、`security-and-policy`（权限与审计）、`autonomous-loop`（自治循环）、`adapter-conformance`（接入时读）、`compliance-ledger`（回传与台账，接入后读）、`private-repo-branch-guard`（接入时读） | 用了对应机制才读；没用到的机制不必提前适配 |
| 查阅 | `tools`（护栏编号表）、`roles`（角色模型）、`evolution`（演进）、`GLOSSARY` | 需要时查，不通读 |

分层不等于「按需的部分可以不遵守」：只要你的接入声明了某项能力（`adapter-manifest.capabilities`），对应规范即转为强制。

---

## 3. 变更流程

### 3.1 新增契约

1. 在 `docs/rfc/` 记录决策（为什么需要、替代方案、影响面）；
2. 写 `schemas/<name>.schema.json`，`$id` 版本从 `1.0.0` 起；
3. 在 `schemas/versions.json` 登记 `contracts.<name>`（`path` + `version` + `notes`）；
4. 在 `conformance/acf_core.py` 的 `SCHEMA_FILES` / `SCHEMA_CODES` 注册；
5. 在 `examples/` 加中性样例，并在 `conformance/checks.py` 的 `EXAMPLE_CONTRACTS` 登记；
6. 在 `conformance/fixtures/valid/` 加正例、`invalid/` 加至少一个反例，并在 `expected.json` 登记预期错误码；
7. 在 `docs/` 补规范章节，在 `README.md` 收录，在 `CHANGELOG.md` 记条目；
8. `python conformance/run.py` 全绿才算完成。

### 3.2 修改既有契约

| 变更类型 | 版本位 | 要求 |
| --- | --- | --- |
| 新增可选字段、新增枚举值 | 次版本 | 更新 schema + 版本登记 + CHANGELOG；补样例 |
| 收窄枚举、删除字段、改语义 | 主版本 | 必须写迁移方式与 `unknownEnumPolicy` 影响；在 `versions.json` 标 `breakingIn` |
| 纯措辞、表格、链接 | 修订号 | 只改文档 |

**任何触及 `docs/`、`schemas/`、`templates/`、`examples/`、`adapters/`、`conformance/` 的改动，都必须同时改 `CHANGELOG.md`**，否则 `--changelog-gate` 失败（V11）。

### 3.3 改枚举

只能改 `contract-enums.json`，然后逐处同步镜像（schema 的 `enum`、文档表格、样例值）。V14 会逐值比对，漏一处即失败。**不要**为了跑绿去改镜像以外的判定逻辑。

### 新增不变量 / 护栏的硬规定（不是惯例）

顺序固定为：**先写反例 → 再写判定 → 最后改文档**。任何一环缺失都视为未落地：

1. **按护栏类型选证据载体**（这一步选错，后面的功夫全是白做）：
   - **对象级护栏**（V1 至 V9、V14、V16：校验「一份契约实例对不对」）→ `conformance/fixtures/invalid/<族>/` 加一个反例，并在 `conformance/expected.json` 登记 `codes` 与 `why`；
   - **仓库级护栏**（V10、V11、V12、V17–V21：校验「这个仓自身自洽」）→ 以 `conformance/tests/` 的单测为落地证据。它们没有「一份坏契约」可造：反例是网关的坏输入，而仓库级护栏的输入是整仓，造一个「坏仓库」去当 fixture 只会把反例集变成第二套测试框架。
2. `schemas/invariants.yaml` 登记不变量，`conformance/checks.py` 写求值，`run.py` 的「不变量落地覆盖」必须 N/N（目录条数 = 实现条数 = 覆盖条数）；
3. 新增护栏编号先登记 `conformance/guard-registry.json`，再写实现，最后同步 `docs/tools.md` §8 与 `conformance/README.md` 的编号表——V17 会逐值比对这四处，顺序颠倒当场失败；
4. 判据本身容易被重构改坏时（条件分支、路径解析、排序、CLI 参数），在 `conformance/tests/` 补一条单测。

**为什么反例优先（以及仓库级为什么改用单测）**：反例是唯一能证明"这条护栏真的在拦"的东西——它是一份**看起来合法、实际违约**的输入，护栏没响就是它失效。仓库级护栏的对应物是「故意把仓改成不自洽」的测试：`TestDocNumberGuard` 注入一个错数字、`test_mutation` 挖掉一条判定，断言闸门必须随之变红。两者证明的是同一件事，只是「坏输入」的形状不同。先写判定再补反例，很容易写出一个永远为真的判定——它和"没有护栏"在效果上没有区别，但看起来是绿的。`TestCounterexampleAttribution` 会在摘掉不变量求值后逐个核对反例是否随之失效，专门抓这种"绿得不明不白"。

### 3.4 改不变量

1. 先改 `schemas/invariants.yaml`（`id` / `title` / `applies` / `rule` / `rationale` / `implementation` / `counterexample`）；
2. 再改 `conformance/checks.py` 的 `invariants()`；
3. 再补反例 fixture 与 `expected.json` 登记；
4. id 不复用：删掉的不变量保留 id 并标注 `retired`，避免历史报告引用失效。

---

## 4. 责任与评审

- 契约与 schema 的改动必须由契约责任人评审（见 `CODEOWNERS`）；
- 校验器改动必须同时改文档中的 V 编号说明（`docs/tools.md` §8），否则视为未落地；
- 准入标准只有一条：`python conformance/run.py --changelog-base origin/<base>`（本地 `HEAD~1`）全绿（或本地提交前用 `--changelog-gate`）+ 反例确实触发预期错误码。

---

## 5. 已知边界（每条护栏拦不住什么）

`NON-GOALS.md` 说的是「本仓不做什么」；这里说的是**本仓做了但做得不彻底的地方**。每条护栏的 `limit` 登记在 `conformance/guard-registry.json`，由 `CONFORMANCE.md` 第 2 节原样列出。

- 校验器只做结构与不变量核查，**不判断语义正确性**（见 `docs/acceptance.md` §5 的机读兜底说明）；
- 事件日志的单写者与锁由适配层声明（`adapters/README.md` §3.7），本仓只规定"必须单写者"；
- 协议映射只表达本框架 → 标准协议方向，反向映射不在本仓范围内；
- **反例集就是真实覆盖率**：每条不变量各有反例，但未知失效模式不会自己冒出来；`test_mutation.py` 只能证明「已写的判定被挖掉时会被发现」，不能证明「该写的判定都写了」；
- **一致性不等于正确性**：V14 逐值比对让枚举镜像不漂移，但真相源本身写错时，镜像会忠实地一起错；
- **静态检查看不到运行时**：A8 只能读到 workflow 文本，「门禁失败是否真的阻止合并」只有一次真实失败能证明（报告里的 `M1`/`M2`）；
- **只判形态不判刻意规避**：V16 判的是取值的写法形态，换个别名即可绕过，它挡的是无心之失；
- **外链与外部系统不在射程**：V4 只验仓内相对链接。
