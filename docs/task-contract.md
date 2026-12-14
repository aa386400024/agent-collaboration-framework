# 任务与工件契约

> 规范层 · 任务单字段组、工件模型、概念映射、来源追溯、不可变规则
> 机读契约：`schemas/task-sheet.schema.json`（任务单）｜`schemas/task-state-index.schema.json`（状态索引）｜`schemas/state-event.schema.json`（状态事件）
> 相关：`docs/state-machine.md`｜`docs/receipt-contract.md`｜`docs/acceptance.md`

---

## 0. 单载体原则（v2.0.0）

任务单只有**一份真相源**：Markdown 文件的 **YAML frontmatter**。frontmatter 就是 `schemas/task-sheet.schema.json` 的实例，校验器直接解析 frontmatter 做契约校验；正文只写解释、依据与取舍，**不复制字段值**。

| 反模式 | 后果 | 本规范的规定 |
| --- | --- | --- |
| 正文表格写一份字段、frontmatter 再写一份 | 两份数据必然漂移，校验无法判定以谁为准 | 正文出现字段说明时，冲突一律以 frontmatter 为准；禁止把正文当数据源 |
| 只有 Markdown 表格、没有机读载体 | 校验物理不可执行（v1.4.0 的真实缺陷） | frontmatter 必须存在且字段齐全，否则任务单不成立 |
| 另存一份 JSON 副本 | 同一事实两份文件 | 仅回执有独立 JSON 本体（见 `docs/receipt-contract.md` §0），任务单不设 JSON 副本 |

---

## 1. 契约总览

| 契约 | 载体 | 作用 | 谁写 | 谁校验 |
| --- | --- | --- | --- | --- |
| 任务单 | Markdown（frontmatter 全量 + 正文解释） | 定义一个工作单元的目标、范围、门禁与风险 | 编排者立项 | 双方 + 验收者 + `conformance` |
| 状态索引 | JSON（事件日志的投影） | 记录全部任务的运行态指针、领取、依赖与迁移历史 | 仅由 `rebuild_index` 生成 | 编排者 + 验收者 + INV-15 |
| 事件日志 | JSON Lines | 状态变化的唯一写面 | 单写者（编排者或持锁执行方） | INV-16 |
| 工件 | 文件 | 承载交付物正文 | 执行者 | 验收者 |

**分工不重叠**：任务单是**契约本体**（要做什么）；状态索引是**运行态指针**（现在到哪、产物在哪）；工件是**正文**（实际做了什么）。

**通用规则**

1. 字段可扩展，**不删除既有字段**；
2. 必填字段缺失即契约不成立，不得派发；
3. 索引只存**指针**，不复制工件正文；
4. 正式事实以任务单与工件为准，不以会话记忆为准。

---

## 2. 概念映射

| 标准概念 | 本框架载体 | 说明 |
| --- | --- | --- |
| Agent Card（能力声明） | 角色能力声明 | 描述角色身份、能力、工具与边界，见 `docs/roles.md` §5 |
| Task（任务） | 任务单 | 唯一 `taskId`，有状态，走生命周期 |
| Message（消息） | 任务简报、提问、状态说明 | 经会话传递；正式事实以任务单与工件为准 |
| Part（内容单元） | 文本、文件引用、结构化数据 | 回执内的变更清单、门禁结果用结构化字段承载 |
| Artifact（工件） | 交付记录、规范文档、报告、变更集 | 落工件存储，回传轻量引用 |
| contextId（归组标识） | 同主题多任务归组标识 | 返修新任务沿用同一个 `contextId` |

---

## 3. 任务单字段组

字段类型列使用 JSON Schema 记法；`string[]` 表示字符串数组，`object` 表示嵌套对象。

