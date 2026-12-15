# 工具契约

> 规范层 · 标准工具类别、声明结构、输入 / 输出契约、副作用分级、权限收口与调用审计
> 机读契约：`schemas/tool-contract.schema.json`（工具声明）｜`schemas/tool-audit-event.schema.json`（调用审计事件）
> 相关：`docs/security-and-policy.md` §1–§2（权限模型与副作用分级）｜`docs/roles.md` §5（能力声明）｜`docs/evolution.md` §3.2（L1 工具标准化）｜`adapters/README.md` §3.3（工具与闸门映射）

---

## 1. 定位与边界

工具契约回答「任务执行过程中，每个标准动作由谁、以什么权限、作用在什么资源上、留下什么审计记录」。本规范只定义**类别、声明结构与边界规则**；工具对应的具体命令、路径、存储与厂商工具链，一律由适配层声明（见 `adapters/README.md` §3.3）。

**边界不变量：**

- 通用层不出现项目取值、命令名、目录路径、业务实体与真实任务标识；
- 框架仓不提供工具运行时、不执行工具调用；工具的权限校验与调用审计在工具层收口（见 `docs/security-and-policy.md` §1）；
- 工具契约是标准件：类别与声明结构在 L0 即定形；工具服务化、并行调度属 L1 / L2 演进承载，不回改契约字段。

## 2. 工具原语分类

类别为中性通用类别，不含任何具体命令；适配层把每个类别映射到本项目实际可用的工具与命令。

| 类别 | 职责 | 典型副作用 | 说明 |
| --- | --- | --- | --- |
| `workspace-read` | 读取工作区文件与工件 | 只读 | 不改变任何状态；仍受资源范围限制 |
| `workspace-write` | 写入工作区文件 | 受限写 | 必须带幂等键、可回溯；工件不可变规则见 `docs/task-contract.md` §6 |
| `gate-execution` | 执行检查 / 闸门命令并采集证据 | 按命令性质 | 只读检查归只读；改变状态的检查归受限写；结果作为验收证据留档 |
| `version-control` | 版本控制读取与提交 | 受限写 | 发布、推送到远端等对外动作归敏感操作 |
| `retrieval` | 检索目录、内容与历史记录 | 只读 | 检索结果只作输入证据，不据此复算判定阈值 |
| `state-store` | 读写状态索引 | 受限写 | 只经统一动作读写状态；索引字段结构见状态索引契约 schema |
| `artifact-archive` | 归档工件与回执 | 受限写 | 任务单与交付记录成对归档；归档条目只保留轻量指针 |
| `artifact-publish` | 对外发布或不可逆发布 | 敏感操作 | 必须绑定审批节点与留痕；默认禁止自动执行 |

> 类别为**封闭枚举**（8 值），真相源为 `schemas/contract-enums.json` 的 `toolCategories`；schema 中 `category` 直接 `$ref` 到同一枚举。扩展类别必须同时改真相源、schema 与本节表格，并由 V14 与 V6 双重校验——不允许只在文档加一行。

## 3. 工具声明结构

每个工具按下列字段组声明（机读契约见 `schemas/tool-contract.schema.json`）：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `toolId` | string | 是 | 工具唯一标识，中性标识，形如 `TOOL-READ-WORKSPACE` |
| `category` | enum | 是 | 工具类别，取 §2 的 8 个值之一（封闭枚举，见 `contract-enums.toolCategories`） |
| `description` | string | 否 | 工具职责一句话说明 |
| `sideEffect` | enum | 是 | 副作用级别：`read-only` / `restricted-write` / `sensitive`，定义见 §5 |
| `allowedRoles` | role[] | 是 | 允许调用的角色白名单；未列出的角色一律拒绝 |
| `resources` | string[] | 否 | 可作用的资源范围（路径 / 模块 / 作用域标识）；取值由适配层声明 |
| `inputs` | object | 否 | 输入契约：用途说明 + 参数清单（名称、类型、是否必填、说明） |
| `outputs` | object | 否 | 输出契约：用途说明、成功返回结构、错误形态清单 |
| `audit` | object | 否 | 调用审计记录：调用方标识、关联标识、记录时间 |

## 4. 输入 / 输出契约

- **输入**：每个参数声明名称、类型、是否必填与用途；参数取值的口径真相源只在唯一来源处定义，工具层不复算阈值、不另抄口径。
- **输出**：成功返回结构与可出现的错误形态分别列出；工具返回必须可被验收平面复现（命令、退出码、计数与工件路径可重新跑出）。
- **错误形态**：确定性缺陷与偶发波动在回执中分开定性；工具返回的错误不被包装成「检查通过」。

## 5. 副作用分级

分级与 `docs/security-and-policy.md` §2 一致；分级必须显式声明，不做推断。

| 级别 | 定义 | 是否需要审批 | 约束 |
| --- | --- | --- | --- |
| `read-only` | 只读取，不改变任何状态 | 否 | 仍受资源范围限制 |
| `restricted-write` | 改变工作区内的状态 | 视项目策略 | 必须带幂等键；必须可回溯 |
| `sensitive` | 对外发布、不可逆写入、影响他人的动作 | 是 | 必须有审批节点与留痕；默认禁止自动执行 |

