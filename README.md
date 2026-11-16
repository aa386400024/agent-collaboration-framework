# agent-collaboration-framework

> 通用多 Agent 协作框架的**规范层**：角色模型、任务契约、状态机、回执契约、验收口径、可靠性、上下文与记忆、安全与策略、人在环、演进路线。
>
> 版本 1.4.0 ｜ 形态：Markdown 规范 + JSON Schema（Draft 2020-12）+ Markdown 模板 + 适配层规范
> 本仓库**不含**运行时代码、编排引擎、脚本、CI 配置与第三方依赖。

---

## 1. 框架定位

多 agent 协作里真正会失控的通常不是代码，而是**契约**：谁做什么、做到什么程度算完、凭什么说做完了、卡住了找谁拍板。本框架把这四件事定义成可机读、可核对、可追溯的契约，其余全部交给接入项目。

框架回答七个问题：

| # | 问题 | 规范 |
| --- | --- | --- |
| 1 | 谁来做 | 角色、职责、边界、隔离规则 —— `docs/roles.md` |
| 2 | 做什么 | 任务单字段组与工件模型 —— `docs/task-contract.md` |
| 3 | 做到哪一步 | 九态状态机与迁移规则 —— `docs/state-machine.md` |
| 4 | 怎么算交付 | 七组字段回执 —— `docs/receipt-contract.md` |
| 5 | 凭什么信 | 五类验收与三级结论 —— `docs/acceptance.md` |
| 6 | 崩了怎么办 | 可靠性 —— `docs/reliability.md`；上下文与记忆 —— `docs/context-and-memory.md` |
| 7 | 谁能拍板 | 安全与策略 —— `docs/security-and-policy.md`；人在环 —— `docs/human-in-the-loop.md` |

框架**不**回答：项目用什么语言、用什么命令、放在哪个目录、接什么存储。这些属于适配层，见 `adapters/README.md`。

---

## 2. 两层模型

| 层 | 位置 | 内容 | 谁维护 |
| --- | --- | --- | --- |
| **通用层** | 本仓库 | 规范文档、契约 schema、模板、示例、适配层规范 | 框架维护者 |
| **适配层** | 各接入项目 | 项目标识、目录映射、工具与闸门命令、策略锚点、框架版本依赖 | 接入项目 |

两层的关系是**语义 / 落点**：

- 通用层说：任务单必须有 `baselineRef` 这个版本锚点；
- 适配层说：本项目的版本锚点取 `<版本控制锚点>`，闸门命令是 `<声明命令>`。

**硬不变量**：通用层不出现任何项目特定取值。目录名、命令、工具名称、业务实体、真实任务标识一律只允许出现在适配层；`examples/` 内的样例只用中性占位。

---

## 3. 目录导览

```text
agent-collaboration-framework/
├── README.md                 # 本文：定位、两层模型、导览、快速上手
├── CHANGELOG.md              # 语义化版本记录
├── LICENSE                   # MIT License（版权人 Zoran, 2026）
├── docs/                     # 规范正文（12 篇）
│   ├── roles.md              # 角色模型与隔离规则
│   ├── task-contract.md      # 任务与工件契约
│   ├── state-machine.md      # 状态枚举与迁移规则
│   ├── receipt-contract.md   # 七组字段回执契约
│   ├── acceptance.md         # 验收五类与三级结论
│   ├── reliability.md        # 可靠性机制
│   ├── context-and-memory.md # 上下文隔离与记忆分层
│   ├── security-and-policy.md# 权限、策略与审计
│   ├── human-in-the-loop.md  # 人在环模式与升级
│   ├── tools.md              # 工具契约：类别、声明结构、权限收口与审计
│   ├── autonomous-loop.md    # 自治循环：环上循环模型、决策边界、返修与死信、交付包
│   └── evolution.md          # 四级演进路线
├── schemas/                  # JSON Schema（Draft 2020-12）与枚举数据真相源
│   ├── task-sheet.schema.json
│   ├── task-state-index.schema.json
│   ├── tool-contract.schema.json
│   ├── agent-card.schema.json
│   ├── review-handover.schema.json
│   └── contract-enums.json   # 枚举取值与标识模式数据真相源（非 Schema）
├── templates/                # Markdown 模板骨架
│   ├── task-sheet.template.md
│   ├── receipt.template.md
│   ├── tool.template.md
│   ├── agent-card.template.md
│   └── review.template.md
├── adapters/                 # 适配层规范（只定义映射项，不含取值）
│   └── README.md
└── examples/                 # 中性占位样例
    ├── example-task-state-index.json
    ├── example-tool-contract.json
    ├── example-agent-card.json
    └── example-review-handover.json
```