### 3.1 标识组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `contractRef` | string | 否 | 本任务单遵循的契约引用 `urn:...:task-sheet:X.Y.Z`；未填时按适配层默认版本解析 |
| `taskId` | string | 是 | 唯一标识，格式 `^[A-Z0-9]+-[0-9]+$` |
| `parentTaskId` | string | 否 | 父任务标识（嵌套委派时填写）；沿 `parentTaskId` 链回溯到根任务，用于 `docs/roles.md` §4.4 的任务标识路径 |
| `contextId` | string | 是 | 同主题多任务归组；返修新任务沿用 |
| `type` | enum | 是 | `implementation` / `review` / `investigation` / `documentation` / `fix` / `verification` |
| `title` | string | 是 | 一句话标题 |
| `status` | enum | 是 | **立项快照**：立项时状态；运行态以状态索引为唯一权威源，任务单不得回写（见 §6.3） |
| `baselineRef` | string | 否 | 版本锚点，**可解析形式**：`<tag>@<commit>`、40 位 commit SHA、或适配层声明的等价锚点；优先记录任务分支切出点 / merge-base，不得用登记动作后移动的仓库 HEAD 冒充基线，也不得写"最新""当前分支"这类不可比较值 |
| `dependsOn` | string[] | 否 | 上游 `taskId` 数组；上游完成才解锁；上游被取代时按 `supersededBy` 转接（见 `docs/state-machine.md` 规则 13） |
| `supersedes` | string[] | 否 | 被本任务取代的任务标识数组；被取代任务必须终态，且其 `supersededBy` 必须指回本任务 |
| `supersededBy` | string/null | 否 | 取代本任务的后继任务；与 `supersedes` 互为逆关系 |
| `policyRefs` | string[] | 否 | 策略规则锚点数组，具体指向由适配层定义 |
| `createdAt` | string(date-time) | 是 | ISO 8601 日期时间，**必须带时区偏移** |

### 3.2 目标组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `objective` | string | 否 | 做什么（一句话） |
| `successCriteria` | string[] | 否 | 验收标准，逐条可判定 |
| `outOfScope` | string[] | 否 | 明确排除项 |

### 3.3 上下文组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `references` | object[] | 否 | 引用工件，元素含 `ref` / `kind` / `note` |
| `priorTasks` | string[] | 否 | 前置任务标识数组 |
| `constraints` | string[] | 否 | 硬约束，逐条可检查 |

### 3.4 切片组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `scope` | object | 否 | 含 `scope.match` / `scope.files` / `scope.amendments` / `scope.modules` / `scope.interfaces` |
| `exclusions` | string[] | 否 | 排除项，与 `outOfScope` 互补（前者是切片边界，后者是目标边界） |

#### 3.4.1 匹配语义（`scope.match`）

`scope.files` 的每个条目如何解释，由 `scope.match` 显式声明，不得由守卫自行默认：

| 取值 | 语义 | 条目形态 |
| --- | --- | --- |
| `prefix`（缺省） | 按目录前缀覆盖其下全部文件：`a/b` 覆盖 `a/b/c.ts` | 不得含通配符 |
| `exact` | 与仓内路径逐字符相等才算覆盖 | 不得含通配符 |
| `glob` | 按通配符匹配：`*` 单段、`**` 跨段 | 含通配符；不含通配符的条目等价 `exact` |

同一个条目在不同任务里被不同角色按不同语义理解，是"守卫说没覆盖、执行方说已覆盖"的来源。这类争议没有技术解，只能靠显式声明消除：语义必须与写法自洽（`prefix` 却写 `src/**/*.ts` 属于声明与写法矛盾，由 INV-26 拦下）。

#### 3.4.2 原地追加（`scope.amendments`）

任务单进入 `ready` 后，发现漏列路径的**唯一低成本通道**是原地追加，而不是整单作废重签：

