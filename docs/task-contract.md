# 任务与工件契约

> 规范层 · 任务单字段组、工件模型、概念映射、来源追溯、不可变规则
> 机读契约：`schemas/task-sheet.schema.json`（任务单）｜`schemas/task-state-index.schema.json`（状态索引）
> 相关：`docs/state-machine.md`｜`docs/receipt-contract.md`｜`docs/acceptance.md`

---

## 1. 契约总览

| 契约 | 载体 | 作用 | 谁写 | 谁校验 |
| --- | --- | --- | --- | --- |
| 任务单 | Markdown（frontmatter + 正文） | 定义一个工作单元的目标、范围、门禁与风险 | 编排者立项 | 双方 + 验收者 |
| 状态索引 | JSON | 记录全部任务的运行态指针、领取、依赖与迁移历史 | 编排者 | 编排者 + 验收者 |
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
| `taskId` | string | 是 | 唯一标识，格式 `^[A-Z0-9]+-[0-9]+$` |
| `contextId` | string | 是 | 同主题多任务归组；返修新任务沿用 |
| `type` | enum | 是 | `implementation` / `review` / `investigation` / `documentation` / `fix` / `verification` |
| `title` | string | 是 | 一句话标题 |
| `status` | enum | 是 | 见 `docs/state-machine.md` §1 |
| `baselineRef` | string | 否 | 版本锚点（版本控制标识或等价版本标识） |
| `dependsOn` | string[] | 否 | 上游 `taskId` 数组；上游完成才解锁 |
| `policyRefs` | string[] | 否 | 策略规则锚点数组，具体指向由适配层定义 |
| `createdAt` | string(date) | 是 | ISO 日期 |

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
| `scope` | object | 否 | 含 `scope.files` / `scope.modules` / `scope.interfaces` |
| `exclusions` | string[] | 否 | 排除项，与 `outOfScope` 互补（前者是切片边界，后者是目标边界） |

### 3.5 能力组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `requiredSkills` | string[] | 否 | 路由所需能力标签 |
| `requiredTools` | string[] | 否 | 所需工具，具体工具由适配层声明 |
| `agentRole` | enum | 否 | `orchestrator` / `executor` / `reviewer` / `researcher` / `critic` |

### 3.6 交付物组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `artifacts` | object[] | 否 | 产出清单，元素含 `artifacts[].name` / `artifacts[].path` / `artifacts[].kind` |
| `artifactSchema` | string | 否 | 产出结构标识（如结构化产出的字段契约名） |
| `deliveryPath` | string | 否 | 落点（由适配层给出目录映射） |

### 3.7 质量门禁组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `gates` | object[] | 否 | 检查项，元素含 `gates[].command` / `gates[].check` / `gates[].threshold` |
| `evidenceFormat` | string | 否 | 证据格式约定（如"命令 + 退出码 + 计数"） |

> `gates[].command` 的**具体取值**属于适配层；通用层只规定"每条门禁必须有命令、检查项、阈值三个要素"。

### 3.8 风险组

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `escalationTriggers` | string[] | 否 | 升级触发条件，逐条可判定 |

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

1. **已交付工件不原地修改**：修订产生新版本或新任务；
2. **历史交付记录只读**：归档不删除链接；
3. **代码类工件经版本控制系统分组提交**，提交信息关联 `taskId`；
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

## 7. 字段扩展规则

- 新增能力以**附加字段**承载，既有字段不删、不改语义、不改必填性；
- 扩展需同步更新：任务单 schema、状态索引 schema（如涉及）、模板骨架、`docs/task-contract.md` 字段表；
- 消费端按**契约版本**分派解析，不得在消费端复算口径（见 `docs/acceptance.md` §4）；
- 扩展记录进 `CHANGELOG.md`，版本号按语义化版本递增。
