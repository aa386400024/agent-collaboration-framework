# 适配层规范（Project Adapter）

> 通用层不规定目录名、命令、工具、测试框架、语言栈与存储选型 —— 这些全部由**适配层**声明。
> 本文件只规定**必须声明哪些映射项、每项填什么、有什么约束**，不给出任何具体项目的取值。

---

## 1. 两层职责

| 层 | 回答的问题 | 变更频率 |
| --- | --- | --- |
| 通用层 | 做什么、什么算完成、证据长什么样、谁能拍板 | 低：契约稳定，字段只增不删 |
| 适配层 | 在哪做、用什么做、引用哪条策略、依赖哪个框架版本 | 高：随项目演进 |

通用层说"任务单必须有基线锚点"；适配层说"本项目的基线锚点取什么"。

---

## 1.1 声明形态：从散文到机读清单（v2.2.0）

本文下方列出的八类映射项，**从 v2.8.0 起八类全部有机制可落**：`schemas/adapter-manifest.schema.json`（`adapter-manifest` 1.2.0）。其中 #4 `policyAnchors` 与 #6 `roleBindings` 此前登记为非目标（`NON-GOALS.md` #12 / #14），2.8.0 一并落点并接入 A9 / A10——**写了不生效的映射项比不写更坏**，所以这两项在能验之前一直没有假装被验过。适配层把它写成仓里一份 `adapter-manifest.json`，框架侧的 `conformance/adapter/run_adapter.py`（V15）就能直接对着真实数据验：

```
python -m conformance.adapter.run_adapter --manifest adapter-manifest.json --root <接入仓>
```

七个阶段（清单形状 → 版本区间 → 事件日志与 verdict → 索引 → 任务单范围语义 → 回执必备组 → 策略断言）与历史债务口径见 `docs/adapter-conformance.md`，策略包写法见 `docs/policy-packs.md`，样例见 `examples/example-adapter-manifest.json`。

只写散文声明不算完成：散文无法被 CI 拦住，也无法在换人接手时自证。**新增接入方必须提供机读清单；存量接入方可按 `legacyTolerance` 声明历史债务基准，基准之后一律按 error 计。**

---

## 2. 必须声明的映射项

| # | 映射项 | 字段 | 说明 |
| --- | --- | --- | --- |
| 1 | 项目标识 | `projectId` | 项目的稳定标识，用于区分不同接入方 |
| 2 | 目录映射 | `directories` | 任务单、交付记录、回执归档、工件四类落点 |
| 3 | 工具与闸门命令 | `tools` / `gates` | 可用工具与收尾门禁命令；任务单的门禁取值来自这里 |
| 4 | 策略锚点 | `policyAnchors` | 规则文件与锚点的对应关系，任务单的策略引用来自这里。2.8.0 起有落点并接入 A10：锚点所在文件必须存在、锚点原文必须逐字出现；未声明只留 warn，声明后悬空即阻断 |
| 5 | 框架版本依赖 | `frameworkVersionRange` | 本项目依赖的通用层版本区间 |
| 6 | 角色绑定 | `roleBindings` | 角色与实际执行方的对应关系及兼任声明。2.8.0 起有落点并接入 A9：同一角色不得有两个执行方；executor 与 reviewer 同一方时必须显式 `separationOfDuty: waived` 并给 waiver（谁批的、为什么）；未声明只留 warn |
| 7 | 状态日志与单写者 | `statePlane` | 事件日志路径、投影路径、锁机制与单写者身份 |
| 8 | 校验入口与容错策略 | `conformance` | 校验命令、CI 挂钩、`unknownEnumPolicy`（`tolerant` / `strict`） |

---

## 3. 映射项细则

### 3.1 项目标识

| 字段 | 类型 | 要求 |
| --- | --- | --- |
| `projectId` | string | 稳定、不随目录调整而变；进入工件来源追溯 |

### 3.2 目录映射

| 字段 | 类型 | 要求 |
| --- | --- | --- |
| `directories.taskSheets` | string | 在途任务单目录 |
| `directories.deliveryRecords` | string | 交付记录归档目录 |
| `directories.replyArchive` | string | 回执原文归档目录 |
| `directories.artifacts` | string | 工件目录 |
| `directories.stateIndex` | string | 状态索引文件路径（投影，只读） |
| `directories.stateJournal` | string | 事件日志文件路径（`journal.jsonl`，唯一写面） |