## 6. 权限收口

权限链为「角色 → 工具 → 资源」三级逐级收窄（见 `docs/security-and-policy.md` §1）：

1. 角色决定能力集合上限；
2. 工具声明输入 / 输出契约与副作用类型；
3. 资源按路径 / 范围 / 作用域限定。

- **默认拒绝**：未声明的能力一律拒绝；未声明的资源一律不可达；授权是白名单而非黑名单。
- **收口位置**：权限校验与调用审计由工具层统一收口；代理侧不持有底层连接凭据、内部配置或通用代理句柄。
- **角色隔离**：执行者与验收者必须是不同角色（见 `docs/roles.md` §3）；工具授权不覆盖角色隔离规则。

## 7. 调用审计记录

每次工具调用必须追加一条审计事件（机读契约 `schemas/tool-audit-event.schema.json`），审计关联标识见 `docs/security-and-policy.md` §7：

| 字段 | 说明 |
| --- | --- |
| `eventId` | 审计事件唯一标识，形如 `AUD-0001` |
| `actorRef` | 调用方角色或执行方标识 |
| `correlationId` | 关联本次调用与任务单 / 交付记录 / 回执的标识 |
| `taskId` | 关联任务标识；无任务关联为 `null` |
| `toolId` | 被调用工具标识 |
| `category` | 本次调用命中的工具类别（8 值之一） |
| `sideEffect` | 本次调用的副作用级别 |
| `resources` | 本次调用实际作用的资源范围 |
| `result` | `allowed` / `denied` |
| `reason` | 拒绝原因；`denied` 必填 |
| `approvalId` | 敏感操作对应的审批记录标识；`sensitive` 且 `allowed` 时必填 |
| `recordedAt` | 调用记录时间，ISO 8601 带时区 |

审计记录与任务审计链衔接：`taskId` 贯穿任务单、交付记录、回执与提交信息，保证工具调用可回溯到具体任务。审计链只追加不修改；`denied` 无原因或 `sensitive` 无审批编号的记录不得入库（schema `allOf` 直接拦截）。

## 8. 标准机读校验护栏

下列检查项是框架自带的机读校验口径。**自 v2.0.0 起这些护栏不再是"口径"而是可执行闸门**：实现位于 `conformance/checks.py`，入口为 `python conformance/run.py`，`conformance/expected.json` 为每个反例登记预期错误码。检查分界与 `docs/acceptance.md` §3 一致：输入确定、判据确定、可重复的归可脚本化；涉及语义与意图的仍由人工 / 编排者判断。

