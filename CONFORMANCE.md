<!-- 本文件由 `python conformance/gen_docs.py` 生成，勿手改；手改会被 V18 拦下 -->

# CONFORMANCE：条款 → 执行点 → 钉住它的用例

> framework 2.13.1 ｜ 不变量 32 条（ENFORCED 32 / DOCUMENTED ONLY 0 / 缺失 0）｜ 护栏 22 条 ｜ 登记反例 52 条
>
> 这张表的用途有两个，缺一不可：
> 1. **对内**：证明每条规范条款都由某段代码强制、并被某个反例钉住，而不是只写在文档里；
> 2. **对外**：它是接入 Agent 的验收清单——能照着它逐条自查，而不是靠通读全部正文自己总结。

## 0. 怎么读

| 状态 | 含义 | 允许存在吗 |
| --- | --- | --- |
| ENFORCED | 有实现、有登记反例；反例不触发即视为护栏失效 | 应当是这个 |
| DOCUMENTED ONLY | 条款在、实现不在，且写明理由 | 允许，但必须在「覆盖缺口」里列出 |
| MISSING | 有条款、无实现或无反例 | **不允许**，V18 直接失败 |

「钉住它」一列给出的是反例文件：反例必须触发所列错误码，否则 `run.py` 判该反例失效。
换句话说，**这一列就是条款的真实测试覆盖率**，不是示意。

**「约束的契约」就是适用范围。** 同一条不变量对不同接入方效力不同：只有当你真的提交某类契约时，
这条才落到你头上。列里出现多个契约名时（如 `task-sheet、receipt`），要逐个对照自己的落点，
不能只在其中一个上生效就算过。接入方核对自己的路径时，用清单里 `directories` / `statePlane` 声明的落点对照这一列。

**这张表是框架维护者自己的解读，不是第三方认证。** 机检保证的是三件事：每条条款有实现指针、
有登记反例、且反例确实被触发过；它**不保证**这些反例真的证明了该条款的全部语义——
反例由写判定的人自己写，「反例触发了预期错误码」证明不了判定逻辑写对了。
补这一点的是 `conformance/tests/test_mutation.py`：挖掉一条判定，登记它的反例必须集体失守。

## 1. 不变量（32 条）

| 条款 | 内容 | 约束的契约 | 执行点 | 钉住它 | 状态 |
| --- | --- | --- | --- | --- | --- |
| INV-01 | 任务单必填字段非空 | task-sheet | `checks.py` | `invalid/task-sheet/empty-objective.md` | ENFORCED |
| INV-02 | 状态词汇唯一 | task-state-index | `checks.py` | `invalid/state/unknown-status.json` | ENFORCED |
| INV-03 | 迁移史完整且与终态一致 | task-state-index | `checks.py` | `invalid/state/history-drift.json` | ENFORCED |
| INV-04 | 终态闭合 | task-state-index | `checks.py` | `invalid/state/completed-without-verdict.json` | ENFORCED |
| INV-05 | 迁移合法 | task-state-index | `checks.py` | `invalid/state/illegal-transition.json` | ENFORCED |
| INV-06 | 时间单调 | task-state-index | `checks.py` | `invalid/state/history-time-backwards.json` | ENFORCED |
| INV-07 | 中断必须可决断 | task-state-index, escalation | `checks.py` | `invalid/state/input-required-bare.json` | ENFORCED |
| INV-08 | 死信隔离 | task-state-index | `checks.py` | `invalid/state/deadletter-nonterminal.json` | ENFORCED |
| INV-09 | 依赖无环 | task-state-index | `checks.py` | `invalid/state/depends-cycle.json` | ENFORCED |
| INV-10 | 归档只收终态且不带运行态 | task-state-index | `checks.py` | `invalid/state/archived-still-active.json` 等 2 条 | ENFORCED |
| INV-11 | 回执与任务单、索引三方一致 | receipt, task-sheet, task-state-index | `checks.py` | `invalid/bundle-ex-301/` | ENFORCED |
| INV-12 | 门禁证据无占位 | receipt | `checks.py` | `invalid/receipt/gate-placeholder.json` | ENFORCED |
| INV-13 | 结论与范围一致 | receipt | `checks.py` | `invalid/receipt/passed-out-of-scope.json` | ENFORCED |
| INV-14 | 非通过必有原因 | receipt, approval | `checks.py` | `invalid/approval/conditions-missing.json` 等 2 条 | ENFORCED |
| INV-15 | 索引是日志的忠实投影 | task-state-index, state-event | `checks.py` | `invalid/state-rebuilt-diverged/` | ENFORCED |
| INV-16 | 日志唯一且单调 | state-event | `checks.py` | `invalid/state-journal-dup/` | ENFORCED |
| INV-17 | 风险分级可判定 | task-sheet | `checks.py` | `invalid/task-sheet/r2-without-rationale.md` | ENFORCED |
| INV-18 | 取代关系双向闭合 | task-sheet, task-state-index | `checks.py` | `invalid/bundle-supersede/` | ENFORCED |
| INV-19 | 上游被取代时依赖必须转接 | task-sheet, task-state-index | `checks.py` | `invalid/bundle-dependency/` | ENFORCED |
| INV-20 | 周期时间单调且分段非负 | task-state-index | `checks.py` | `invalid/state/timing-backwards.json` | ENFORCED |
| INV-21 | 执行器会话心跳与租约自洽 | executor-session | `checks.py` | `invalid/executor-session/heartbeat-expired.json` | ENFORCED |
| INV-22 | 交付门禁不可绕过 | agent-card | `checks.py` | `invalid/agent-card/bypass-allowed.json` | ENFORCED |
| INV-23 | 远端保护缺失时降级不真空 | agent-card | `checks.py` | `invalid/agent-card/fallback-missing.json` | ENFORCED |
| INV-24 | scope 原地追加只增不减且留痕 | task-sheet, state-event | `checks.py`、`run_adapter.py` | `invalid/task-sheet/empty-amendment.md` | ENFORCED |
| INV-25 | 重签发必须声明范围关系 | task-sheet | `checks.py`、`run_adapter.py` | `invalid/bundle-scope-delta/` | ENFORCED |
| INV-26 | scope 匹配语义与条目形式一致 | task-sheet | `checks.py`、`run_adapter.py` | `invalid/task-sheet/prefix-with-glob.md` | ENFORCED |
| INV-27 | 验收与驳回事件必须携带机读结论 | state-event | `checks.py`、`run_adapter.py` | `invalid/state-journal-no-verdict/` | ENFORCED |
| INV-28 | 索引声明的追加次数等于任务单追加条数 | task-state-index, task-sheet | `checks.py`、`run_adapter.py` | `invalid/bundle-scope-count/` | ENFORCED |
| INV-29 | 高风险交付必须由人终审；一人开发可自签，但必须显式降级并带补偿控制 | task-sheet, receipt, approval, state-event | `checks.py` | `invalid/bundle-r2-agent-signed/` 等 6 条 | ENFORCED |
| INV-30 | 高风险交付必须绑定可解析的模型身份 | task-sheet, receipt, agent-card, model-identity | `checks.py` | `invalid/bundle-r2-dangling-model-identity/` 等 2 条 | ENFORCED |
| INV-31 | 未消解分歧不得收尾 | review-handover, receipt, task-state-index | `checks.py` | `invalid/bundle-open-dispute/` | ENFORCED |
| INV-32 | 显式门禁档不得低于风险档 | task-sheet | `checks.py` | `invalid/task-sheet/alias-below-floor.md` 等 2 条 | ENFORCED |