- **只增不减**：追加只能增加条目，不得删除或改写既有 `scope.files`；要删要改走重签发。
- **必须留痕**：每条追加必须有 `at`、`by`、`reason`（漏了什么、不追加的后果）与至少一条 `addedFiles`；`at` 不得早于任务单 `createdAt` 或前一条追加。
- **不得重复**：`addedFiles` 不得与既有条目或前序追加重复。
- **R2 需二次门禁**：`riskClass: R2` 的任务追加范围必须带 `approvalRef`，指向审批记录；R0 / R1 可空。
- **事件面同步**：状态面必须追加一条 `scope-amended` 事件（`from=to`，仅允许从 `ready` / `working` 触发），其 `payload.amendments` 与任务单保持一致；索引 `scopeAmendmentCount` 必须等于追加条数（INV-28）。

> 为什么值钱：一次 `cancel + 重签` 的成本是一张新任务单、一个新编号、一份新记录包、一次队列重排与一次上下文重建。实测里 67% 的取消（166 次里的 112 次）都是这一类漏列，成本被放大了一个数量级。

#### 3.4.3 重签发范围关系（`supersedeScope`）

取消后重签新单时，必须声明新单范围相对被取代单的关系：

| 取值 | 含义 | 额外要求 |
| --- | --- | --- |
| `superset` | 覆盖原单全部范围并可能追加 | 无 |
| `narrowed` | 收窄了原单范围 | 必须写 `supersedeScopeRationale`：被剔除的部分由哪张单承接 |
| `disjoint` | 与原单范围不相交（拆分或改道） | 必须写 `supersedeScopeRationale` |

声明了 `supersedes` 而不声明本字段，等于把"到底多了什么"藏进新单号里（INV-25 拦下）。

### 3.5 能力组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `requiredSkills` | string[] | 否 | 路由所需能力标签 |
| `requiredTools` | string[] | 否 | 所需工具类别，取值见 `docs/tools.md` §2 的 8 类；具体工具由适配层声明 |
| `agentRole` | enum | 否 | `orchestrator` / `executor` / `reviewer` / `researcher` / `critic`；`human` 不可派发，不出现在本枚举 |

### 3.6 交付物组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `artifacts` | object[] | 否 | 产出清单，元素含 `artifacts[].name` / `artifacts[].path` / `artifacts[].kind`；`kind` 取 8 值枚举 `document` / `dataset` / `schema` / `code` / `report` / `spec` / `test` / `other` |
| `artifactSchema` | string | 否 | 产出结构标识（如结构化产出的字段契约名） |
| `deliveryPath` | string | 否 | 落点（由适配层给出目录映射） |

### 3.7 质量门禁组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `gates` | object[] | 否 | 检查项，元素含 `gates[].command` / `gates[].check` / `gates[].threshold` |
| `gateProfile` | string | 否 | 门禁档名，取值受控：`fast` / `standard` / `full`（口径见 `contract-enums.gateProfiles`）；缺省由适配层按 `riskClass` 与改动路径推导；显式指定不得低于 `gateProfileFloor[riskClass]`（INV-32）。历史别名 `light` / `strict` 按 `contract-enums.gateProfileAliases` 读时映射为 `fast` / `full`（2.6.1 起的迁移窗口，新单禁用） |
| `evidenceFormat` | string | 否 | 证据格式约定（如"命令 + 退出码 + 计数"） |

> `gates[].command` 的**具体取值**属于适配层；通用层只规定"每条门禁必须有命令、检查项、阈值三个要素"。

### 3.8 风险组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `riskClass` | enum | 否 | `R0` 文档/注释/零运行时影响；`R1` 普通实现或修复（默认）；`R2` 核心引擎、临床语义、安全、迁移、跨模块高风险 |
| `riskRationale` | string | 否 | 风险定级依据；`R2` 必须写明 |
| `escalationTriggers` | string[] | 否 | 升级触发条件，逐条可判定 |

风险等级决定**门禁档**，不改变五类核对的完整性：R0 可以只跑编码 / 链接 / 任务单契约与轻量 lint，R1 加相关单测与 typecheck，R2 保留全量闸门与人工复核。适配层必须在 CI 中按 `riskClass` 与改动路径选择档位，不能把“低风险”解释成“免检”。