**要求**：四类落点互不重叠；任务单与交付记录成对归档；状态索引文件所在位置必须可纳入版本控制，保证崩溃后可重建；日志与投影必须同目录或同仓，且投影可由 `python conformance/rebuild_index.py --journal <日志> --out <索引>` 重建。

**单写者与锁**：状态日志只允许一个写者。适配层必须声明采用的互斥方式（文件锁 / 单一写入进程 / 串行队列），并保证"读日志 → 追加事件 → 重建投影"不在同一临界区外被并发打断。多写者合并、事件重排一律禁止。

### 3.3 工具与闸门命令

| 字段 | 类型 | 要求 |
| --- | --- | --- |
| `tools[]` | object | 每个元素声明工具类别、可用角色、副作用类型 |
| `gates[]` | object | 每个元素声明命令、检查项、阈值、适用范围 |

**要求**：工具按角色授权，且必须标注副作用级别（只读 / 受限写 / 敏感操作）；敏感操作必须绑定审批节点。门禁命令必须是可直接执行、可复现的完整命令，不得写"跑一下测试"这类描述。

### 3.4 策略锚点

| 字段 | 类型 | 要求 |
| --- | --- | --- |
| `policyAnchors[]` | object | 每个元素声明 `file`（仓库相对路径）、`anchor`（必须逐字出现在该文件里的文本）、`rule`（这条锚点守的是什么）；可选 `scope`（适用角色/阶段）。2.8.0 起由 A10 校验，字段不进 schema required，但不声明会被 warn |

**要求**：任务单只引用锚点，不复制规则正文（单一真相源）；规则的机读部分与人工判断部分分开标注。**别写章节号当锚点**——`§3` 这种编号会随文档结构调整而漂移，A10 只认逐字文本；改写条款时把锚点一起改是提交的一部分。

### 3.5 框架版本依赖

| 字段 | 类型 | 要求 |
| --- | --- | --- |
| `frameworkVersionRange` | string | 语义化版本区间；通用层契约发生破坏性变更时必须复核 |

**要求**：适配层声明的版本区间必须覆盖它实际使用的全部字段；超出区间时不得直接升级，应先复核字段对齐。

### 3.6 角色绑定

| 字段 | 类型 | 要求 |
| --- | --- | --- |
| `roleBindings[]` | object | 每个元素声明 `role`（取值见 `docs/roles.md`：human / orchestrator / executor / reviewer / researcher / critic）与 `executor`（实际执行方标识）；兼任时补 `separationOfDuty: waived` 与 `waiver{reason, approvedBy}` |

**要求**：验收角色与执行角色必须是不同执行方；确需兼任时，必须在声明中写明兼任事实与制衡手段（见 docs/roles.md §3）。一人开发不是例外条款，而是**必须显式降级**：`separationOfDuty: waived` 少了 `waiver.reason` 或 `waiver.approvedBy` 任一字段，A9 按谎报判阻断——「懒得填」和「确实只有一个人」在文件上看起来一样，只有 waiver 能把它们分开。

### 3.7 状态日志与写者

| 字段 | 类型 | 要求 |
| --- | --- | --- |
| `statePlane.journal` | string | 事件日志路径；append-only |
| `statePlane.index` | string | 投影路径；禁止手改 |
| `statePlane.lock` | string | 互斥方式：`file-lock` / `single-writer` / `serial-queue` |
| `statePlane.writer` | string | 单写者标识（进程或角色） |
| `statePlane.rebuildCommand` | string | 重建命令全量写法，必须可直接执行 |

**要求**：`rebuildCommand` 必须能跑出与提交索引逐字节一致的结果（`rebuiltAt` 除外），这是 INV-15 的现场判据。

### 3.8 校验入口与容错策略

| 字段 | 类型 | 要求 |
| --- | --- | --- |
| `conformance.command` | string | 本项目跑契约闸门的完整命令（如 `python conformance/run.py`） |
| `conformance.ciHook` | string | CI 中触发的分支与路径过滤 |
| `conformance.unknownEnumPolicy` | enum | `tolerant` / `strict`；遇到未知枚举值的处理策略 |
| `conformance.ci.workflowPath` | string | 承载门禁的 CI workflow 文件路径（相对接入仓根）；**A8 的判据入口** |
| `conformance.ci.command` | string | 该 workflow 里必须出现的校验命令关键字，默认 `run_adapter` |