## 2. 护栏（22 条）

| 编号 | 名称 | 实现 | 它拦不住什么 |
| --- | --- | --- | --- |
| V1 | 任务单契约校验 | `conformance/checks.py` | 只验字段形态、必填与枚举；objective 写得对不对、successCriteria 是否可真验收，机器判不了，仍靠人评审。 |
| V2 | 状态平面契约校验 | `conformance/checks.py` | 只验索引的结构与内部自洽；索引是否与真实事件流一致要由 V13 重放和适配层 A3/A4 交叉验证，本条单独看等于信任被检对象。 |
| V3 | 工件指针存在性 | `conformance/checks.py` | 只验指针指向的文件在仓里；文件内容是否真能支撑结论（比如测试报告里到底跑没跑），本条不判。 |
| V4 | 相对链接可达 | `conformance/checks.py` | 只验仓内相对链接；外链过期、域名失效、需要鉴权才可访问的目标，一律不在覆盖内（离线环境也无法判定）。 |
| V5 | 编码一致性 | `conformance/checks.py` | 只验字节层面的编码、BOM 与行尾；编码正确但字写错（同音错字、术语混用）它看不出来。 |
| V6 | 工具契约校验 | `conformance/checks.py` | 只验工具声明的形态；声明与实际权限边界是否一致（声明只读、实际可写）属运行时审计，不在静态检查能力内。 |
| V7 | 其余契约族校验 | `conformance/checks.py` | 覆盖审批、升级、交付包、审查交接、协议视图、适配层清单、策略包等契约的公共形态；每份契约的流程语义（审批是否真被使用、升级是否真被响应）不在其中。 |
| V8 | 不变量校验 | `conformance/checks.py` | 只覆盖已登记且已有反例的失效形态；未知失效模式不会自己冒出来——反例集就是本项目的真实测试覆盖率，它比文档可信度更重要。 |
| V9 | 模板↔schema 漂移 | `conformance/checks.py` | 只验模板占位与 schema 字段集合对齐；模板里的说明文字是否误导读者，不判。 |
| V10 | README 索引覆盖 | `conformance/checks.py` | 只验 README 里出现了这些文件名；文件描述是否准确、分类是否合理，不判。 |
| V11 | CHANGELOG 同步与顺序 | `conformance/checks.py` | 只判「改了规范面有没有带 CHANGELOG 条目」以及条目顺序；条目内容是否如实描述改动，仍需评审。 |
| V12 | 版本三轴一致 | `conformance/checks.py` | 只锁版本号在 versions.json、schema $id、CHANGELOG 三处一致；某次改动是否真属 breaking、compatibility 区间写得对不对，靠人判定。 |
| V13 | 事件日志重放幂等 | `conformance/checks.py` | 只证明同一日志重放两次结果相同（确定性）；投影规则本身是否符合规范语义，本条不能替代 V2 与 INV 系列。 |
| V14 | 枚举镜像一致 | `conformance/checks.py` | 逐值比对真相源与镜像；如果真相源本身写错，镜像会忠实地一起错——一致性不等于正确性。 |
| V15 | 适配层合规入口 | `conformance/adapter/run_adapter.py` | 只验接入仓里能读到的事实：清单、日志、索引、任务单、回执、策略包、workflow 文本、roleBindings 声明的执行方名、policyAnchors 指向的锚点文本。执行方名背后是不是真的两个人、有没有真的分开评审，机器判不了（A9 只判「声明是否自洽且有豁免记录」）；锚点文本在不在，判不了「引用的那条规则是否仍然是对的」；门禁在真实分支保护下是否真的拦住了一次越界提交，只有一次真实的越界尝试能证明。A11 判「通用不变量是否真的跑起来了」——数据面装载失败、无可装载路径一律阻断，因为「不变量一条都没命中」与「不变量根本没跑」在结论上无法区分，混为一谈等于把没接的闸门记成绿。 |
| V16 | 通用层中性占位 | `conformance/checks.py` | 只判断形态（项目标识 / 项目目录 / 工具链命令 / 本机路径）；换一种写法（简称、别名、变量拼接）即可绕过，它挡的是无心之失，不是刻意规避。 |
| V17 | 护栏编号自洽 | `conformance/checks.py` | 只锁「编号在四处同一口径」；编号对应的语义是否依然成立、某条护栏是否已经名存实亡，本条不判。 |
| V18 | 对外入口与生成物自洽 | `conformance/checks.py` | 只比对生成物与真相源是否一致、入口件声明的文件与命令是否真实存在；入口件写得够不够清楚、够不够短，仍靠评审。 |
| V19 | 合规台账自洽 | `conformance/checks.py` | 只证明台账与看板等于由收件箱重算的结果、未登记回传为零；不证明报告本身未被伪造（自报属性），不证明接入方运行时行为合规，也不判「必须全员绿」——健康度由 collect_reports.py --strict 在周检里判。 |
| V20 | 门禁分档完备 | `conformance/checks.py` | 只证明每个检查阶段都被分进了某一档、档位词表与 gateProfileFloor 同源且随风险单调不降；不证明档位分得合不合理（R1 该不该跑 fixtures 是判断，不是校验），也不证明有人真的在高风险任务上用 full 档——那要靠回执里的 gateProfile 与门禁结果对齐。 |
| V21 | 文档条数口径 | `conformance/checks.py` | 只覆盖 DOC_NUMBER_CLAIMS 里登记过的句子：登记之外的数字（散落在正文、CHANGELOG、示例注释里的条数）它看不见；也不判断措辞是否仍然准确，只判断「这条断言还在、且数值等于真相源」——把一句话改写得看不出是断言，就能绕过它。 |
| V22 | 接入指引同源 | `conformance/checks.py` | 只证明接入手册与机读清单的步骤 id、槽位逐项一致，指南里给出的仓内路径真实存在，声明的兼容区间含当前框架版本，且登记的配套仓地址出现在 README 里；不判断步骤内容是否正确、命令是否在别的平台上也能跑，也不证明接入方真的按它做成功了——那要靠适配层报告与台账。 |