| # | 护栏检查项 | 判据 | 实现 |
| --- | --- | --- | --- |
| V1 | 任务单契约校验 | 任务单 frontmatter 必填字段齐全、字段组符合 `schemas/task-sheet.schema.json` | `checks.check_schemas` / `check_examples` / fixtures `valid/task-sheet`、`invalid/task-sheet` |
| V2 | 状态平面契约校验 | 索引结构、归档严格化、`projection` 与 `history` 符合 `schemas/task-state-index.schema.json`；事件符合 `schemas/state-event.schema.json` | `checks._validate_file` + fixtures `invalid/state` |
| V3 | 工件指针存在性 | 索引 / 回执登记的工件指针存在且非空；`<...>` 占位不计 | `checks.check_pointers` |
| V4 | 相对链接可达 | 文档内相对链接目标存在；断链归零或显式标注 | `checks.check_links` |
| V5 | 编码一致性 | 文本工件无 BOM、纯 LF、严格 UTF-8 | `checks.check_encoding` |
| V6 | 工具契约校验 | 工具声明符合 `schemas/tool-contract.schema.json`；类别命中 8 值枚举，角色白名单与副作用齐全 | `checks.check_examples` + fixtures `valid/tool-contract` |
| V7 | 其余契约族校验 | 回执 / 升级 / 审批 / 交付包 / 协议视图 / 审计事件 / 能力声明 / 意见交接件各自符合其 schema；`docs/` 规范正文的条款锚点（`conformance/normative-anchors.json`）必须逐条存在 | `checks.check_examples` + fixture 目录 + `checks.check_normative_docs` |
| V8 | 不变量校验 | `schemas/invariants.yaml` 的 INV-01…INV-32 逐条求值；每条必须有反例 | `checks.invariants` + `conformance/expected.json` |
| V9 | 模板↔schema 漂移 | 模板 frontmatter 的键集合必须落在 schema 的字段路径内；schema 必填字段必须在模板出现 | `checks.check_templates` |
| V10 | README 索引覆盖 | 规范 / 契约 / 模板 / 样例 / 校验器 / 治理件必须被 README 收录 | `checks.check_readme` |
| V11 | CHANGELOG 同步与顺序 | 改动触及规范面时 `CHANGELOG.md` 必须同时改动（本地 `--changelog-gate`，CI 用 `--changelog-base <ref>`；干净工作区下前者判失败）；条目必须按版本倒序排列 | `checks.check_changelog` / `checks.check_changelog_order` |
| V12 | 版本三轴一致 | 每份 schema 的 `$id` 版本 = `schemas/versions.json` 登记版本；framework 版本在 CHANGELOG 有条目 | `checks.check_versions` |
| V13 | 事件日志重放幂等 | 从日志重建索引两次结果逐字节一致；与提交的索引一致 | `conformance/state_projection` + INV-15 |
| V14 | 枚举镜像一致 | schema 中每个枚举必须与 `contract-enums` 真相源逐值一致；`taskId` / `contractRef` 模式全仓一致 | `checks.check_enums` |
| V15 | 适配层合规入口 | 清单形状（`adapter-manifest`）、框架版本区间、真实事件的 `verdict`、任务单范围语义、回执必备组、策略断言；见 `docs/adapter-conformance.md` | `conformance/adapter/run_adapter.py` |
| V16 | 通用层中性占位 | 通用层契约面（`schemas/`、`templates/`、`examples/`、`adapters/`、`docs/` 与根治理件）不得出现项目标识、项目目录布局、项目工具链命令与本机绝对路径（`reviews/` 与 `CHANGELOG.md` 作为历史证据与发版记录，不参与扫描） | `checks.check_neutrality` + `conformance/neutrality-rules.json` |
| V17 | 护栏编号自洽 | `conformance/guard-registry.json` 的编号必须连续；实现侧产出的错误码不得超出注册表；`docs/tools.md` 与 `conformance/README.md` 的编号表、以及全仓「V1–Vn」范围声明必须与注册表逐值一致 | `checks.check_guard_registry` |
| V18 | 对外入口自洽 | ① `CONFORMANCE.md` / `llms.txt` / `llms-full.txt` 与真相源渲染结果逐字节一致（手改即失败）；② 每条不变量必须有实现与反例，或显式 `documented-only`；③ 每条护栏必须写 `limit`（拦不住什么）；④ `AGENTS.md` 声明的版本、真相源、入口件与命令必须真实存在 | `checks.check_entrypoints` + `conformance/gen_docs.py` |
| V19 | 合规台账自洽 | ① `compliance/ledger.json` 与 `compliance/DASHBOARD.md` 必须逐字段等于由收件箱重算的结果（手改即失败）；② 未登记回传必须为零；③ `registry.json` 里的每个仓必须在台账里占一行（缺报也要出现） | `checks.check_compliance_ledger` + `conformance/ledger.py` + `conformance/collect_reports.py` |
| V20 | 门禁分档完备 | ① `conformance/tiers.json` 的词表必须等于 `contract-enums.gateProfiles`；② 分档表的键必须与 `run.py` 真实运行的阶段逐项相等（漏分即失败，防止新增检查只在本地跑）；③ `gateProfileFloor` 的键集必须等于 `riskClasses`、取值必须在词表内且随风险单调不降；④ 每一档下至少有一个阶段会运行 | `checks.check_tiers` + `conformance/tiers.json` + `conformance/tiers.py` |
| V21 | 文档条数口径 | 手写正文里登记的条数（反例数、正例数、不变量数、护栏数、契约份数、规范篇数、判据单测数、审批节点数、`V1–Vn` 末号）必须等于真相源推算值；且每条断言必须仍能在原文命中——把句子删掉同样判失败，删断言也是漂移 | `checks.check_doc_numbers` + `conformance/checks.py` 的 `DOC_NUMBER_CLAIMS` |
| V22 | 接入指引同源 | 接入手册（`docs/agent-onboarding.md`）与机读清单（`docs/agent-onboarding.json`）的步骤 id 与槽位双向一致；手册与清单里出现的每个占位符都必须在清单里声明过；指引里给出的仓内路径真实存在；声明的兼容区间含当前框架版本；两仓互指的地址出现在 README 里；**手册内嵌的清单骨架与机读副本一致且过 `adapter-manifest` 契约**，手册声明的契约版本等于真相源 | `checks.check_onboarding` + `docs/agent-onboarding.md` + `docs/agent-onboarding.json` |

> 新增护栏的完整流程：先在 `conformance/guard-registry.json` 登记编号 → 再按类型选证据（**对象级**护栏写反例并登记 `expected.json`，**仓库级**护栏写 `conformance/tests/` 单测）→ 再写检查实现 → 最后同步本表与 `conformance/README.md` 的编号表（V17 会逐值比对，顺序颠倒当场失败）。缺任一步视为未落地。

## 9. 与其他规范的指针关系

| 主题 | 规范位置 |
| --- | --- |
| 角色模型与隔离硬规则 | `docs/roles.md` §3、§5 |
| 三级权限模型与副作用分级 | `docs/security-and-policy.md` §1、§2、§7 |
| 任务与工件契约、工件不可变 | `docs/task-contract.md` §4–§6 |
| 验收五类与脚本化分界 | `docs/acceptance.md` §2、§3 |
| L1 工具标准化演进档 | `docs/evolution.md` §3.2 |
| 适配层工具与闸门映射 | `adapters/README.md` §3.3 |