阅读顺序建议：`roles.md` → `task-contract.md` → `state-machine.md` → `receipt-contract.md` → `acceptance.md`；其余规范按需查阅。

---

## 4. 快速上手

### 4.1 接入一个项目

1. 读 `docs/roles.md`，确认角色分工与验收独立性要求；
2. 按 `adapters/README.md` 声明六类映射项；
3. 复制 `templates/task-sheet.template.md` 作为项目任务单模板；
4. 复制 `templates/receipt.template.md` 作为项目交付记录模板；
5. 用 `schemas/task-sheet.schema.json` 校验每张任务单，用 `schemas/task-state-index.schema.json` 校验状态索引；
6. 按 `docs/acceptance.md` 的五类核对验收，按 `docs/receipt-contract.md` 的七组字段回收。

### 4.2 单个任务的最小闭环

```text
backlog ──► ready ──► submitted ──► working ──►（回执）submitted ──► completed
                                        │
                                        └──► input-required ──► working
```

闭环五步：立项（`backlog` → `ready`）、派发（`ready` → `submitted`）、开工（`submitted` → `working`）、回执（`working` → `submitted`）、验收（`submitted` → `completed`）。每一跳都必须向状态索引追加一条 `history` 记录，详见 `docs/state-machine.md`。

### 4.3 一次交付必须留下什么

- 一张**任务单**（字段齐全、契约明确）；
- 一份**交付记录**（七组字段，见 `docs/receipt-contract.md`）；
- 一条**状态索引记录**（状态、依赖、工件指针、迁移历史）；
- 可复现的**闸门证据**（命令、退出码、数字）。

---

## 5. 契约与校验

| 契约 | Schema | 校验对象 |
| --- | --- | --- |
| 任务单 | `schemas/task-sheet.schema.json` | 每张任务单的元数据与正文字段组 |
| 状态索引 | `schemas/task-state-index.schema.json` | 全部任务的运行态指针与归档指针 |
| 工具声明 | `schemas/tool-contract.schema.json` | 每个工具类别的授权角色、副作用级别与 IO 契约 |
| 能力声明 | `schemas/agent-card.schema.json` | 代理角色、能力标签、允许工具、资源范围、边界与可用性 |
| 意见交接件 | `schemas/review-handover.schema.json` | 协商轮方案意见、风险、备选、争议点与裁决 |

`schemas/contract-enums.json` 是跨契约复用的枚举取值与标识模式数据真相源（非 Schema）：适配层读取其中常量，不在自身代码里手写镜像；各 Schema 文件内的 `enum` / `pattern` 为自包含镜像，取值须与该文件一致。

两条通用规则：

1. **字段可扩展，不删除既有字段**。新增能力以附加字段承载，既有字段的语义与必填性保持稳定。
2. **开放对象**。schema 的 `additionalProperties` 允许附加字段，便于接入方在不改通用层的前提下扩展。

---

## 6. 版本与兼容性

- 契约版本用语义化版本号标识，随数据下发，消费端按版本分派解析（见 `docs/acceptance.md` 的契约口径核对）。
- 规范层与适配层分别声明版本依赖：适配层必须写明所依赖的框架版本区间（见 `adapters/README.md`）。
- 通用层承诺**只增不删**；删除既有字段或改变其语义属于破坏性变更，须显式批准并递增主版本号。

---

## 7. 边界声明

- 本仓库是**规范与契约**，不是运行时；接入方自行选择执行方式。
- 本仓库**厂商中立**：不绑定任何模型厂商、编排框架、协议实现；协议相关内容只作为概念扩展位出现（`docs/evolution.md`、`docs/roles.md`）。
- 本仓库**与任何业务无关**：不含业务实体、业务规则、业务数据与项目路径。

---

## 8. 许可

本框架以 [MIT License](LICENSE) 发布，版权人 Zoran（2026）。接入项目在适配层保留各自许可；通用层规范、schema 与模板的使用、修改与再分发遵循 `LICENSE`。