## 3. 接入方验收清单（祈使句，照着做）

1. 先读 `AGENTS.md`，按它给的真相源优先级取版本与编号，**不要**从 README 概述或旧会话推断当前协议。
2. 复制 `examples/example-adapter-manifest.json` 为接入仓的清单，把目录、状态面、门禁命令、策略包换成接入仓的真实取值。
3. 在接入仓根执行 `python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --report-json acf-report.json`，**报告为绿才算接好**，自我判断不算。
4. 把同一条命令挂进接入仓 CI，并用 `--level must` 卡住合并；「已挂 CI」必须能被报告证明，不能被声明。
5. 逐条核对本表第 1 节里 `applies` 命中你所用契约的条款，每条都要能指出在接入仓的哪份数据上生效。
6. 有 `DOCUMENTED ONLY` 条款且落在你的路径上时，在接入仓写明补偿措施——不要假设闸门替你兜住了。

## 4. 覆盖缺口（自动生成）

无缺少实现或反例的不变量。

「无缺口」只针对**有没有实现指针、有没有登记反例**这一层。它不代表反例的语义强度足够，
也不代表这些条款在你那条接入路径上的判定顺序是对的——前者的证据是变异测试，后者要靠真实接入仓的第一轮跑。

---

本表由 `conformance/gen_docs.py` 从 `schemas/invariants.yaml`、`conformance/expected.json`、
`conformance/guard-registry.json` 与实现源码渲染；任一处手改都会与真相源不一致，由 V18 拦下。