档名是**受控词表**（`fast` / `standard` / `full`），下限由 `contract-enums.gateProfileFloor` 给出（R0→fast、R1→standard、R2→full），由 INV-32 判定；框架自身的分档表与词表由 V20 守着。词表在 1.4.0 之前是自由文本——档名不受控时，「不得低于风险档」这句话只能靠自我声明，无法被机器执行。适配层若需要自有档名，请在清单里做映射，不要写进任务单。

1.4.0 收紧词表时漏了一件事：已经按自由文本写下历史单据的接入方，在升级那一刻全部变成违约。真实仓里 29 张任务单因为 `light` / `strict` 被判死（同一批 31 个阻断里，另 1 张是 `scope.amendments` 缺 `by`、1 项是 CI 未挂 `run_adapter`），而它们当初是合规的——这不是执行者不守规矩，是规则变更没留迁移窗口。1.4.1 因此补上**读时别名**：`light`→`fast`、`strict`→`full`，schema 接受、判定按映射后的档位比较、接入层对使用别名的单据计数告警。三点边界要说清：别名只迁**词表**不迁**下限**（R2 写 `light` 映射成 `fast` 照样低于 `full` 下限，仍被拦）；别名只在**读**时生效，新单据写别名会被告警并计入迁移债；别名的真相源在 `contract-enums.gateProfileAliases`，schema 里的 `$defs.gateProfile.enum` 只是镜像。

### 3.9 调度组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `priority` | string / number | 否 | 优先级 |
| `deadline` | string | 否 | 截止时间，同时是领取租约的到期点 |
| `retention` | string | 否 | 保留策略 |

---

## 4. 工件模型

| 项 | 规定 |
| --- | --- |
| 内容 | 工件正文留文件，索引只存指针 |
| 结构 | 任务单定义产出结构（`artifactSchema`），结构化产出优先用结构化字段承载 |
| 命名 | 由适配层给出命名规则；通用层不规定目录名 |
| 分类 | 草稿类短保留；交付记录与案例类长期保留；保留策略由 `retention` 声明 |

---

## 5. 来源追溯（provenance）

每个交付工件记录：

| 字段 | 说明 |
| --- | --- |
| `producedBy` | 产出角色（角色标识） |
| `taskId` | 任务标识 |
| `contextId` | 归组标识 |
| `baselineRef` | 开工基线锚点 |
| `producedAt` | 时间戳 |
| `inputs` | 输入工件引用 |
| `toolChainSummary` | 工具调用链摘要（调用了什么、结果如何），不含机密正文 |

> 来源追溯保证结论可回溯到源头与版本基线；它是**审计链**的一环，贯穿任务单、交付记录、回执、状态索引与提交信息。

---

## 6. 工件不可变与版本规则

1. **已交付工件不原地修改**：修订产生新版本或新任务；durable 回执按内容哈希寻址，同一 `receiptId` 内容变化只能新增 `<sha8>` 副本，已提交副本禁止改写；
2. **历史交付记录只读**：归档不删除链接；
3. **代码类工件经版本控制系统分组提交**，提交信息必须带 `Task: <taskId>` trailer；纯状态面提交写 `Task: none`。一个提交只允许一个任务号，`Task: none` 不得携带实现文件；
4. **版本间差异可对比**：同一产物的相邻版本应能逐项比对；
5. **终态任务不可重启**：细化与返修在同一 `contextId` 下新开任务（见 `docs/state-machine.md`）。

### 6.1 归档条目字段口径

归档条目（状态索引 `archivedTasks[]` 的元素）字段集合固定为三项：

| 字段 | 说明 |
| --- | --- |
| `taskId` | 任务标识 |
| `status` | 归档时的终态 |
| `artifacts` | 工件指针，只含已交付工件 |