**要求**：`unknownEnumPolicy` 默认 `tolerant`——读到未知状态 / 副作用 / 类别时按"未识别"处理并告警，不猜测、不静默丢弃、不当作已知值参与判定。v2.0.0 起 `finalStatus` 增加 `canceled`、任务单 `status` 语义改为立项快照，属准破坏性变更；接旧契约的适配层若不显式声明策略，按 `tolerant` 解析。

**`conformance.ci` 不是可选项。** A8（must 级）按「清单声明 workflow 路径 → 文件存在 → 文件里真的调用了校验命令 → 没有吞失败的写法」四步取证，任一不成立即阻断合并——不声明 `conformance.ci` 的清单会在 A8 判负。声明 `ci.command` 时填**你在 workflow 里真正写的那个命令**（可以是自己的封装脚本名），而不是框架的默认关键字：判据要能证明「真的挂了」，写了默认关键字却没在 workflow 里出现，只会被判成"未调用"。

---

## 4. 声明骨架

```yaml
projectId: <项目稳定标识>
frameworkVersionRange: <版本区间>

directories:
  taskSheets: <任务单目录>
  deliveryRecords: <交付记录归档目录>
  replyArchive: <回执归档目录>
  artifacts: <工件目录>
  stateIndex: <状态索引文件路径>
  stateJournal: <事件日志文件路径>

statePlane:
  journal: <事件日志路径>
  index: <投影路径>
  lock: <file-lock / single-writer / serial-queue>
  writer: <单写者标识>
  rebuildCommand: <重建命令全量写法>

conformance:
  command: <契约闸门命令>
  ciHook: <CI 触发条件>
  unknownEnumPolicy: <tolerant / strict>
  ci:
    workflowPath: <承载门禁的 workflow 文件路径>
    command: <该 workflow 里必须出现的校验命令关键字，默认 run_adapter>

tools:
  - category: <工具类别>
    allowedRoles: [<角色>]
    sideEffect: <read-only / restricted-write / sensitive>

gates:
  - command: <可直接执行的命令>
    check: <检查项>
    threshold: <阈值或 null>

policyAnchors:
  - file: <规则文件，仓库相对路径>
    anchor: <必须逐字出现在该文件里的文本>
    rule: <这条锚点守的是什么>
    scope: <适用角色或阶段，可省>

roleBindings:
  - role: <human / orchestrator / executor / reviewer / researcher / critic>
    executor: <执行方标识>
    separationOfDuty: <independent / waived>   # 仅 reviewer 与 executor 同一方时才有意义
    waiver:
      reason: <为什么允许兼任>
      approvedBy: <谁批的>
```

> 上面的取值全部是占位。适配层**必须**填入真实值后，任务单与回执中的门禁、目录、策略引用才有依据。

---

## 5. 约束

1. **不得回写通用层**：适配层的任何取值都不应出现在通用层的文档、schema、模板与示例中；
2. **不得留空占位进入生产**：骨架中的占位必须在实际使用前全部替换；
3. **变更即复核**：通用层契约变更后，复核受影响项目的版本区间与字段对齐；
4. **敏感操作必须显式**：未声明审批节点的敏感操作不得进入工具清单；
5. **声明必须可机检**（v2.2.0 起）：清单能通过 `adapter-manifest` 1.2.0 校验，且 V15 在接入仓上跑出的错误数为 0（历史债务须显式登记基准）。

---

## 6. 与通用层的对应关系

| 通用层需要什么 | 适配层提供什么 |
| --- | --- |
| 任务单的目录落点 | `directories` |
| 任务单的门禁取值 | `gates` |
| 任务单的策略引用 | `policyAnchors` |
| 任务单的角色指派 | `roleBindings` |
| 状态索引的存放位置 | `directories.stateIndex` |
| 事件日志、锁与重建命令 | `statePlane` |
| 契约闸门命令与枚举容错策略 | `conformance` |
| 工件的来源追溯中的项目标识 | `projectId` |
| 跨契约枚举取值与标识模式 | 读取 `schemas/contract-enums.json` 中的常量，不在适配层手写枚举与正则镜像 |
| 上述全部声明的机读形态 | `adapter-manifest.json`（`schemas/adapter-manifest.schema.json`） |
| 上述声明的可验证性 | `conformance/adapter/run_adapter.py`（V15） |
