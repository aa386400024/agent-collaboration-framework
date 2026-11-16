# RFC-0001：状态平面改为事件溯源

| 项 | 值 |
| --- | --- |
| 编号 | RFC-0001 |
| 状态 | 已接受（Accepted），落地版本 2.0.0 |
| 决策域 | 状态平面（`docs/state-machine.md`、`docs/reliability.md`） |
| 影响契约 | `schemas/state-event.schema.json`（新增）、`schemas/task-state-index.schema.json`（1.1.0）、`schemas/receipt.schema.json`（新增） |
| 相关不变量 | INV-03、INV-05、INV-06、INV-11、INV-15、INV-16 |

---

## 1. 摘要

状态索引不再手工维护，改为**由事件日志投影生成**。日志 `state/journal.jsonl` 是唯一写面（append-only），索引 `state/index.json` 是只读投影，带 `projection` 块记录 `journalPointer` / `lastEventSeq` / `rebuiltAt`。重建幂等成为可验收的硬判据。

---

## 2. 背景与问题

v1.4.0 的状态平面有三个来源同时存在：任务单上的 `status`、状态索引的 `tasks[].status`、回执里的 `finalStatus`。三者没有任何机制保证一致，实测（`reviews/evidence/contract-audit.out.txt`）能同时看到：

1. **索引多写者无锁**：编排者、执行者、验收者都可能改 `index.json`，没有版本、没有锁、没有冲突检测；并发下后写覆盖先写，`history` 出现时间倒退或跳变。
2. **迁移史可与现状脱节**：`history` 是手写数组，可以只改末条 `status` 而不追加 `history`，事后无法判断哪个是真的。
3. **索引可被"整理"**：手改索引以求好看，没有任何机制能发现。
4. **崩溃恢复靠记忆**：恢复流程写"读索引 + 读工件"，但索引本身不可信，恢复等于基于一个可能被改过的文件继续工作。

一句话：**没有"可重建"的判据，状态就是自述。**

---

## 3. 决策

采用事件溯源，但只在状态平面，不扩散到工件正文。

| 项 | 决策 |
| --- | --- |
| 写面 | `state/journal.jsonl`，一行一条 `state-event`，只追加 |
| 事件类型 | 14 种，取值由 `contract-enums.eventTypes` 定义 |
| 唯一性 | `eventSeq` 单调递增且唯一、`eventId` 唯一、`idempotencyKey` 唯一 |
| 投影 | `state_projection.project(events, journalPointer)` 纯函数；`normalize()` 做确定性排序与字段裁剪 |
| 重建 | `python conformance/rebuild_index.py --journal <日志> --out <索引>` |
| 幂等 | 不加 `--stamp` 时 `rebuiltAt: null`，同一日志两次重建逐字节一致 |
| 并发 | 单写者 + 互斥（文件锁 / 单一进程 / 串行队列），适配层声明 |
| 校验 | INV-15（索引是日志的忠实投影）、INV-16（日志唯一且单调）；V13 为重放入口 |

同时明确三条**不写进日志**的东西：工件正文、验收结论的自由文本、工具的原始输出。日志只记"发生了什么迁移"，证据在回执与工件。

---

## 4. 替代方案与放弃理由

| 方案 | 优点 | 放弃理由 |
| --- | --- | --- |
| 继续手写 JSON + 加锁 | 改动最小 | 锁只能防并发写坏，防不住"手改后声称没改"；无重建判据 |
| 索引存 git 历史，用提交当审计 | 零新增文件 | 提交粒度是"一次改动"，不是"一次迁移"；无法逐事件重放，也无法校验幂等 |
| 直接上数据库 / 工作流引擎 | 事务、锁、查询都成熟 | 属 L2 演进位；L0 阶段引入外部依赖会让"文件即真相"的定位失效 |
| 只加 `history` 校验、不引入日志 | 比现状强 | 仍无法回答"索引丢了能不能重建"，而这正是崩溃恢复的前提 |

选事件溯源而不是数据库，理由与 `docs/evolution.md` §1 一致：**模型先行、传输后置**。日志是文件，L2 迁移时它可以直接灌进数据库，不必重写契约。

---

## 5. 后果

### 正面

- 索引可重建：删掉 `index.json` 也能复原，"状态可信"从断言变成可验证；
- 迁移史成为日志的函数，不再可能"改了状态没写历史"；
- 幂等键让重复投递（网络重试、代理重启）不产生第二条事件；
- 审计链从 6 环扩到 7 环，日志成为独立可查的一环；
- 崩溃恢复有了唯一硬判据：**能不能重建**。

### 负面 / 成本

- 写状态多一步（追加事件 + 重建），需要单写者纪律；
- 日志会线性增长，需要归档策略（见 §7 未决项）；
- 适配层必须声明锁机制与单写者身份，接入成本略升；
- 误写的事件不能删（只能追加补偿事件），这对"手快写错"的团队是真代价——但这也正是审计要的。

---

## 6. 迁移方式（1.4.0 → 2.0.0）

1. 为既有索引补一条 `created` 事件，`from` / `to` 填索引当前状态，`eventSeq` 从 1 起；
2. 为每条既有 `history` 补一条对应事件，保持原时间戳（顺序与 `eventSeq` 一致）；
3. 用 `rebuild_index.py` 重建，与旧索引逐字段比对；差异只允许出现在 `projection` 块；
4. 旧索引归档为 `index.legacy.json` 留证，不参与校验；
5. 之后所有状态变化只写日志。

---

## 7. 未决问题

| # | 问题 | 现状 | 后续 |
| --- | --- | --- | --- |
| 1 | 日志归档与压缩 | 未实现；当前靠 `retention` 声明 | L2 迁移时按 `eventSeq` 分段归档，段尾写 `archived` 事件 |
| 2 | 多写者合并协议 | 明确禁止；只支持单写者 | L2 持久层承接后再评估 |
| 3 | 事件 schema 演进 | 已冻结 14 类；新增类型需主版本 | 新增前先走 RFC |
| 4 | 跨仓共享日志 | 未设计 | 归属 L3 协议化议题 |

---

## 8. 验收证据

| 项 | 证据 |
| --- | --- |
| 日志可重放 | `conformance/fixtures/valid/state-plane/journal.jsonl`（11 事件）→ `index.json` |
| 幂等 | `rebuild_index.py` 连跑两次 `cmp` 一致（CI 步骤"事件日志重建幂等"） |
| 篡改可发现 | `conformance/fixtures/invalid/state-rebuilt-diverged/` 故意让索引与日志分叉，必须被 INV-15 拦下 |
| 重复事件可发现 | `conformance/fixtures/invalid/state-journal-dup/` 必须被 INV-16 拦下 |
| 规范成文 | `docs/state-machine.md` §8、`docs/reliability.md` §8 |
| 术语 | `GLOSSARY.md` §2–§3 |