**不回填、不二次补录**：下列运行态字段不进入归档条目，也不得在归档后补录 —— `contextId` / `type` / `agent` / `claimedAt` / `dependsOn` / `policyRefs` / `createdAt` / `baselineRef` / `deadline` / `verdict` / `history`。该口径自本规范生效起适用于新归档条目；既有历史条目保持现状，不追溯回填或补录（历史不改写，见 §6.2）。

**归档触发（唯一）**：同时满足三条才可归档 —— ① 任务处于四个终态之一；② 回执与交付记录成对存在；③ 任务单 `retention` 声明的保留窗口已到期（未声明则由适配层给默认窗口）。任一不满足即留在 `tasks[]`。归档后 `tasks[]` 与 `archivedTasks[]` 的 `taskId` 集合**必须不相交**（INV-10 校验）。

> **指针字段的口径**：`artifacts.taskSheet` 与 `artifacts.deliveryRecord` 是 schema **显式定义**的契约字段；`reply` 属 `additionalProperties` **放宽项**（用于兼容既有回执指针），**不是**显式契约字段，不得据此扩大归档字段集合。

> schema 的 `additionalProperties` 放宽仅为向前兼容，**不得**作为运行态字段的回填通道。

### 6.2 历史回溯约定

| 项 | 规定 |
| --- | --- |
| 回溯路径 | 已完成任务经状态索引 `archivedTasks[]` 的指针回溯到任务单、交付记录与回执原文 |
| 归档只读 | 归档目录只读；已归档内容不修改、不删除链接（见 §6 规则 2） |
| 历史不改写 | 新任务不得改写既有归档条目；索引中的历史记录只追加不修改 |
| 返修路径 | 返修在同一 `contextId` 下**新开任务**，并经 `priorTasks` 关联被拒任务；**不新增**返修关联字段 |

---

### 6.3 任务单冻结与状态唯一权威源（v2.0.0，v2.2.0 修订）

| 项 | 规定 |
| --- | --- |
| 冻结时点 | 任务单在 `ready` 之后**冻结**；`objective`、`successCriteria`、`scope`、`exclusions`、`gates` 不得在派发后修改 |
| 唯一例外 | `scope.files` 可经 `scope.amendments` **原地追加**（只增不减、必带理由、R2 带 `approvalRef`，见 §3.4.2）；追加不是修改，删除或改写既有条目仍属冻结范围，必须重签 |
| `status` 语义 | 任务单上的 `status` 是**立项快照**，仅供登记与检索；它不是运行态真相源，不得回写 |
| 运行态真相源 | 状态索引 `tasks[].status`（由 `state-event` 日志投影而来） |
| 变更需求 | 目标变化，或切片需要收窄 / 改道 → 新开任务（沿用 `contextId`，填 `supersedes` 与 `supersedeScope`），不改冻结的任务单 |
| 例外 | 仅在 `backlog` 阶段允许修订；修订后必须重跑 `python conformance/run.py` |

> 允许"任务单 + 索引 + 回执"三处都出现同一字段（如 `taskId`、`baselineRef`），但**只允许一处权威**：任务标识与基线以任务单为准，运行态以索引为准，交付结论以回执为准。三方不一致即 INV-11 违规。

---

## 7. 字段扩展规则

- 新增能力以**附加字段**承载，既有字段不删、不改语义、不改必填性；
- 扩展需同步更新：任务单 schema、状态索引 schema（如涉及）、模板骨架、`docs/task-contract.md` 字段表；
- 契约版本以 `$id` 末尾版本为准，并由 `schemas/versions.json` 登记三轴（framework / enums / contracts）；版本不一致由 V12 拦截；
- 扩展若为**破坏性**（删字段、收窄枚举、改语义），必须在 `versions.json` 的 `breakingIn` 与 `CHANGELOG.md` 同时写明，并给出迁移方式；
- 消费端按**契约版本**分派解析，不得在消费端复算口径（见 `docs/acceptance.md` §2.4 的 4.3 版本随数据下发）；
- 扩展记录进 `CHANGELOG.md`，版本号按语义化版本递增。
