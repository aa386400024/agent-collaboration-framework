# 变更记录

本项目遵循[语义化版本](https://semver.org/lang/zh-CN/)。

版本号含义：

| 位 | 递增条件 |
| --- | --- |
| 主版本 | 契约破坏性变更（删除既有字段，或改变既有字段语义） |
| 次版本 | 向后兼容的新增（新增可选字段、新增规范章节、新增示例） |
| 修订号 | 不改变契约的文档修正（措辞、表格、错别字、链接） |

框架层的稳定承诺是**字段可扩展、不删除既有字段**。主版本号递增只发生在破坏性变更被显式批准之后。

---

## [2.12.0] - 2026-12-15

把「判据归框架」这句话从口号变成机制：框架侧补齐最后一块能力，接入仓因此**可以删掉自己那套判据复刻**，而覆盖不会减少。

### 新增：A11 阶段——对接入仓数据面求值通用不变量全量 32 条

此前 `run_adapter` 只跑 INV-24…28 五条不变量，其余 27 条只在框架仓自身求值。接入仓若想被全量判据覆盖，只能自己再实现一遍——于是出现了同一批数据在两个闸门下结论相反的情况（仓内按旧契约判绿，框架按当前契约判红，而两边都声称自己合规）。

本阶段把 `checks.invariants()`（通用实现，只依赖 `Facts` 结构，不依赖框架仓路径）直接接到接入仓数据面上：

- 事实面从清单声明的目录装载：任务单 / 回执 / 状态索引 / 事件日志；
- 装载口径与 A5 / A6 完全一致（同一套 glob 与解析），不会出现「A5 说 111 张、通用不变量说 1852 张」这种自相矛盾的数字；
- 历史存量按清单 `legacyTolerance` 划切点，在**装载阶段**就不进事实面（不是在命中后按错误码筛白名单——那样每加一条判据就要改一次白名单，漏改的那条会让历史债被当成新事实阻断，或反过来）；
- 事件日志是 append-only 历史流，切点按 `eventSeq` 划（与 A3 同口径）。

实测：接入仓 A 的 821 张任务单，通用不变量判出 714 条，与 A 码试判的 715 条几乎完全重合（差 1 条是 CI 声明）。**这证明框架判据能独立复现接入仓的全部红项**——接入仓的复刻是纯冗余，删掉不丢覆盖。

### 修复：事实装载器硬绑框架仓根

`facts_from_dir()` 与 `rel()` 原先假定路径都在框架仓内，仓外路径直接抛 `ValueError`——「拿框架判据去判接入仓」这件事在第一步就崩了，判据只能留在框架仓自己用。

- `rel()` 接受可选 base；仓外路径回退绝对路径，仓内路径按 base 显示相对路径（两仓报告形状一致，跨仓对比才成立）；
- `_guess_contract()` 新增 `strict` 参数：接入仓数据面混着大量非契约文件（工具声明、清单、策略包、纯业务 JSON），它们不是「坏数据」只是不属于任何契约，推断不出时跳过而不是中断整轮装载。

### 新增：判据单一化改造方案文档

`docs/adapter-conformance-single-source.md` 写清拆分边界：**判据层归框架（唯一），运行时层归接入仓（落单 / 领单 / 提交 / 归档的事件写入、投影重建、版本控制动作、CI 编排），配置层归接入仓（写成机读清单由框架消费）**。分界线不是代码量，是「谁有权定义什么算合规」。

契约面零变更：18 份契约、枚举、不变量一律不动，既有接入方无需改任何数据。

---

## [2.11.1] - 2026-12-15

修一个会让接入方**照文档做却撞墙**的文档缺口。

### 修：适配层文档漏了 `conformance.ci`，而 A8 判它是 must 阻断

A8（门禁挂载取证）的判据是「清单声明 `conformance.ci.workflowPath` → 文件存在 → 文件里真的调用了校验命令 → 没有吞失败的写法」，四步任一不成立即 must 级 error。但 `adapters/README.md` §3.8 的字段表与 §4 的声明骨架里**只有 `command` / `ciHook` / `unknownEnumPolicy`**，没有 `ci` 这一块——而 `docs/adapter-conformance.md` §2.4 与 schema 的 `conformance.ci` 说明里都写着它。

后果是实打实的：一个真实接入仓完全照着 `adapters/README.md` 的字段表写清单，跑 must 档必然被判 A8 error，却找不到自己漏了什么。

- §3.8 字段表补 `conformance.ci.workflowPath` 与 `conformance.ci.command`，并写明「`conformance.ci` 不是可选项」及 `ci.command` 该填**自己 workflow 里真正写的那个命令**（默认关键字填了却没出现，只会被判成「未调用」）。
- §4 声明骨架同步补上 `ci` 子块。
- 顺带订正 §1.1 的「六个阶段」——它后面列的是七个。

契约面零变更：18 份 schema 与 templates 逐字节不动，既有接入方无需改任何数据。

---

## [2.11.0] - 2026-12-15

把「接入」这一侧也做成机器可读的。此前本仓有完整的规范、契约与闸门，但**别的项目要接进来，只能读文档自己拼**：没有一份可以交给对方 Agent 照着执行的稿子，也没有办法证明这份稿子没过期。

### 增：接入手册（人读版 + 机读版）

- `docs/agent-onboarding.md`：两条轨道的可执行步骤（轨道 A 只要一张看板页面；轨道 B 完整接入），每步给出**目的、动作、验证、失败处置**；占位符集中成表，接入方照单替换。
- `docs/agent-onboarding.json`：同一份内容的机读副本——步骤 id、槽位、命令模板、验收口径、配套仓地址。既给 Agent 读，也给工具读。
- 机读副本的版本字段用 `version` 而不是 `contractRef`：这份文件不是契约，冒充契约引用会让 Agent 去解析一份并不存在的 schema——「机器可读」的前提是它说的话都能兑现。

### 增：护栏 V22「接入指引同源」

手册与机读副本必须同源，否则两份各说各话、接入方照着做必然卡住。V22 逐项比对两者的步骤 id 与槽位（双向：多一个少一个都判红）、核对指引里给出的每个仓内路径真实存在、检查声明的兼容区间含当前框架版本、确认两个配套仓的地址出现在 README 里。

仓库级护栏没有「一份坏契约」可造，证据用 `conformance/tests/test_onboarding.py`：注入七种改坏（缺槽位 / 步骤 id 对不上 / 冒出未声明占位符 / 路径不存在 / 互指地址断裂 / 兼容区间排除当前版本 / 验收口径被删空），断言闸门随之变红。

### 补：手册自包含——贴一份给 Agent 即可起步

上一版手册步骤虽完整，但填充清单时仍要回仓里读 `examples/example-adapter-manifest.json`（132 行 JSON）。本版把**清单骨架**整段内嵌进手册：骨架带占位符、填完即可被校验器接受，接入方拿到**一份文件**就能起步，不必再翻仓里别的文件。

- 手册第 2 节内嵌完整 `adapter-manifest` 1.2.0 骨架（可复制即用）+ 六条填写约束；第 3 节给出接入方会被按哪些契约、哪个版本判定，并写明固化契约包**含什么、不含什么**（含 schemas 与导出器，不含校验器与重建脚本——那两样随框架仓 checkout 走）。
- 机读副本新增 `manifestTemplate` 与 `contractRequirements`；槽位从 17 个增到 23 个（新增项目标识、门禁命令、CI 工作流路径、执行方标识、规则文件路径、锚点原文）。
- V22 增三路判定：手册必须恰好内嵌一个 ```json 骨架块、它与机读副本的 `manifestTemplate` 逐字段一致、**它必须过 `adapter-manifest` 契约**；另加一条「手册声明的契约版本必须等于真相源」。证据是 `conformance/tests/test_onboarding.py` 增三例改坏注入（骨架与副本不一致 / 骨架不合契约 / 契约版本与真相源不符）。

### 改：README 重写与两仓互指

- README 按「定位 → 三仓关系 → 三条上手路径 → 导览 → 契约与护栏」重排；逐版改动不再在 README 里复述历史（看 `CHANGELOG.md`）。
- 新增「三个仓的关系」一节：本仓给契约与导出器，`dashboard-kit` 给页面，接入仓给状态面——**接入方两个仓都引入才对**；数据流与三条边界写清。
- 两个仓的 README 互相引用。这条约定本身由 V22 机检：地址写进接入手册，就必须出现在彼此的 README 里，否则判红。

### 边界

- 契约面**零变更**：既有契约、枚举、不变量一律不动，既有接入方无需改任何数据。
- V22 只证明手册与清单同源、路径真实、区间合理、互指闭合、**内嵌骨架真的能被校验器接受**；**不判断步骤内容是否正确、命令是否在别的技术栈上也能跑**，也不证明接入方真的按它做成功了——那要靠适配层报告与台账。
- 「自包含」的口径是「不必翻仓里别的文件即可起步」：跑校验（B4）与出看板（A2）仍需要框架仓 checkout——校验器与重建脚本不在固化契约包里。
- 接入手册声明的兼容区间下限是 2.10.0（导出器与契约包自 2.10.0 起可用），不是 2.11.0。

### 兼容

纯加法：新增两份文档、一条护栏与一条单测；契约面零变更，既有接入方无需改任何数据。

---

## [2.10.0] - 2026-12-15

把 2.9.0 定的看板数据块契约，从「规范写了六步」推进到「**有东西可拿**」。此前接入方要产出数据块，只能照着 `docs/dashboard-contract.md` §5 从零写一遍导出器：读索引、读事件日志、算欠账、算摘要、填出生证明——每一步都可能写错，而写错了也没有闸门会告诉你。本版给出参考实现，并把分发链路打通。

### 增：`tools/dashboard-export.mjs` 参考实现（随 tag 分发）

- **零外部依赖**：只用 Node 内置模块，不 import 任何接入仓内部模块；可复制到任意目录对任意接入仓运行。
- **参数化到任意接入仓**：`--root`（接入仓根，缺省进程 cwd）/ `--manifest`（适配层清单，缺省按契约文件名 `adapter-manifest.json` 有界发现，命中多份报错不猜）/ `--out`（产物路径）/ `--framework`（框架契约目录）/ `--cadence-hours`（陈旧周期）。
- **出生证明实读**：`commit` 从接入仓的 git HEAD 实读，`frameworkVersion` 从契约同目录 `versions.json` 实读——不再硬编码版本号。此前硬编码的 `2.9.0` 会在框架升版后悄悄过期，而且没有任何检查会叫。
- **判定规则来源可溯**：规则摘要写进 `provenance.rulesDigest`，来源写进 `provenance.rulesSource`（框架契约文件 / 接入仓固化的契约包 / 内置兜底副本），口径漂移因此是可见的。
- **两条拿法**：克隆框架仓直接用 `tools/dashboard-export.mjs`；或把某个版本的契约包整目录 vendor 进自己的仓，导出器就在包的 `tools/` 下，契约包完整性校验会逐文件核对它的 SHA-256。

### 增：规范面补齐「编排目录约定」

`docs/dashboard-contract.md` §5.2 写清参考实现从编排目录（= 适配层清单所在目录）的哪几个位置读改进台账、工具审计、Agent Card、工具契约与交付包，以及缺哪样时按空集合产出对应区块、不报错。规则来源顺序与缺省参数表见 §5.1。

### 增：通用层新目录纳入中性扫描

`tools/` 纳入 V16（通用层中性占位）的扫描根。**新目录不纳入扫描等于给它开绿灯**——这正是本次补上的缺口：导出器里只要出现接入方的目录布局或工具链命令，现在会被拦下。

### 边界

- 本仓**仍不产出页面**，仍不判页面与数据块是否一致（见 `docs/dashboard-contract.md` §7）。
- 参考实现是**参考**，不是唯一路径：接入方自写导出器同样合法，只要产出的数据块过同一份 schema、区块集合与能力声明一致。
- 通用层**不写死任何接入仓的目录与命令**：清单在哪、产物落在哪、门禁怎么跑，都由接入仓自己的命令给出（`CONTRACTS.md` §2）。

### 兼容

纯加法：契约面零变更（`dashboard-block` 仍 1.0.0，既有契约、枚举、不变量一律不动），既有接入方无需改任何数据；不取用该工具也不影响任何既有判定。

---

## [2.9.0] - 2026-12-14

给「看得见」补一份契约面：**看板数据块**。此前可视化页面没有契约——页面读哪些字段、哪些区块该出现，全由页面作者临场决定。结果是真实接入仓的看板丢了二十多个任务字段（范围、验收标准、门禁结果、风险等级、时间轴全丢），页面显示的「当前状态」因此既不完整，也无从核对。

### 增：dashboard-block 看板数据块契约（1.0.0）

- **八个核心区块恒在**：`freshness`（新鲜度与来源指纹）、`debts`（还欠什么）、`queue`（队列概览）、`tasks`（任务看板）、`exceptions`（死信 / 返修 / 待批）、`improvements`（改进台账）、`capabilityGaps`（能力缺口）、`tooling`（工具调用审计、工具契约与交付包）。
- **六个能力区块由能力声明一一控制**：`executorSession→agents`、`gateAssurance→gateEvidence`、`timing→timeline`、`dependencyResolution→dependencyTransfer`、`scopeAmendment→scopeAmendments`、`policyPacks→policyHits`。声明 `unsupported` 则该区块**不得出现**，声明 `supported` 则**必须出现**，`partial` 不判。区块取舍因此由接入方的能力声明决定，不由页面作者决定——照实渲染等于替一个从未实现的机制背书。
- **欠账判定写进契约**：任务单缺验收标准（对应 INV-01）、门禁只有通用项、能力未支持、能力部分支持、数据陈旧，各带 `basis`（依据）与 `refs`（可核对的出处）。此前「还欠什么」是页面作者的临场判断，现在是契约规定的常驻区块。
- **数据块自带出生证明**：`repo` / `commit` / `frameworkVersion` / `indexPointer` / `journalPointer` / `lastEventSeq` / `indexDigest`（sha256）。没有它，页面上的数字无法追溯到「哪份状态面」，等于没有证据。
- **判定口径也要有出生证明**：`provenance.rulesDigest` 记录本次欠账判定实际所用规则的摘要（按 `x-acf-debt-rules.canonicalization` 的规范序列化算 sha256），`rulesSource` 记录规则来自框架仓契约文件、接入仓固化契约包还是内置兜底副本。规则口径变了而数据块看不出来，等于欠账结论无从追溯；降级到内置副本时摘要必然与契约不符，**必须被看见，不能静默接受**。
- 新契约随 V7 契约族校验一并生效：数据块须过 schema，且区块集合须与能力声明一致（`unsupported` 却带区块、`supported` 却缺区块都判失败）。正例一反例四，登记在 `conformance/expected.json`。

### 边界（这份契约不保证什么）

- **不保证页面好看**。本仓只定「该显示什么、数据从哪来、怎么证明没过期」；「用什么渲染」是接入方的自由，渲染质量由接入方负责。
- **不保证数据是新的**。数据块是构建期快照，页面必须显示生成时间与摘要；`eventSeqMatch` 为假时须显式提示，而不是默默显示旧值。新鲜度由 CI 重建保证，不由本契约保证。
- **不判页面与数据块是否一致**。页面渲染错了（例如把验收标准画丢了），本仓无从发现——那是接入方组件测试与视觉回归的职责。本契约保证数据块的形状，不保证页面的正确性。

### 兼容

纯加法：既有契约、枚举、不变量零变更，既有接入方无需改任何数据；不产出看板数据块也不影响任何既有判定。

---

## [2.8.1] - 2026-12-14

修 2.8.0 落地当天就暴露的一处假红。**没有外部报告提示，是真接入仓第一次挂载时自己撞出来的**。

### 修：A8 把「在注释里解释这个模式」判成了吞失败

- 判据原本是 `"continue-on-error: true" in text or "|| true" in text`，扫的是 workflow **原始文本**。于是给接入仓新写一个专用 workflow、在文件头顶写明「同目录 full.yml 里有一个按设计非阻断的步骤（`continue-on-error: true`）」，A8 立刻报「存在吞掉失败的写法，门禁形同虚设」——门禁把**解释**当成了**违规**。
- 改为先剥 YAML 注释（行首 `#` 与行尾 ` #...`）再判。注释不执行：写在注释里的话既不是证据，也不是违规。
- 同时收紧另一半：`command`（默认 `run_adapter`）也只在正文里找。**命令只出现在注释里不算挂载证据**——「以后可以跑 run_adapter」不是「已经在跑」。
- 新增 `CiMountCase` 四例：未声明判阻断、真吞失败判阻断、注释里提到该模式不判违规、命令只在注释里不算证据。`test_adapter_governance.py` 现 17 例。

### 边界（A8 仍然判不了什么）

- **仍然按整个文件判，不按「调用命令的那一步」判**。同一个 workflow 里若真有一个与门禁无关的非阻断步骤用了 `continue-on-error: true`，A8 仍会报。绕开办法是给门禁单独一个 workflow（这也是本次真实接入仓采用的做法）；要按步骤判，得先把「哪一步是门禁」定义清楚，留到有第二个真实接入方按步骤混排时再做。
- 剥注释只处理 `#`。YAML 里 `run: |` 块内的 shell 注释（同样以 `#` 开头）也会被剥掉，这是刻意的：`# make test || true` 在 shell 里同样不执行。

---

## [2.8.0] - 2026-12-14

适配层升版批次。把此前**登记为非目标的三项**一次落点：`roleBindings`（A9）、`policyAnchors`（A10）、策略包 `exemptions[]`（豁免治理 + 僵尸策略告警）。三项的共同点是同一个失效模式——**规则写在散文里、声明了也没人读、豁免了没人记得**，它们都不会让门禁变红，所以一直没被修。

### 落：验收的人不能是干活的人，这句话现在可判了（A9，`NON-GOALS.md` #12 退役）

- `adapter-manifest` 1.1.0 → 1.2.0，新增可选 `roleBindings[]`：`role`（取值沿用 `docs/roles.md` 词表）+ `executor`，兼任时补 `separationOfDuty: independent|waived` 与 `waiver{reason, approvedBy}`。
- A9 判两件事：同一角色不得登记两个执行方（有歧义时没人能说清责任）；`executor` 与 `reviewer` 是同一方时必须 `separationOfDuty: waived` **且** waiver 带 `reason` + `approvedBy`——缺任一字段按谎报判阻断。
- **一人开发不是例外条款，是必须显式降级**：`waiver` 的作用不是给自签开绿灯，是把「我只写了个名字」和「确实只有一个人、并且我知道代价」分开。前者与后者在文件上看起来一样，只有这两个字段能把它们区分开。
- **为什么不设必填**：设必填会让 `examples/example-adapter-manifest.json` 与真实接入仓一次性判死，重演 2.6.1「收紧词表不留迁移窗口」的代价。字段缺省只 `warn`，声明后才判。

### 落：任务单引用的条款被改写了，现在会被发现（A10，`NON-GOALS.md` #14 退役）

- `adapter-manifest` 1.2.0 同时新增可选 `policyAnchors[]`：`file`（仓库相对路径）+ `anchor`（必须逐字出现的文本）+ `rule`（这条锚点守什么），可选 `scope`。
- A10 判两件事：锚点所在文件必须存在；锚点原文必须逐字出现在该文件里。文档改写、条款删除、文件搬家都会让引用悬空，而人读「见 `docs/x.md#§3`」看不出问题。
- 落点前它是最糟的一类状态：规范把它当正式映射项讲、schema 的 `additionalProperties: true` 静默接受、`run_adapter.py` 从不读——**接入方以为自己声明了，闸门什么也没查**。
- 实测抓到一次：示例清单初稿拿 `docs/receipt-contract.md` 的「验收结论」当锚点，该文件里根本没有这四个字（真实表述是「七组字段一个都不能少」）。这条错在人体感上完全合理，只有逐字比对能发现。

### 落：豁免必须有人负责、必须到期；从不命中的规则要被点名（`NON-GOALS.md` #17 退役）

- `policy-pack` 1.0.0 → 1.1.0，新增可选 `exemptions[]`：`ruleId`（pattern `^POL-[0-9]+$`）+ `reason` + `owner` + `expiresAt`（date-time），可选 `scope`。前四项 required。
- A7 扩三项判定：豁免引用包里不存在的规则 → error；`expiresAt` 已过 → **按原级别阻断**（不是降级、不是忽略）；有效豁免把该次命中降为 warn 并计入「被豁免抑制」计数，报告里带到期时间与 owner。
- **没有到期的豁免等于永久静音**，和删掉规则没有区别——这是 `expiresAt` 必填的唯一理由。
- 新增**僵尸策略告警**：规则声明了却从未匹配到任何任务单，给一条 warn。规则没死，但它也没在把关；`when` 条件写错或规则该删，两种都靠这条暴露。
- 示例清单与策略包同步补齐三项新字段，`examples/adapter-demo` 仍是 0 error / 0 warn（`test_adapter_demo_runs_clean_from_repo_root` 断言 warn 为空，所以示例里不能留「未声明」的警告）。

### 落：注册表、测试、文档与生成物

- `conformance/guard-registry.json` V15：`subcodes` 与 `levels` 增 `A9`、`A10`，二者均 `must`——理由与 `A7` 是 `should` 并不矛盾：A9/A10 的字段可选，级别只在「已声明」之后生效，不会把存量仓判死；而 A7 是接入方自己写的阈值，红了可能只是还没谈拢。V15 的 `limit` 同步写清 A9/A10 判不了什么（执行方名背后是不是真的两个人、引用的规则本身是否仍然正确）。
- 新增 `conformance/tests/test_adapter_governance.py`（13 例）：未声明只 warn、兼任无 waiver 判阻断、waiver 缺字段四种组合、同一角色两个执行方、锚点文件缺失、条款被改写后悬空、豁免命中降级、过期豁免重新阻断、豁免引用不存在的规则、僵尸策略告警。
- `test_entry.py` 的 A 码测试改为**从注册表 V15 读子码集**并做数字序比较——原实现写死 `A1..A8` 且用字典序，`A10` 会排在 `A2` 前面而误报；顺带加一条「A 码必须从 A1 连续编号」。
- 文档：`adapters/README.md`（映射项 #4 / #6 从「当前无机读落点」改为已落地，§3.4 / §3.6 写清字段与纪律，§4 骨架换成真实字段）、`docs/adapter-conformance.md`（A1–A8 → A1–A10，补两条典型失败，收敛顺序并入 A9/A10）、`docs/policy-packs.md`（新增 §4.1 豁免）、`CONTRACTS.md` §1、`README.md` 目录树、`AGENTS.md` 首行版本与 §6、`NON-GOALS.md`（#12 / #14 / #17 移入 §2 并保留原编号；顺手修掉表中间一条把 15–19 切出表格的横线）。
- 生成物按真相源重渲染（`gen_docs.py` 两遍，第二遍 0 份更新）。

### 边界（这一版判不了什么）

- **A9 判不了「两个执行方名背后是不是真的两个人」**。它判的是「声明是否自洽，以及兼任有没有留下谁批准的记录」。把同一个人写成两个名字仍能通过——这是文本判据的天花板，写进 V15 的 `limit` 而不是等别人发现。
- **A10 判不了「引用的那条规则是否仍然是对的」**。它只回答「这句话还在不在文件里」。条款还在但语义被反转（「必须」改「可以」），锚点照样通过。
- **豁免 scope 目前不参与判定**：`scope` 只做登记，A7 仍按整包豁免处理。按任务粒度豁免要先把 scope 语法（任务标识 vs glob）定下来，留到有真实需求时再开——先做一个半成品粒度判定，比没有更坏。
- **僵尸策略告警可能误报**：`when` 条件针对的任务类型本季度还没出现（例如只在 R2 任务上生效的规则），也会被点名。这是刻意选择：宁可让人回一句「这规则本季度没触发是正常的」，也不要让它静默躺平。

---

## [2.7.2] - 2026-12-14

第四份外部材料（`reviews/2026-12-14-开源对标扫描报告.md`，对标 A2A TCK、a2a-rust 条款账本、JSON Schema Test Suite、SLSA、SARIF、OPA、OpenSSF Scorecard、AGENTS.md 实证研究）的落地批次。**只落四件、其余五件登记为非目标**——这份材料里有好几条正确但会削弱闸门的建议，照单全收等于把「零失败」换成「不超过已知失败」。

### 落：护栏被挖空成「永远通过」，现在会被抓到（对标 §2.1）

- **静态检查的变异覆盖**。此前的 `test_mutation.py` 只覆盖四处：schema 校验、不变量求值、中性扫描、预期错误码。V1 到 V21 里真正跑在仓库自身上的 18 条静态检查**没有任何变异覆盖**——把 `check_doc_numbers` 改成立刻 `return`，反例集不会红、单测不会红，闸门从此永远通过而无人察觉。
- 新增三例：每条静态检查必须真的产出检查项（产出 0 项等于没写）；把任意一条换成空实现后它的产出必须归零（否则「挖空」这件事不可见）；静态检查产出的错误码必须在护栏注册表里（凭空造一个 V99 会让 V17 的编号口径失真）。
- **它拦不住「条件写反成恒真」**——这是能力边界，写在这里而不是等别人发现：那条要靠 fixture 的语义反例，而仓库级护栏没有「一份坏契约」可造（见 `CONTRACTS.md` §3.3）。

### 落：漏写 `newline` 从「靠人记得」变成「结构上不可能」（对标 §6）

- 同一个失效模式在 2.7.0 与 2.7.1 各出现一次：脚本 `write_text()` 漏 `newline="\n"` → Windows 写出 CRLF → V5 扫到未跟踪文件 → **跑一次脚本就让下一次闸门自举失败**。
- 两次都是「发现一处修一处」。新增 `conformance/tests/test_write_hygiene.py`：用 AST 扫 `conformance/**` 与 `reviews/evidence/**` 的每个 `.write_text(` 与文本模式 `open(..., "w")`，没有显式 `newline=` 就失败并给出行号。用 AST 不用正则，是因为跨行与嵌套参数正是漏判高发处——而漏判正是这个测试要防的东西。
- 单测目录排除在外：它们的写入目标全是 `tempfile` 临时目录，不进仓也不在 V5 扫描集内（已逐处核对）。

### 落：CONFORMANCE 写清「这条对谁生效」与「这张表能证明什么」（对标 §2.2）

- §0 增两段：**「约束的契约」就是适用范围**——同一条不变量对不同接入方效力不同，列里出现多个契约时要逐个对照自己的落点；**这张表是框架维护者自己的解读，不是第三方认证**——机检只保证「有实现指针 / 有登记反例 / 反例被触发过」，不保证反例真的证明了条款语义。
- §4 增一句：**「无缺口」只针对有没有实现指针与登记反例这一层**，不代表反例语义强度足够，也不代表你那条接入路径上的判定顺序是对的。
- 列名从「应用契约」改为「约束的契约」，避免被读成「这些契约都受它约束」。
- 更正材料里的一处误判：报告称 §1 缺 `applies` 维度、需要新增一列——实际这一列一直在（原列名「应用契约」），缺的是**对它含义的解释与自证边界声明**。

### 落：出生证明从「我说是这个提交」升级为「我证明是这些内容」（对标 §2.5）

- `adapter-report` 契约 1.0.0 → 1.1.0，`provenance` 增可选 `subject[]`（`name` + `sha256`）。
- `run_adapter.py` 每次生成报告时为**判定所依据的事实**算摘要：清单、事件日志、状态索引、任务单（按文件名排序，同一输入永远得到同一份 subject）。门禁读什么就证明什么，不覆盖全部源码。
- **为什么是可选而非必填**：必填会让 `compliance/reports/` 里的六份历史报告一次性判非法——那是把「补能力」变成「删证据」。新报告一律带，历史报告继续合法。
- 这一条堵的洞很具体：`commit` 只证明报告在某个提交上生成，工作区被改过、stash 未清、产物漂移时**同一提交能出两份结论**，台账上看不出区别。

### 落：`auth-required` 与 A2A 同名态语义相反，写明（对标 §3.1）

- A2A 侧 `auth-required` 是**活态**（需要客户端动作、后继 `working`）；本仓是**冻结**（禁止进入、出边为空）。同名反义，桥接时必然踩。
- `docs/state-machine.md` 与 `GLOSSARY.md` 写明：**桥接必须映射为本仓的 `input-required`**，不得按同名直通。冻结决策不改——它有道理（少两个近似中断态），缺的只是这句警告。

### 不落：五条按 NON-GOALS #15–#19 逐条登记

- **#15 已知缺陷基线门禁**（材料称为「最值得做的一件事」）。**不同意现在做**：它天然是绕过口，只要一条失败能被登记成「已知」，闸门就再也无法把它变成红。要落地必须先有真实事故驱动（2.6.1 那种），并同时定下「谁有权登记、多久必须处置、超期是否降为阻断」。缺这三条时引入基线，等于把「零失败」静默换成「不超过已知失败」。
- **#16 SARIF 与跨版本指纹**：格式现成，但指纹稳定性口径没定（换一行代码就变指纹等于没追踪），且当前没有 Code Scanning 消费方。
- **#17 策略豁免治理与僵尸策略告警**：要改 `policy-pack` 契约 + 新适配层子码，与 2.8.0 的 `roleBindings` / `policyAnchors` 同批做，不重复开迁移窗口。
- **#18 `AGENTS.md` 对照实验**：方向认同（材料引用的实证结论是「指令类有用、仓库概览类无用」），但需要 5–10 个真实任务集才能测。**在测出结果前不动 `AGENTS.md` 的厚薄**——不做未经验证的改动。
- **#19 A2A 桥接与 OTel GenAI 对齐**：先有 2–3 个真实接入方再谈，否则写进去的是「我们猜的映射」。

### 边界（这一版没做什么）

- 没有引入外部 oracle（JSON Schema Test Suite 那套）：ACF 的反例是自己写的，这个自证边界已写进 CONFORMANCE §0，补它的是变异测试而不是第三方用例集。
- 没有跑 OpenSSF Scorecard 取外部评分：那需要在 CI 里跑外部工具，属于下一批。
- `policy-pack` 断言仍无「命中反例」：材料指出的第一条（策略写错的方式是「永不命中」，表现为 PASS）成立，与 #17 一起做。

## [2.7.1] - 2026-12-14

第二轮外部扫描（`reviews/2026-12-14-企业级标准扫描报告-第二轮.md`，9 条新增发现 ACF-S-25…S-34）的工程面收口。patch 级：不新增护栏编号、不改任何契约的 `$id` 词表，V12 与 V21 是在既有护栏里各加一路判定。

### 修：闸门自己的两处「判了等于没判」

- **V11 基线退化（ACF-S-25/26）——报告里说反了：不是假红线，是假绿。** 旧实现在 base 模式下 `git diff <base>...HEAD` 为空时，改动集 `governed=[]`，"未触及规范面"恒真，于是**静默通过**：`--changelog-base HEAD`、以及 HEAD 就是 `origin/main` 时的 `--changelog-base origin/main`，都拿得到绿灯。一个不查的闸门比一个报错的闸门危险得多——报错会有人修，绿灯没人看。
  改为三态：有改动→正常判定；`rev-parse` 比较 base 与 HEAD 相等→判**「基线无效」**并直接给出可用的替代（`HEAD~1` / `github.event.before`）；真·零改动提交→通过并写明「本次无变更」。
- **CI 的 push 基线退化**：`contracts.yml` 原先退到 `origin/main`，push 之后它就是 HEAD，必然落进上面那个假绿。改为 `HEAD~1`；首推（无父提交）退到空树 `4b825dc642cb6eb9a060e54bf8d69288fbee4904`——此时"本次提交引入了全部文件"是事实，要求 CHANGELOG 条目也合理。

### 修：文档里的数字与版本没有闸门看着

- **V12 增第 2 路：README 目录树里逐个标的契约版本号必须等于真相源（ACF-S-30）。** 读者看的是 README 的目录树，而此前只校验 `versions.json` ↔ schema `$id`，目录树写成 `task-sheet 1.3.0`（真值 1.4.1）不会有人响。同时要求**至少识别到一条标注**：否则删掉标注就等于绕过。
  上线即抓到两处：`task-sheet 1.3.0 → 1.4.1`、`approval 1.1.0 → 1.2.0`。
- **V21 增一条 claim：`QUICKSTART.md` §7 的自查项数（ACF-S-33）。** 原写"十项自查"、实际 13 项。标题改为「13 项自查（交付前逐条打勾）」，数字由 `doc_number("quickstart_checks")` 数 `- [ ]` 行数推算——**先改标题让它可以被机检，而不是把 13 写死成第二个真相源**。

### 修：扫描集与容错（ACF-S-29）

- **V4 的扫描集与 V5 同源**：原先 V4 用 `ROOT.rglob("*.md")` 自己走一遍、无视 `.gitignore`，于是"同一份文件，一条查一条不查"——被忽略的草稿能让 V4 因断链报红，V5 却看不见它。改为复用 `_scannable_text_files()`。
- **V4 不再因解码失败抛异常**：`read_text` 加了 `UnicodeDecodeError` 兜底并跳过，编码问题交给 V5 给可读结论。检查器自己崩掉会变成 V0，比它要拦的问题更难查。

### 修：声明与实际不符（ACF-S-27、S-31、S-28、S-32、S-34、S-03 残留）

- **`policyAnchors` 从"写了不生效"改为显式非目标（S-31/S-03）**。`adapter-manifest` 顶层没有这个字段、`run_adapter.py` 也不读它，而 schema 是 `additionalProperties: true`——**接入方以为声明了，闸门什么也没查**，这是"声明无盲区"里最坏的一种。登记为 `NON-GOALS.md` #14，与 #12 `roleBindings` 一起排进 2.8.0 的适配层升版；`adapters/README.md` 的承诺句从"八类映射项都有机读落点"改为"六类有、两类已登记非目标"，`adapter-manifest` 版本号 1.0.0 → 1.1.0 更正。字段表里逐行标注"写了会被静默接受"。
- **反例要求按护栏类型拆开（S-28）**。`CONTRACTS.md` §3.3 与 `AGENTS.md` §4 原先字面要求"所有新护栏配 fixture"，但仓库级护栏（V10 至 V12、V17 至 V21）没有"一份坏契约"可造——它们的输入是整仓。改为：对象级护栏配 `fixtures/invalid` + `expected.json`；仓库级护栏以 `conformance/tests/` 单测为落地证据（注入错数字、挖掉一条判定，断言闸门随之变红）。**这不是放松要求，是把一直存在的事实写清楚**：此前那 7 条仓库级护栏实际上只有单测，规范却要求 fixture，等于让每个照着做的人都先违规一次。
- **取证脚本不再硬编码第三方标识（S-32）**：`contract-audit.py` 的泄漏扫描词表改为从 `conformance/neutrality-rules.json` 的 N-01 读（单一真相源），N-01 兜底名单同时补入中文接入方名——此前中文名只在取证脚本里出现，**唯一的检测者反而不在闸门里**。`template-schema-drift.py` 的输出路径从某台机器的会话绝对路径改为 `reviews/evidence/` 下的相对路径，并支持 argv 覆盖。
- **可复现口径与区间依赖对齐（S-34）**：README 原承诺"`pip install -r requirements.txt` 后即可复现同一组数字"，与"区间不钉补丁号"直接矛盾。改为"装到的是区间内最新版本，复现某次结论要按那次 CI 归档的 `deps.lock.txt`"，CI 每次运行都 `pip freeze > deps.lock.txt` 并归档。

### 修：配好了但没人跑的 lint（ACF-S-27）

- **ruff 真的进 CI**：`.pre-commit-config.yaml` 与 `pyproject.toml` 从 2.7.0 起就配了 ruff，但 CI 一条不跑——配置存在 ≠ 有人在用。CI 增加 `ruff check .`（版本钉 `>=0.6,<1`，避免默认规则集随 minor 漂移），本地同步清掉 61 条（53 条自动、8 条手工）。
- **不跑 `ruff format --check`**：本仓从未整体格式化过，第一次上线就红一片的 lint 等于没有 lint。要进这道闸门，先单独提一次"只格式化、不改语义"的提交。
- **补 `v2.2.2` / `v2.3.0` / `v2.4.0` 三个标注 tag**：CHANGELOG 有这三段，tag 却缺——缺 tag 的历史在 `git tag` 里看起来像"这三个版本没发布过"。

### 顺手修掉的真实缺陷

- `conformance/tests/test_mutation.py` 的变异函数用闭包捕获循环变量（`B023`）：patch 生效期间 `invariant_id` 已推进到下一轮，"挖掉哪一条"与"断言哪一条"可能错位——测试仍绿，但测的不是同一件事。改为默认参数把循环变量与原始实现一起绑进闭包。

### 已知取舍（本轮明确不做）

- **`policyAnchors` / `roleBindings` 的机读落点**排进 2.8.0：两者都要求 `adapter-manifest` 升版 + 新适配层子码 + 反例集。2.6.1 刚用一次真实接入仓证明过"收紧词表不留迁移窗口"的代价，同一版里既改口径又改词表，接入方分不清是哪条把他判红的。
- **不采纳** CHANGELOG 加 `Unreleased` 段（ACF-S-20）、**不固定** Actions 的 40 位 SHA（凭记忆写的 SHA 比不写更坏，交给 dependabot）。
- **"趋势对比"仍未实现**（ACF-S-21）：README 与 `run.py` 的措辞指"归档结构化报告供日后比对"，当前只做到归档。要真做需先定义"可比"的口径（同一档位、同一基线、同一依赖锁），否则比出来的差值没有意义。

## [2.7.0] - 2026-12-14

**一次外部扫描把「框架自己是怎么坏的」摆到了台面上。** 23 条问题里最刺眼的三条都不是契约违规，而是执行缝隙：工具自己写出的报告会毒化下一次闸门；治理闸门在 CI 里恒真；适配层承诺的机读落点有两类根本不存在。这一版按批次修，每批都留了可复现的验收口径。

### 修复

**第一批：止血（工具别自己制造假红线）**

- **闸门不再毒化自己**（ACF-S-01）：`run.py --report-json` 在 Windows 上写出 CRLF，而 V5 扫未跟踪文件，于是 `AGENTS.md` §5 规定的验收命令跑完一次就让下一次变红。现在写报告显式 `newline="\n"`，报告产物写进 `.gitignore`。
- **V5 的扫描集改为「仓库认得的文件」**（ACF-S-13）：`rglob("*")` 会把 `.gitignore` 明确声明「不属于仓库」的东西也算进来，等于判定与忽略规则直接矛盾。改用 `git ls-files --cached --others --exclude-standard`，非 git 环境退回全量扫描——宁可多扫，不静默漏扫。重复运行的检查项计数因此从飘移变为稳定。
- **单测不再绑 locale**（ACF-S-04）：`test_tiers.py` 三处子进程补 `encoding="utf-8"`，中文 Windows（GBK）下不再整片变红——「判据没被改坏」的唯一证据来源不能挑系统语言。
- **Windows 脚本行尾例外**（ACF-S-24）：`.gitattributes` 给 `.bat` / `.cmd` / `.ps1` 留 CRLF，其余仍强制 LF。

**第二批：把静默失效的控制变显式**

- **CHANGELOG 闸门不再恒真**（ACF-S-02）：`--changelog-gate` 在干净 checkout 下读到空改动集，`not governed` 恒真——这是一条静默失效的治理控制：CI 绿灯会被读成「CHANGELOG 已强制」，实际无人校验。现在干净工作区直接判「无法判定」并计入失败，CI 必须显式给基线。配套把 `README` / `QUICKSTART` / `docs/tools.md` / `CONTRACTS.md` / `AGENTS.md` / `conformance/README.md` 六处口径改成「本地 `--changelog-gate`、CI `--changelog-base`」，`gen_docs.py` 生成的命令块同源。
- **强推与首推不再绕过闸门**（ACF-S-11）：`contracts.yml` 原来在「无基线」时干脆不带闸门跑，等于给能推 main 的人开后门。现在基线拿不到就退化到 `origin/main`，判不了才算失败。
- **机读回执模板补 `modelIdentityRef` 并纳入 V9**（ACF-S-07）：模板是契约的分发件，接入方照模板产出的 R2 回执会被 INV-30 判违约，而框架自己的护栏对这份模板是盲区（`TEMPLATE_TARGETS` 只覆盖 Markdown）。现在 `templates/receipt.template.json` 进 V9，按 schema 的 required 集合与字段集合校验；两条单测钉住「在覆盖范围」与「带 modelIdentityRef」。
- **周检不再吞失败、也不再没有通知**（ACF-S-15/16）：`cp ... || true` 会把「收件箱为空」与「权限/路径写错」一起吞掉，现在按「有无匹配」分支处理；处置提示的 `§7` 改正为 `§2 + §7`；周检失败自动开 issue（同标题评论复用），把「没人回传」从沉默搬到有人看的地方。
- **CI 健壮性**（ACF-S-14）：两个 workflow 补 `timeout-minutes`、`concurrency`、`cache: pip`，检出加 `persist-credentials: false`；去掉每次浮动的 `pip install --upgrade pip`。

**第三批：把口径漂移变成可判的（新增 V21）**

- **新增护栏 V21「文档条数口径」**（ACF-S-10）：手写正文里的条数（反例数、正例数、不变量数、护栏数与其末位编号、契约份数、规范篇数、审批节点数）必须等于真相源推算值，**并且每条断言必须仍能在原文命中**——把句子删掉同样判失败。只查数值不查覆盖的话，删掉那句话就能让护栏永久变绿，而读者从此看不到这个数。真相源推算集中在 `checks.doc_number()`，声明清单是 `DOC_NUMBER_CLAIMS`；新增断言要同时登记它指向哪个真相源。
- **15 处数字与口径改正**：README「36 个反例」→ 48、「16 篇规范正文」→ 18、「八个问题」→ 九个（表里本来就有 9 行）、目录树与两处索引的「V1–V20」→「V1–V21」；`conformance/README` 的「47 个反例」→ 48；`docs/tools.md` 的「INV-01…INV-28」→「INV-01…INV-32」；`GLOSSARY.md` 的「6 个必须人批的时刻」→ 7 并补上 `final-review`；`NON-GOALS.md` 的「6 节点」→ 7 节点；`conformance/README` 的单测条数改为指向生成物（会随每次加测试变化的数字不该由手写正文承载）。
- **事故数字统一**（ACF-S-10 的连带）：README / CHANGELOG 2.6.1 段 / `docs/task-contract.md` 三处对同一次实测的口径统一为「31 个阻断 = 29 张 `gateProfile` 别名 + 1 张 `scope.amendments` 缺 `by` + 1 项 CI 未挂 `run_adapter`」。此前三处写成 30 / 29 / 30 张，读者无法判断到底坏在哪。
- **契约身份字段统一（部分）**（ACF-S-19）：`review-handover` 的样例与模板从 `schemaRef` + `schemaVersion` 双写改为单一 `contractRef`（该契约的 schema 早已接受 `contractRef`）。`agent-card` / `task-state-index` 的 `$id` 内嵌版本号，改字段等于升版，登记进 `NON-GOALS.md` #13 等下一次迁移窗口。
- **中性占位判据补一条形态规则**（ACF-S-17）：新增 N-05「真实回传实例名」——`<owner>__<repo>@<commit>` 以**实例**形式出现在通用层即报错（以占位符写的规则不算）。同时把 N-01 从「项目标识」改名为「已知接入方标识（兜底名单）」，并在规则里写清：名单只能拦住已经泄漏过一次的名字，它不是判据；README 里「判据是形态而非黑名单」的说法同步改成准确表述。
- **证据脚本不再绑本机路径**（ACF-S-18）：`reviews/evidence/*.py` 的 `ROOT` 从硬编码绝对路径改为 `Path(__file__).resolve().parents[2]`；`contract-audit.py` 里引用历史 `$id` 的探针改为显式报 `STALE_PROBE` 而不是 `KeyError`；脚本在 schema 形状已变处**显式退出 2 并说明「快照到期」**——它是历史证据，不是门禁，不为了「还能跑」去改写当时的判据。
- **CODEOWNERS 修正**（ACF-S-09）：owner handle 从无效的 `@zoran` 改为仓所有者的真实账号；补 `/compliance/`、`/reviews/`、`/AGENTS.md`、`/NON-GOALS.md`、`/CONFORMANCE.md` 等显式条目；文件头写明单人维护的现实——这份规则产生不了「第二个人看过」，R2 的自签降级另有契约（`docs/solo-review.md`）。

**第四批：企业级基线件（补的是「别人接手时不用猜」）**

- **依赖声明改为兼容区间**（ACF-S-05/06）：`requirements.txt` 从 `==` 钉死补丁号改为 `jsonschema>=4.23,<5`、`PyYAML>=6.0.2,<7`。理由是实测出来的：`PyYAML==6.0.2` 在 3.14 上没有预编译包，装不动；而钉死补丁号并不能带来可复现性——可复现性由反例集与判据回归保证。python 支持区间统一为 `>=3.11,<3.14`，`pyproject.toml` 为唯一声明处，README / QUICKSTART / CI 三处对齐。
- **CI 跑 python 矩阵**（ACF-S-05）：契约闸门 job 改为 3.11 / 3.12 / 3.13 三档 `fail-fast: false`——一个版本红了不该掩盖另一个版本的结果。
- **治理件补齐**：新增 `SECURITY.md`（安全面、报障路径、**故意的**安全取舍：报告不签名、Actions 仍用 tag、单人维护）、`CONTRIBUTING.md`（先反例后条款、改真相源再重生成、本地验收四命令、不要做的事）、`CODEOWNERS`（见第三批）、`.github/dependabot.yml`（actions 与 pip 每周检查）、`.editorconfig`（与 `.gitattributes` 同口径，Windows 脚本留 CRLF）、`pyproject.toml`（支持区间与 lint 口径）。
- **台账口径诚实化**（ACF-S-12）：`docs/compliance-ledger.md` §8 明写「台账当前只有一个接入方（框架自己）」——在第二个仓登记之前，「看板全绿」只代表框架自己绿了；登记一个没跑绿的仓等于把「缺报」加工成「绿」。

### 已知取舍

- **不采纳「CHANGELOG 加 `Unreleased` 段」**（ACF-S-20）：本仓单人维护、每次提交即上线，`Unreleased` 只是把同一段文字上移一个标题，不增加任何证据，反而让「哪一版在线上」多一个需要人工对的答案。
- **Actions 未固定到 40 位 SHA**（ACF-S-08）：固定 SHA 必须在联网环境逐条核实；凭记忆写一个 40 位串比不写更坏（写错指向未知提交，且看起来像是核过了）。当前以 `dependabot` 承接升级提醒，核验后再固定。
- **`roleBindings` + 适配层 A9 暂缓**（ACF-S-03 的口径部分已落地）：把「验收角色 ≠ 执行角色」变成机读落点需要 `adapter-manifest` 升版 + 新子码 + 反例集；2.6.1 刚用真实接入仓证明「同一版里既改口径又改词表」会让接入方分不清被哪条判红。当前只在 `docs/roles.md` 与 review 里承担，落点排进 2.8.0（登记于 `NON-GOALS.md` #12）。
- **`adapter-manifest` / `agent-card` / `task-state-index` 的身份字段未统一**：它们的 `$id` 内嵌版本号，改字段即升版，必须配迁移窗口（`NON-GOALS.md` #13）。
- **V21 只覆盖登记过的句子**：没登记的数字它看不见，改写措辞到无法命中也会绕过它。这是「可判」与「全覆盖」之间的取舍——全覆盖需要把每个数字都变成生成物，而那会让正文变成模板。

---

## [2.6.1] - 2026-12-14

**收紧词表却没留迁移窗口，等于把历史记录一次性判死。** 这一版不是设计出来的，是被真实接入仓跑出来的：用 2.6.0 对第一个真实接入仓跑适配层，31 个阻断里 29 个是同一句话——`gateProfile: 'light' is not one of ['fast','standard','full']`（余下 2 个不是档位问题：1 张任务单 `scope.amendments` 缺 `by`，1 项是接入仓 CI 未挂 `run_adapter`）。这些单据写在 2.5.0 之前，当时 `light` / `strict` 完全合法。规则变更那一刻，它们集体变成违约，而执行者什么都没做错。**判死历史不会让人更守规矩，只会让人去删记录或改档位。**

### 新增

- **`gateProfileAliases`（`contract-enums` 2.4.1）**：`light`→`fast`、`strict`→`full`。别名只在**读**时生效，新单据仍必须写 `fast` / `standard` / `full`。
- **`task-sheet` 1.4.1**：`$defs.gateProfile.enum` 镜像别名，schema 层面不再因为历史取值报错。

### 加固

- **INV-32 先映射再比下限**。别名只迁词表，不迁下限：R2 写 `light` 映射成 `fast` 仍低于 `full` 下限，照样被拦——反例 `invalid/task-sheet/alias-below-floor.md` 专门钉住这件事，避免「迁移窗口」被理解成「放水口」。
- **接入层对别名计数告警**（A5，warn 级不阻断）：迁移债要看得见，否则别名会变成永久方言。
- **`contract_of_ref` 增加同族回退**：一次 `$id` 升版不该让所有历史引用变成「无法推断契约类型」。精确匹配失败后退到「同一契约族」判定，校验仍用当前 schema 跑——放宽的只是「这是哪种契约」，不是合规判定。这次 `task-sheet` 从 1.4.0 升 1.4.1，33 处历史引用一次性失效，正是这条缺失造成的。

### 已知取舍

- **别名没有截止日期。** 本仓不知道接入方的迁移排期，硬编码过期日只会逼出一次集体改档位。真正的收敛手段是接入层的 warn 计数持续可见，配合策略包把「不许出现别名」写成项目级断言——属接入方口径，不进通用层。
- **同族回退会让「引用写错版本」不再报错。** 代价是显式的：写错版本与写对版本在判定上等价（都用当前 schema 校验），若要严格锁版本，用接入仓 vendored 契约包与清单里的版本区间表达，而不是靠 `contractRef` 字符串。

### 数字

见下方 `run.py` 输出与 `CONFORMANCE.md`；本节不写死。

---

## [2.6.0] - 2026-12-14

**让终审在一人开发下也可用。** 2.5.0 把「高风险交付必须有人签」做成机检，但那条规则默认世界上有第二个人。一个人开发时，签发人与结论出具方必然是同一主体——照旧规则，R2 永远停在 `submitted`。**不可满足的约束不会被遵守，只会被绕过**：执行者会把该标 R2 的标成 R1，或者干脆不写终审记录。所以这版不取消终审，而是把它拆成两档保证等级：独立复核（默认）与自签（显式声明 + 补偿控制）。**契约面是加法，判定面只改 INV-29 一段。**

### 新增

- **`reviewIndependence`（`approval` 1.2.0）**：`independent`（默认）/ `self`。缺省按 `independent` 判——真实场景里漏填比错填多，漏填时唯一安全的默认是「你声称自己独立，那就要经得起这条检查」。
- **`soloAttestation`**：自签的三件补偿控制。`coolingOffHours`（冷却期）、`rerunAfterApproval`（签后重跑）、`rollbackPlanRef`（R2 必填）。schema 层面 `reviewIndependence=self` 时强制要求 `soloAttestation`，不填连解析都过不去。
- **`soloReviewFloor`（`contract-enums` 2.4.0）**：每档风险的补偿下限——R0 0h、R1 4h、R2 24h 且必须写回滚方案。放枚举里而不是写在代码里，因为它是可被项目策略包加严的口径，不是实现细节。
- **`docs/solo-review.md`**：为什么要这一层、字段职责、六步判定顺序、五条「证明不了什么」。

### 加固

- **INV-29 从「禁止自签」改为「自签必须显式降级」**。判定变成六步：`approverKind` 非 human → 失败；附条件缺 `validUntil` → 失败；`reviewIndependence` 不在词表 → 失败；自签却声明 `independent` → 按谎报失败；自签且声明 `self` 但补偿控制缺项或低于下限 → 失败；**声明的冷却期与实际时间差（`approvedAt` − 最近一次结论事件 `at`）两个方向都查**——只查下限，「声明 24h、实际 10 分钟」就能过；只查实际值，声明又随便写大。
- **七处文档写死的数字与笔误一并修掉**：`CONTRACTS.md` 的 `chemas/invariants.yaml`（少一个 `s`，还被 V18 忠实渲染进 `llms-full.txt`）、`28/28` 与「28 条」残留、`checks.py` 报错文案里的「12 篇正文」。**一致性不等于正确性**：V18 只保证生成物等于真相源，真相源里的笔误会一起被复制——这几处正是它拦不住的那类错误，只能靠人读。

### 已知取舍

- **自签的保证等级低于独立复核，且这一点不可被写法掩盖。** `reviewIndependence` 就是给下游读的：要按保证等级做放行决策，读这个字段，不要读「有没有 `final-review` 记录」——后者对两种等级是同一个形状。
- **冷却期只对齐时间戳，重跑只对齐一个布尔值，回滚方案只对齐引用是否存在。** 把它们变成事实需要接门禁执行结果与演练记录，属接入方工程责任，本仓不假装能证明。
- **R0/R1 的自签不做强制**（R0 下限 0h、R1 4h）。低于这个等级的摩擦成本会推动人们绕开流程；要全量强制，用策略包断言。
- **版本 tag 仍无机检**。tag 是 ref 不是仓库树的一部分，浅克隆的 CI 看不到它；所以「tag 与 `versions.json` 对齐」只能是发版清单上的一条人工项，写在这里而不是假装有护栏。

### 数字

- 检查项 **1195**（无 gate）/ **1196**（`--changelog-gate`）/ **618**（`--profile fast`），在发布提交 `f4ecadf` 上实测；fixtures **63/63**（16 正例 + 47 反例）；不变量 **32**；护栏 **20**；契约 **17 份**；单测 **113**。注：回传新报告后 V19 相关项会随之增加（当前 HEAD 为 1198），**一切数字以 `run.py` 输出为准**，这里只是发版快照。

---

## [2.5.0] - 2026-12-14

**补上「人的位置」与「模型的身份」两条链。** 2.4.0 之后，一个交付能自证「谁改了什么、过了什么门禁、哪个提交上的什么版本」；但答不出两件事：**这份高风险交付有没有一个不参与产出的人签过字**，以及**这段产物是哪个模型、哪个版本、什么部署形态生成的**。前者是治理的最后一环，后者是多模型混用时代问责的第一环。同时补一个效率向的机制：门禁分档——低风险改动用全量闸门，是执行者开始绕过闸门的起点。**契约面是加法（1 份新契约 + 4 份加字段），判定面新增 4 条不变量与 1 条护栏。**

### 新增

- **`final-review` 审批节点（`approval` 1.1.0）**。新增节点值与 `approverKind`（`human` / `agent`）。R2 交付进入 `completed` 必须有一条 `node: final-review` 且 `approverKind: human` 的记录，`decision` 必须是 `approved` 或 `approved-with-conditions`；附条件放行必须带 `validUntil`——**没有到期时点的条件等于永久放行**，比不批更危险，因为它看上去像批过了。
- **INV-29（高风险交付必须由人终审且不得代签）**。除「必须有人签」之外，判一条「不可代签」：签发人不得是该任务 `verified` / `rejected` 事件的出具方。自己出结论、自己签字放行，是多 Agent 协作里最常见也最难被发现的失真方式——它不留下任何矛盾，只留下一个看起来很干净的 `completed`。
- **`model-identity` 1.0.0（新契约）**。字段：`identityId` / `provider` / `modelId` / `modelVersion` / `deploymentMode` / `filingRef` / `routedBy` / `declaredAt`。`deploymentMode`（saas / dedicated-vpc / private-vpc / on-prem）单列的理由是它决定数据出域边界；`modelVersion` 拿不到时必须显式写 `unspecified`——「不知道」是可审计的事实，「没填」不是。
- **`receipt.modelIdentityRef`（`receipt` 1.1.0）+ INV-30**。R2 且 `completed` 时该引用必填，且必须在同一事实集内解析到一份 `model-identity`；**悬空引用与没填同罪**。能力声明 `agent-card` 1.3.0 同步支持 `modelIdentityRef`。
- **INV-31（未消解分歧不得收尾）**。交接件 `disputes` 非空且无 `resolution.decision` 时，同一任务不得 `completed`。分歧只有两种去处：被裁决，或别收尾。
- **INV-32 + `gateProfile` 受控词表（`task-sheet` 1.4.0）**。档名收紧为 `fast` / `standard` / `full`，下限由 `contract-enums.gateProfileFloor` 给出（R0→fast、R1→standard、R2→full）。1.4.0 之前档名是自由文本——不受控时，「不得低于风险档」这句话只能靠自我声明。
- **门禁分档（`run.py --profile` / `--with-adapter`）**。`conformance/tiers.json` 定义每档跑哪些阶段；跳过的阶段在输出里标 `SKIP`、在结构化报告里进 `skippedStages`——「没跑」必须看得见，不能等于「通过了」。
- **V20 门禁分档完备**（护栏 19 → 20）。分档表的键必须与 `run.py` 真实运行的阶段逐项相等，`gateProfileFloor` 必须与 `riskClasses` 同源且随风险单调不降。分档最典型的失效不是「分错」，而是「漏分」：新增检查忘了登记，它就只在本人本地跑、在 CI 里从不跑，而「CI 绿」仍然成立。
- **`review-handover` 1.2.0 / `delivery-package` 1.1.0 / `approval` 的 `contractRef`**。交接件与审批记录补上 `contractRef`，使单据可按契约版本分派解析；交付包的待审批节点镜像同步 `final-review`。

### 加固

- **不变量覆盖改为双向比对**（`run.py`）：此前只查「目录里的有没有实现」，现在同时查「实现里的有没有出处」。只比一个方向，等于允许悄悄加判据或悄悄抽掉条款。
- **未分档的阶段直接失败，不再默认按 `full` 跑**：新增检查忘了登记分档时，旧行为是「它照跑但没人知道」或「静默跳过」，两种都不报错；现在当场判 V20 并指名到阶段。
- 26 处 fixture / 样例 / 模板的契约引用随版本一并升级——声明旧版本的文档在新契约下必须显式迁移，不允许闸门替它猜。

### 已知取舍

- **`modelIdentityRef` 只对 R2 强制**。R0/R1 的回溯价值低于填表成本；真想全量强制，接入方可用策略包断言自行加严。
- **模型身份证明的是「声明」而非「实际调用」**。谎报抓不到，这是自报属性的边界；压实需要在工具层留审计事件并与身份对齐（接入方实现责任）。
- **INV-31 不提供「静默豁免」**。有人会想把小分歧标成「已读不回」继续收尾——那正是这条要拦的行为。真要收尾，就把它裁决掉。

### 数字

- 检查项 **1134**（无 gate）/ **1135**（`--changelog-gate`）/ **564**（`--profile fast`）；fixtures **59/59**；不变量 **32**；护栏 **20**；契约 **17 份**；单测 **104**。

---

## [2.4.0] - 2026-12-14

**把「一次性接入」补成「持续取证」。** 2.3.0 解决了「接的时候对不对」，但真实失效方式是接完之后悄悄烂掉：门禁被注释、workflow 改了名、版本漂了、负责人换了。这类失效单仓校验完全无感——它只在你让它跑的那一刻有效。于是加了第二层：报告回传契约、跨项目台账、人读看板，以及一条只认重算结果的护栏。**契约面只加一份报告契约，判定面不动。**

### 新增

- **`adapter-report` 1.0.0（回传契约）**。`run_adapter --report-json` 的产物升级为可归档的证据形状，必须有**出生证明**：`provenance.repo` / `commit` / `frameworkVersion`。缺任何一项即拒收——没有出生证明的「通过」无法区分是哪个仓、哪个版本、哪次提交，混进看板就是噪声。同批把 `reportVersion` 升到 1.2.0（新增 `provenance`），并给 CLI 加了 `--repo` / `--commit`（缺省从 `git remote` 与 `git HEAD` 推断，推断失败就不写，而不是填默认值）。
- **`conformance/ledger.py` + `conformance/collect_reports.py`（集合与台账）**。收件箱 → 台账 → 看板，一个模块一处口径，CLI 与护栏共用。判六种状态：绿 / 红 / 陈旧 / 缺报 / 报告非法 / 未登记；同一仓多份报告按 `generatedAt` 取最新，其余计为「已由新报告取代」但保留。退出码分两档：日常只拦红，`--strict` 才把陈旧与缺报算失败——分档的理由是告警疲劳，一个「还没接入」的仓不该让所有人的合并变红，而周检必须把沉默变成通知。
- **`compliance/` 目录**：`registry.json`（准入清单，带 `role` 与 `cadenceHours`）、`reports/`（收件箱，附带搬运说明）、`ledger.json` 与 `DASHBOARD.md`（生成物）。种子数据只有框架自身一行——先把自己按接入方标准跑一遍，证明这套账不是只给别人用的。
- **V19 合规台账自洽**（护栏 18 → 19）。台账与看板必须**逐字段等于**由收件箱重算的结果；未登记回传必须为零；清单里的仓必须在台账里占一行（缺报也要出现）。它刻意**不判「必须全员绿」**：红与陈旧是合法状态，要修的是接入方，不是把台账改绿；健康度归 `--strict` 周检。
- **`docs/compliance-ledger.md`**：回传契约字段表（每个字段为什么必须要）、六种状态判定、两档退出码的理由、与 V19 的分工、以及它证明不了什么。
- **周检 workflow** `.github/workflows/compliance.yml`：每周一生成框架自身的最新报告后重算台账（`--strict`），失败即通知，不阻断任何人的合并。

### 修复

- **「12 篇正文」这个数字长期与实际不符**（`docs/` 实际 15 篇）。数字是读者用来自查「我有没有漏读」的锚点，错了比不写更糟。现在篇数与 Core/按需的条数一律由 `gen_docs.py` 的阅读清单**算出**，并渲染进 `llms.txt`；同一句里写死的数字已全部清掉。
- **`run_adapter` 的三类报告在 Windows 上写出 CRLF**，被 V5 判为编码不合规——报告是要入库的证据，行尾不一致会让「同一份报告」在两台机器上不等价。三处写盘统一 `newline="\n"`。

### 增强

- **`CONTRACTS.md` 真相源表新增一行**：跨项目合规状态的事实源是「准入清单 + 收件箱」，台账与看板只是派生视图。写清这一点，是为了避免有人拿看板当真相源去做判断。
- **`AGENTS.md` 接入步骤 6 → 7 步**：补「回传」这一步，并写清「不回传不是绿，是缺报」。常见误读表新增三条（接完就完事了 / 看板写绿就是绿 / 缺报大概是没配好）。
- **测试覆盖**：新增 `conformance/tests/test_ledger.py`（16 项）——状态口径、去重取最新、重算确定性、文件名不参与判定、未登记与非法报告的处理。特别是「重算确定性」：V19 靠它逐字段比对，一旦引入墙钟或字典序不稳定，护栏就会天天误报。

### 验证

- 框架侧：`python conformance/run.py` → **994 项检查 / 0 失败**；fixtures 49/49；不变量 28/28 全 ENFORCED。
- 单测：`python -m unittest discover -s conformance/tests` → **86 项 OK**（原 70 + 台账 16）。
- 适配层：示例清单 → **10 项 / 0 阻断 / 0 建议**，报告带出生证明（repo / commit / frameworkVersion）。
- 台账：收件箱 1 份 → **绿 1 / 其余 0**；`collect_reports.py --check` 通过（台账与看板等于重算结果）。
- 跨平台：Linux（Py3.12）与 Windows（Py3.13）跑出同一组数字；台账序列化 `sort_keys` + 固定 `asOf`，两平台逐字节一致。

### 兼容性

- **契约面一处加法**：新增 `adapter-report` 1.0.0；`adapter-manifest` 与其余 17 份契约零变更。既有接入仓不改也能继续跑 `run_adapter`，只是报告缺少 `provenance` 时无法进台账（不影响其自身的合并门禁）。
- **行为变化**：`--report-json` 产物多了 `provenance` 与 `reportVersion` 1.2.0；按 `reportVersion` 分派的消费方需接受 1.2，否则按 minor 兼容处理。
- **框架自身不再有「12 篇」这类手写数字**：引用篇数请读 `llms.txt`（它由清单算出）。

---

## [2.3.0] - 2026-12-14

**契约面只做一处向后兼容的加法，其余全是「把规范即指令补成机制」。** 这一版的判断来自一个更准确的使用场景：真实接入方式不是「人读规范写清单」，而是「把整仓丢给接入 Agent，说一句在哪接入」。于是仓库同时是规范和 prompt——任何一句口径不一致都会被当真执行，并随接入扩散到每一个项目。相应地补三件事：给 Agent 一个唯一入口、给入口件一个不许漂移的机制、给「接好了」一个不由 Agent 自己宣布的裁决。

### 新增

- **V18 对外入口自洽**（护栏总数 18）。四个判据：① `CONFORMANCE.md` / `llms.txt` / `llms-full.txt` 与真相源渲染结果逐字节一致；② 每条不变量必须有实现与反例，或显式 `status: documented-only` 并写理由；③ 每条护栏必须写 `limit`；④ `AGENTS.md` 声明的版本、真相源、入口件、命令行开关必须真实存在，`CONTRACTS.md` §1 的契约版本表必须等于 `versions.json`。**它拦的是「文档说 28 条、代码里 27 条」这类漂移，而这类漂移在 Agent 手里会变成执行错误。**
- **`AGENTS.md` 唯一入口**。真相源优先级（`versions.json` > `contract-enums.json` > `invariants.yaml` > `guard-registry.json` > 生成物 > `docs/` > `README`，旧会话与旧产物不作依据）、Core 必读四篇、接入六步、五条禁止项、三条验收命令、六条常见误读。
- **生成物三件套**：`python conformance/gen_docs.py` 从真相源渲染 `CONFORMANCE.md`（28 条不变量 → 执行点 → 反例 + 18 条护栏的 limit + 接入验收清单）、`llms.txt`（一页索引）、`llms-full.txt`（12 篇正文的合规摘编：章节骨架 + 可判定条款）。渲染是确定性的（不写生成时间、不受文件是否已存在影响），因此可以逐字节比对。
- **适配层判级与报告**：A 码分级登记在注册表 V15 `levels`（A1–A6、A8 = `must`，A7 = `should`），`--level must|all` 决定阻断范围；新增 `--report-junit`（供 CI 界面直接显示）与 `--report-html`（人读）；`--report-json` 升到 1.1.0，新增 `blocking` / `advisory` / `manualChecks`。
- **A8 门禁挂载取证**（must 级）：清单声明 `conformance.ci.workflowPath` → 文件存在 → 真的调用了校验命令 → 没有 `continue-on-error: true` / `|| true` 这类吞失败写法。「已挂 CI」从自述变成文件事实。
- **人工核验项 M1–M4**：远端分支保护是否真开启、门禁失败是否真阻止合并、策略阈值是否仍对、`legacyTolerance` 是否只盖历史。报告里固定单列，不并入自动结论。
- **变异测试** `conformance/tests/test_mutation.py`：分别挖掉 schema 校验、单条不变量求值、中性占位扫描，断言对应反例集必须随之失守。它回答的问题比行覆盖率更直接：**少了这条判定，有没有人发现。**
- **`adapter-manifest` 1.1.0**：新增可选 `conformance.ci`（`workflowPath` + `command`），向后兼容。

### 修复

- **`CONTRACTS.md` §1 的契约版本表长期滞后**（任务单/索引写 1.2.0 实际 1.3.0、状态事件写 1.0.0 实际 1.1.0、能力声明写 1.1.0 实际 1.2.0，且缺适配层清单与策略包两行）。这类漂移原先没有任何闸门覆盖，现在由 V18 逐值比对。
- **`docs/adapter-conformance.md` 的用法段**只列到 `--report-only`，与实现脱节；补上判级、报告三件套、A8、人工核验四节。
- **`QUICKSTART.md` 的前置与自查**未提生成物与 A8，导致「改了真相源忘了重生成」和「声明天链接」两条都无从发现；已补。

### 增强

- **`CONFORMANCE.md` 兼作接入验收清单**：第 3 节用祈使句写成六步，Agent 可照着自查，不必通读 12 篇正文自己总结。
- **每条护栏都写了 `limit`**（它拦不住什么），`CONTRACTS.md` §5 与 `CONFORMANCE.md` §2 同步展开。只写拦得住什么，是最常见的护栏文档失真方式。
- **`CONTRACTS.md` 新增 Core / 按需分层**：Core 四篇 + 本文件为必读，其余按需；声明了 `capabilities` 的能力对应规范即转为强制。
- **README 增「与同类项目的分工」对照表**（A2A / OpenWOP / Agent Orchestra / CHAP / 编排运行时），用定位差异替代 star 数说服。

### 验证

- 框架侧：`python conformance/run.py` → **948 项检查 / 0 失败**；fixtures 49/49（13 正例 + 36 反例 / 18 分组）；不变量 28/28，全部 ENFORCED。
- 单测：`python -m unittest discover -s conformance/tests` → **70 项 OK**（原 49 + 入口件 16 + 变异 5）。
- 适配层：示例清单 → **10 项检查 / 0 阻断 / 0 建议 / 0 warn**，A8 通过（`.github/workflows/contracts.yml` 调用 `run_adapter`），人工核验 4 项单列。
- 生成物：`gen_docs.py` 连跑两次 0 差异；手改 `CONFORMANCE.md` 加一行 → V18 当场报漂移（`test_hand_edited_generated_file_is_rejected` 固化）。

### 兼容性

- **契约面只有一处加法**：`adapter-manifest` 1.0.0 → 1.1.0（可选 `conformance.ci`）。既有清单不改也能被解析，只是拿不到 A8 通过；其余 16 份 schema 的 `$id` 与 `contract-enums.json` 的 `schemaVersion` 均未动。
- **行为变化**：适配层默认判级改为 `must` 阻断（原为所有 error 都阻断）。若接入仓已在 CI 里用 `--report-only` 或依赖 A7 阻断，需改用 `--level all` 保持原行为。
- **`CONFORMANCE.md` / `llms.txt` / `llms-full.txt` 是生成物**：接入方若要引用条款，引用它们没问题；要改内容请改真相源。

---

## [2.2.2] - 2026-12-14

**契约零变更，补的是护栏自己的覆盖面。** 上一版把 V15 接到真实接入仓后留下的三处口径缺口，这次一次收掉：规则写在文档里但没进闸门、编号在三处文档里各说一套、示例清单在自己的仓库里跑不通。

### 新增护栏（2 条，总计 17 类）

- **V16 通用层中性占位**：判据在 `conformance/neutrality-rules.json`（数据面），实现是 `checks.check_neutrality`。四类形态一律报错——项目标识、项目目录布局、项目工具链命令、本机绝对路径；`reviews/` 与 `CHANGELOG.md` 作为历史证据与发版记录豁免，不参与扫描。**"通用层不出现项目特定取值"这条硬不变量从 v2.0.0 写到现在，第一次有了机检。**
- **V17 护栏编号自洽**：编号真相源改为 `conformance/guard-registry.json`，由 `checks.check_guard_registry` 逐值比对四处口径——注册表、实现侧产出的错误码、`docs/tools.md` §8 与 `conformance/README.md` 的编号表、全仓「V1–Vn」范围声明。三套编号同时存在的那类漂移，从"靠自觉"变成"过不去"。

### 修复

- **示例清单可跑通**：`examples/example-adapter-manifest.json` 原先指向不存在的 `docs/worklog`、`state/journal.jsonl` 与策略包，QUICKSTART 的第一条命令一跑就是 3 个 error。现在它指向新增的 `examples/adapter-demo/`（1 张任务单 / 6 条事件 / 1 份回执 / 1 个策略包 / 1 个投影索引），在仓库根直接 `0 error` 通过，并由 `TestGuardSelfChecks` 固化成端到端回归。
- **README 版本口径**：顶部标注从 2.2.0 更正为与 `versions.json`、`run.py` 输出一致的版本号。
- **CHANGELOG 条目顺序**：`[2.1.0]` 原先排在 `[2.2.1]` / `[2.2.0]` 之前，破坏"从上往下即由新到旧"。V11 新增顺序校验，同类错乱以后会当场失败。
- **V 编号口径统一为 V1–V17**：README、GLOSSARY、NON-GOALS、`conformance/README.md` 原先并存 V1–V14 / V1–V15 两套写法，现统一；`checks.py` 的错误码表头同步补齐。

### 增强

- **`--report-json`**：`run.py` 与 `conformance/adapter/run_adapter.py` 都支持输出结构化结果（检查项总数、各护栏命中数、fixtures 通过数、不变量覆盖、退出码、失败明细）。CI 归档、趋势对比与接入方回传从此读同一份形状，而不是从文本里抠数字。
- **适配层分段计数**：一段固定计一项检查，`总计：检查项 N` 与报告里列的段数不再对不上；顺带保留"只看本段新增 error"的判据。
- **反例归因测试**：新增 `TestCounterexampleAttribution`，把不变量求值摘掉后逐个核对反例登记的不变量码是否随之消失——反例只证明"有东西被拦下"，这一层才证明"是这条规则拦下的"。
- **文档口径补齐**：README §6 写清 `36 / 18 / 49` 三个数字的关系（登记条目数 / 分组目录数 / fixtures 总数），`conformance/README.md` 的单测条数与实际对齐。

### 验证

- 框架侧：`python conformance/run.py` 全绿，fixtures 49/49（13 正例 + 36 反例，含新增中性占位反例），不变量 28/28，单测 49 项全 OK。
- 适配层：`python -m conformance.adapter.run_adapter --manifest examples/example-adapter-manifest.json --root .` → `0 error / 0 warn`。
- 新增反例：`invalid/neutrality-project-values/`（字段全合规、只在取值上违例），确保 V16 拦的是"取值脏"而不是"字段缺"。

### 兼容性

契约与枚举零变更：`schemas/**` 的 `$id` 与 `contract-enums.json` 的 `schemaVersion` 均未动，已有接入方无需改任何数据。唯一的行为变化是**通用层新增两条静态检查**，它们只校验本仓自身，不对接入仓生效。


---

## [2.2.1] - 2026-12-09

**契约没变，修的是校验器。** 首次把 V15 接到真实接入仓（mofang-nestjs，818 张任务单 / 3,931 条事件）后，522 个 error 里有 513 个是工具自己的误判——校验器把每一张任务单都判成不合规，这种红比不红更糟，因为它教人忽略报告。

### 修复（仅 `conformance/`，schema 与枚举零变更）

- `acf_core.load_frontmatter`：YAML 隐式日期（`createdAt: 2026-11-25T09:45:00+08:00` → `datetime`、`2026-11-15` → `date`）统一还原为 ISO 字符串，不再让作者为加载器的类型手感背锅。
- `adapter/run_adapter.iter_task_sheets`：默认只收 `task-sheet*.md`；记录包里的 `delivery-record.md` 等不再被当成任务单校验。命名不合约定的接入方可用清单 `directories.taskSheetGlob` 覆盖。
- `adapter/run_adapter`：各段 PASS/FAIL 改为只看本段新增 error，不再出现「策略断言 FAIL（0 个包，0 次求值）」这种自相矛盾的行；`section_ok` 同时暴露给单测。
- `adapter/run_adapter.parse_dt`：统一解析为带时区 UTC，修复历史单据的裸日期与切点（aware）比较时 `TypeError: can't compare offset-naive and offset-aware`。
- `adapter/run_adapter.check_sheets`：历史切点之前（`legacyTolerance.taskSheetBefore`）的任务单，其 schema 违规也按历史债跳过，与既有"切点后一律 error"的承诺对称。
- `adapter/run_adapter.check_receipts`：时间戳识别补 `generatedAt` / `acceptanceAt`，早期回执不再因缺 `completedAt` 逃过切点判断。

### 验证

- 框架侧：653 项检查 0 失败，不变量 28/28，单测 42 项（新增 6 项锁住上述修复）。
- 接入侧（mofang-nestjs）：V15 从 522 error 降到 **0 error / 1 warn**（1 个 submitted 任务待核对租约），历史债按切点单列：事件 614 条、任务单 792 张、回执 1 份。

---

## [2.2.0] - 2026-12-09

**把半个月实跑暴露的四处缺口收口，而不是继续加抽象契约。** 本版新增 2 份契约、升级 3 份契约、新增 5 条不变量，并首次让校验器具备"校适配层真实数据"的能力；全部为向后兼容新增，不删除既有字段。

起点是一组真实数字（2026-11-16 → 12-09，单仓 785 个任务 / 3,910 条事件 / 682 份回执）：819 条归档里 166 次取消、61 次驳回，其中 **112 次取消（67%）因 scope 或资源域**；`timing` 字段落地 0/819；61 次 rejected 与 549 次 verified 的 `payload.verdict` 全为空，事后算不出失败原因分布；本机 `python conformance/run.py` 因缺 `pyyaml` 直接起不来。本版逐条对着这四个数字改。

### 新增契约（2 份）

- `schemas/adapter-manifest.schema.json` 1.0.0：适配层清单契约。把 `adapters/README.md` 的八类映射项从散文变成可机检声明（目录映射、状态面存储与写入模式、工具与角色、门禁、策略包、契约支持度、历史债务容忍）。未声明的能力一律按 `unsupported` 处理——**"口头支持"从此不算支持**。
- `schemas/policy-pack.schema.json` 1.0.0：策略包契约。项目级硬约束（范围完整性、门禁完整性、字段存在性、风险下限）落成可执行断言，由 `conformance/adapter` 在立项/校验时求值，替代"事后靠 pre-commit 拦"。

### 升级契约（3 份）

- `schemas/task-sheet.schema.json` 1.2.0 → **1.3.0**：新增 `scope.match`（`exact` / `prefix` / `glob`，显式声明路径匹配语义）、`scope.amendments`（原地追加留痕：只增不减、必带理由与新增条目、R2 需 `approvalRef`）、`supersedeScope` + `supersedeScopeRationale`（重签发时相对前单的范围关系：superset / narrowed / disjoint）。
- `schemas/state-event.schema.json` 1.0.0 → **1.1.0**：新增 `scope-amended` 事件类型（只能从 `ready` / `working` 触发且 `from=to`）。`payload.verdict` **在 schema 层保持可选**（历史日志必须能原样重放），"`verified` / `rejected` 必须带 verdict、`rejected` 另需非空 `failureReasonCode`"改由 INV-27 从 `contract-enums.json` 的 `verdictRequiredSince`（2026-12-09T00:00:00+08:00）起强制；声明了 verdict 时 `result` 必填且命中 `reviewVerdicts`。
- `schemas/task-state-index.schema.json` 1.2.0 → **1.3.0**：新增 `scopeAmendmentCount` 投影，让"这单扩过几次范围"在索引里可查。

### 新增不变量（5 条，总计 28 条）

- **INV-24 scope 原地追加只增不减且留痕**：`reason` / `by` / `at` 非空，`at` 不得早于 `createdAt` 或前一条追加，`addedFiles` 至少一条且不得重复；反例 `invalid/task-sheet/empty-amendment.md`。
- **INV-25 重签发必须声明范围关系**：声明 `supersedes` 必须填 `supersedeScope`；`narrowed` / `disjoint` 必须写依据；无 `supersedes` 却填 `supersedeScope` 视为关系无对端；反例 `invalid/bundle-scope-delta/`。
- **INV-26 scope 匹配语义与条目形式一致**：`match` 必须命中枚举；`exact` / `prefix` 时条目不得含通配符；反例 `invalid/task-sheet/prefix-with-glob.md`。
- **INV-27 验收与驳回事件必须携带机读结论**：`verified` / `rejected` 必须有 `payload.verdict` 且 `result` 命中 `reviewVerdicts`，`rejected` 另需 `failureReasonCode`；**只对 `verdictRequiredSince` 之后的事件生效**（此前是历史债务，不追溯、不改写证据）；反例 `invalid/state-journal-no-verdict/`。
- **INV-28 索引追加次数等于任务单追加条数**：索引声明 `scopeAmendmentCount` 时必须与任务单 `scope.amendments` 条数一致；反例 `invalid/bundle-scope-count/`。

### 适配层合规入口（新）

- 新增 `conformance/adapter/run_adapter.py`：吃适配层的 `adapter-manifest` + 真实 `journal.jsonl` / 状态索引 / 任务单 / 回执 / 策略包，跑不变量与策略断言。与本仓 `run.py` 的区别是**校验对象是接入项目的真实数据**，不是框架自己的 fixtures——这是"框架全绿但适配层 610 条结论为空"这类问题唯一的发现路径。
- 历史债务按清单的 `legacyTolerance`（`verdictBefore` / `taskSheetBefore` / `receiptBefore`）划定边界：**基准之后同类问题一律 error**，容忍不得变成永久豁免。

### 可复现性

- 新增 `requirements.txt`，钉住 `jsonschema==4.23.0` 与 `PyYAML==6.0.2`；CI 与本机共用同一份，`pip install -r requirements.txt` 后可在干净环境复现同一组检查项数字。此前 CI 用未钉版本的 `pip install jsonschema pyyaml`，而本机缺依赖时 `run.py` 直接 `ModuleNotFoundError`。

### 规范新增

- `docs/task-contract.md` §3.9–§3.11：scope 匹配语义、原地追加（含 R2 二次门禁与留痕要求）、重签发范围关系；§4 冻结条款改为"ready 后不可原地改，但可经 `scope-amended` 追加"。
- `docs/state-machine.md` §5 规则 15 / §7：`scope-amended` 事件的合法性、`from=to` 约束与投影口径；`verified` / `rejected` 必须携带 `verdict`（自 `verdictRequiredSince` 起）。
- `docs/adapter-conformance.md`（新）：适配层清单字段口径、合规入口用法、历史债务容忍边界。
- `docs/policy-packs.md`（新）：策略包写法、四类断言、severity 处置与 owner 归属。
- `docs/reliability.md` §9.2：周期时间**最小可用观测**——在 `timing` 未全量落地前，只要求 `verified` 与 `archived` 两个时点，先把"慢在哪一段"变成可算。
- `docs/tools.md` §8：补 V15 说明（适配层清单与策略包的契约覆盖）。

### 兼容性与采纳边界

- 旧任务单无需回填：`scope.match` 缺省 `prefix`，`amendments` 缺省空，`supersedeScope` 缺省 `null`。
- 旧索引无需回填：`scopeAmendmentCount` 未声明按 0 处理，且只在显式声明后参与 INV-28。
- `payload.verdict` 收紧只对 **`verdictRequiredSince`（2026-12-09）之后**的事件生效，且由 INV-27 而非 schema 强制：schema 层的可选性保证 682 份历史日志仍能原样重放（本版验收时实测过——把 verdict 做成 schema 必填，接入仓 682 份历史事件当场全红）。适配层可用清单里 `legacyTolerance.verdictBefore` 把边界前移，不重写历史证据。
- 适配层若尚未支持新能力，必须在清单 `capabilities` 里显式标注 `unsupported`，不得静默假装支持。

### 次版本级契约新增（agent-card 1.2.0，新增 2 条不变量）

- `schemas/agent-card.schema.json` 1.1.0 → **1.2.0**：新增可选 `gateAssurance`（`bypassProhibited` 恒真 + `remoteProtection` 状态与本地降级），把两条与技术栈无关的通用红线落成机读不变量。新增字段均为可选、向后兼容，不删除既有字段；`schemas/versions.json` 同步登记。
- 新增不变量 **INV-22 交付门禁不可绕过**：`gateAssurance.bypassProhibited` 必须为真，禁止 `--no-verify`、停用钩子、跳过 required checks；反例 `invalid/agent-card/bypass-allowed.json`。
- 新增不变量 **INV-23 远端保护缺失时降级不真空**：`remoteProtection.status` 为 unavailable/unknown 时 `localFallback` 必须非空；反例 `invalid/agent-card/fallback-missing.json`。不变量总数 21 → 23，反例登记 28 → 30。
- `docs/security-and-policy.md` 新增 §8「交付门禁红线」，`conformance/normative-anchors.json` 增对应锚点；`templates/agent-card.template.md` 与正例、样例同步。

### 次版本级规范新增（不改契约，不动 schema 哈希）

- `docs/autonomous-loop.md` §8.1 新增「派发不得阻塞编排者」：投递确认后编排者必须释放交互控制权；回执走文件 + 定时轮询；同一派发通道单任务在途；轮询未命中按租约兜底；无法释放控制时降级为文件检测并在 `deviationTable` 登记；聊天窗口出现「完成」不作为完成判据。同步 `docs/evolution.md` §3.1 与 `docs/reliability.md` §3，`conformance/normative-anchors.json` 增第四组锚点。
- `docs/autonomous-loop.md` §8.2 新增「按任务动态轮询，不留常驻扫描」：每次派发生成专用轮询计划，绑定 `taskId`、派发时间、回执路径与 `deadline`；命中或超时自删；状态按任务隔离；无在途任务不留永久通用扫描；动态是任务级生命周期，不是忙等。同步 `docs/evolution.md` §3.1 与 `docs/reliability.md` §3，`conformance/normative-anchors.json` 增第五组锚点。
- `docs/autonomous-loop.md` §8.2 升级为「按任务动态回收：事件优先，兜底有界」：计划显式绑定 `profile / nextCheckAt / attempt`；`deadline` 按任务难度分档（S 45 / M 90 / L 180 / XL 240 分钟，硬上限 4 小时）；事件驱动负责低延迟，10–15 分钟兜底只检查已注册任务；本地 supervisor 必须有单实例锁、原子账本与崩溃对账；无在途任务不留常驻扫描。同步 `docs/evolution.md` §3.1、`docs/reliability.md` §3 与 `conformance/normative-anchors.json` 第五组锚点。

### 修订号级文档修正（不改契约，不动 schema 哈希）

- 编排闭环确定性收口：`docs/task-contract.md` §6 明确 durable 回执内容寻址不可变、提交必须带 `Task: <taskId>` trailer（纯状态面 `Task: none`）；`docs/receipt-contract.md` 新增 §4.1「回执冻结与不可变」，规定先冻结后验收、归档只写状态面。适配层以 `receipt freeze`、commit-msg trailer、`state seal` 落地。
- `docs/reliability.md` §4.1 重试与失败定性：新增第三类**非失败事实**（通道被旁路：会话内直做 / 已由既有进程执行）。该类既非瞬时故障也非确定性缺陷，动作是「不计失败、不判终态、不推进重试计数」，记 `bypassed` + 旁路原因。写明判据：把流程性事实写成失败原因会让重试计数、熔断阈值与终态判定整体失真。
- `docs/reliability.md` §5.1 熔断：`half-open` 由「预留概念位」改为**正式状态迁移语义**，新增迁移表（`closed→open` 达阈值 / `open→half-open` 冷却期满只放一次试探 / `open→open` 冷期内保持 / `half-open→closed` 试探成功归零 / `half-open→open` 试探失败重开），并明确冷却期与阈值一样由适配层声明、计数必须持久化在状态面上。
- `docs/receipt-contract.md` §3.1：登记可选扩展字段 `changedFiles.commits`（7–40 位小写十六进制）。声明后文件域残留校验按**提交事实**比对，避免同批次多任务并行时把他人未提交改动算到本单；解析不到提交视为无证据，不得冒充通过。
- `README.md`：版本头更新为 2.1.0；补 `executor-session.schema.json` 与 `task-sheet` / `task-state-index` 1.2.0 目录说明；不变量口径统一为 21 条；反例登记数更新为 28。
- `conformance/README.md`：反例登记数同步为 28。
- `docs/state-machine.md` §8.1「状态面存储锚点（实现约束）」：状态平面不得只存在于 git 工作树，适配层必须锚定到工作树外的本机持久目录；CLI / PR 工具启动先恢复镜像、结束写回锚点，`CI=1` 或 state-free 模式禁用锚点；终态任务编号写入锚点侧退役台账、永久不复用。同步 `conformance/normative-anchors.json` 为该条款增列锚点短语「状态面存储锚点」「本机持久目录」「退役台账」。

### 校验器增强（不改契约，不动 schema 哈希）

- 新增 `conformance/normative-anchors.json` 与 `check_normative_docs`（V7）：把规范正文里的**可执行条款**登记成语义锚点（当前三组：`docs/reliability.md` §4.1 非失败事实、§5.1 half-open 冷却期「只放一次试探」、`docs/receipt-contract.md` §3.1 `changedFiles.commits`），逐条断言正文仍含该措辞。条款被改写或删除即失败并提示「同步更新清单」，堵住「正文改了、CI 仍全绿」的漂移。清单缺失、JSON 坏、`anchors` 为空同样判失败——删清单绕不过去。
- 闸门补面：`.github/workflows/contracts.yml` 的 push 路径（`push` 到 `main`）改为 `--changelog-base "${{ github.event.before }}"`，与 PR 一样执行 CHANGELOG 同步判据；`before` 为全零（首推 / 强推无基线）时回落全量结构闸门并跳过比对。

---

## [2.1.0] - 2026-11-23

**把“任务为什么慢、为什么卡、旧任务怎么退场”从口头经验变成契约。** 本版只新增可选字段与新增契约，不删除既有字段，属向后兼容的次版本升级；旧任务缺省 `riskClass` 按 `R1` 处理，旧索引缺省 `timing` / `dependencyResolutions` 视为未启用对应观测。

### 新增契约（1 份）

- `schemas/executor-session.schema.json` 1.0.0：执行器会话心跳契约。把“派发后是否真的在干活”从窗口 PID / 焦点推断改为 `starting → active → blocked → completed|failed|lost|canceled` 的可观测会话；`heartbeatAt` 与 `leaseExpiresAt` 必须自洽，终态必须写 `terminalAt`。运行态观测不替代任务事件日志。

### 升级契约（2 份）

- `schemas/task-sheet.schema.json` 1.1.0 → **1.2.0**：新增 `riskClass`（R0/R1/R2）、`riskRationale`、`gateProfile`，用于按风险选择门禁档；新增 `supersedes` / `supersededBy`，用于返修链之外的取代关系；`baselineRef` 明确优先记录任务分支切出点 / merge-base，禁止用登记动作后的移动 HEAD 冒充基线。
- `schemas/task-state-index.schema.json` 1.1.0 → **1.2.0**：新增 `riskClass`、`dependencyResolutions`（上游 failed/canceled/rejected 时的显式转接）、`timing`（queued / dispatched / firstProgress / receipt / verified / merged 与分段耗时）；归档仍只收终态与工件指针。

### 新增不变量（5 条，总计 21 条）

- **INV-17 风险分级可判定**：`riskClass` 必须在枚举内；R2 必须写 `riskRationale`；显式 `gateProfile` 不得为空。
- **INV-18 取代关系双向闭合**：`A.supersedes` 含 B ⇒ `B.supersededBy=A`，且 B 处于终态；双方任务单必须同时在场。
- **INV-19 上游被取代时依赖必须转接**：上游 failed/canceled/rejected 且有 `supersededBy` 时，下游必须记录 `basis=superseded` 且 `resolvedTo=后继任务`。
- **INV-20 周期时间单调且分段非负**：timing 各观测点不得倒退，`stageDurationsMs` / `totalMs` 不得为负。
- **INV-21 执行器会话心跳与租约自洽**：`startedAt ≤ heartbeatAt ≤ leaseExpiresAt`；终态必须写 `terminalAt` 且不早于最后心跳。

### 规范新增

- `docs/task-contract.md` §3.7–§3.9：风险分级、`gateProfile`、`supersedes` / `supersededBy` 字段口径；`baselineRef` 改为分支切出点语义。
- `docs/acceptance.md` §1：新增按 `riskClass` 选择门禁档的原则；五类核对不因档位降低而减少，只调整证据深度与执行范围。
- `docs/state-machine.md` §5 规则 4 / 规则 13：`baselineRef` 用切出点；上游被取代时下游依赖按后继任务转接，禁止静默阻塞或连带取消。
- `docs/autonomous-loop.md` §8.3：执行器会话必须 ack、心跳、进度、取消确认；无心跳按租约判 `lost` 并回收，不得把窗口存活当执行存活。
- `docs/reliability.md` §9：新增周期时间分段与 P50/P95 观测口径，明确排队、派发、执行、验收、CI、合并六段的分母。

### 兼容性

- 旧任务单无需回填新字段；适配层在读取时按默认值处理。
- 新字段均为可选，唯一新增必填约束只在“声明了对应关系/会话时”生效（`supersededBy` 与 `supersedes` 双向闭合、executor-session 心跳自洽）。
- 适配层若不支持 `executor-session`，必须在能力声明中显式标注 `executorSession: unsupported`，不得静默假装支持。

---

## [2.0.0] - 2026-11-16

**从"规范文档仓"升级为"规范 + 契约 + 校验"仓。** 契约不再只是一组 Markdown 表格：每份契约都有可执行的 schema 与反例，状态平面改为事件溯源，校验器与 CI 进入仓库。此次变更包含**准破坏性变更**（见下"兼容性"小节），故递增主版本。

### 边界变更（对外语义）

- 仓库定位由"纯文本规范仓"改为"规范 + 契约 + 校验仓"：新增 `conformance/`（校验器）与 `.github/workflows/contracts.yml`（CI）。
- 1.4.0 及以前在 README / `docs/evolution.md` 声称的"本仓库不含运行时代码、CI 配置与依赖清单"**不再成立**，已同步改写。仓库仍不含代理调度器、编排引擎与业务实现。
- `LICENSE` 不变（MIT）。

### 新增契约（5 份）

- `schemas/state-event.schema.json` 1.0.0：状态事件，14 种事件类型，`eventId` / `eventSeq` / `idempotencyKey` 三重唯一。
- `schemas/receipt.schema.json` 1.0.0：机读回执，21 个必填字段，七组字段 + 3 组 `allOf` 条件。
- `schemas/escalation.schema.json` 1.0.0：升级消息，`options` 至少两个。
- `schemas/approval.schema.json` 1.0.0：审批记录，6 个审批节点、3 种决策。
- `schemas/delivery-package.schema.json` 1.0.0：夜间交付包，8 个必填分组。
- `schemas/tool-audit-event.schema.json` 1.0.0：工具调用审计事件，`allowed` 需无 `reason` 限制、`denied` 必填 `reason`、`sensitive` 已批准必带 `approvalId`。

### 升级契约（3 份）

- `schemas/task-sheet.schema.json` 1.0.0 → **1.1.0**：新增 `contractRef`、`parentTaskId`；`createdAt` 收紧为 `date-time`；`artifactKind` 收敛为 8 值 `$defs`；`role` 收敛为 5 值 `$defs`。
- `schemas/task-state-index.schema.json` 1.0.0 → **1.1.0**：新增 `projection`（`journalPointer` / `lastEventSeq` / `rebuiltAt`）、`waitingOn` / `triggerReason`、`deadLetter` / `deadLetterReason`、`verdict.failureReasonCode`；`archivedTask` 收紧为 `additionalProperties: false`；两处 `if` 补 `required` 修掉**空真陷阱**（字段缺失时条件恒真，导致所有任务被误判违规）。
- `schemas/tool-contract.schema.json` / `agent-card.schema.json` / `review-handover.schema.json` → **1.1.0**：工具类别收敛为 8 值枚举；能力声明去 `human`、增 `availability` 4 值；意见交接件时间字段收紧为 `date-time`。

### 新增机制

**单载体原则**：任务单、工具声明、能力声明、意见交接件的字段只由 Markdown `frontmatter` 承载，`frontmatter` 即 schema 实例，正文只写解释与理由——修掉 1.4.0 的根本缺陷"同一字段两份载体、校验物理不可执行"。回执为机读 JSON，交付记录为人读 Markdown，两份文件同 `taskId`、指针互引（`receiptRef` / `deliveryRecord.ref`）。

**事件溯源**：`state/journal.jsonl` 是唯一写面（append-only），`state/index.json` 是其只读投影（带 `projection` 块）。`python conformance/rebuild_index.py` 重建，幂等（`rebuiltAt` 恒 `null` 时逐字节一致）作为 DoD 证据，由 INV-15 / INV-16 校验。

**16 条不变量**：`schemas/invariants.yaml` 定规范目录，`conformance/checks.py` 用函数注册表求值，无 DSL；每条必须有反例 fixture。

**迁移表补全与修正**：`transitions` 新增 `submitted → completed`（只能由 reviewer 触发）、`submitted → rejected`（必须带 `verdict.failureReasonCode` 并新开返修任务）、`working → ready`（仅租约超时 / 失联的显式释放，须写 `releaseReason`）；`auth-required` 冻结（`frozenStatuses` 收录、出边为空），缺授权一律进 `input-required` 并附升级消息。

**校验器与 CI**：`conformance/` 六个模块（`run.py` / `checks.py` / `acf_core.py` / `state_projection.py` / `rebuild_index.py` / `expected.json`），V1–V14 十四类护栏，23 个反例单元，`tests/` 13 条单测；`python conformance/run.py --changelog-gate` 挂进 CI。收尾实测（本机，2026-11-16）：**检查项 497、失败 0、fixtures 35/35 通过、不变量落地覆盖 16/16**（加 `--changelog-gate` 为 498 项、失败 0）；单测 `Ran 13 tests ... OK`。改造前的基线为 475 项 / 27 项失败，27 项全部落在文档层（README 收录、治理件缺失、CHANGELOG 条目），随本次收尾清零。

**版本三轴**：`schemas/versions.json` 登记 `framework` / `enums` / `contracts` 三轴与 `compatibility` 区间；V12 校验 `$id` 版本与登记一致。

**治理件**：`CONTRACTS.md`（契约清单与变更流程）、`GLOSSARY.md`、`QUICKSTART.md`、`CODEOWNERS`、`conformance/README.md`、`docs/rfc/RFC-0001-event-sourced-state.md`。

### 2.0.0 收尾补充（同一批次）

- **归档边界定案（F-12）**：`docs/state-machine.md` 新增规则 14，`docs/task-contract.md` §6.1 新增「归档触发（唯一）」三条（终态 + 回执与交付记录成对 + 保留窗口到期），并规定 `tasks[]` 与 `archivedTasks[]` 的 `taskId` 集合不相交；INV-10 增加该判据，新增反例 `fixtures/invalid/state/archived-still-active.json`。
- **依赖解锁定案（F-11）**：`docs/state-machine.md` 规则 3 改为「全部 `completed` 才解锁」，新增规则 13 定义上游 `failed`/`canceled`（默认自动 `canceled`，可配置转人工）与 `rejected`（等 `priorTasks` 的返修任务 `completed`）两条路径。自动执行归适配层（`NON-GOALS.md` #9）。
- **时间判据补齐（F-19）**：INV-06 从「`history.at` 不倒退」扩到「`claimedAt` 不晚于 `deadline`」，`_is_backwards` 按真实时刻比较（兼容 `Z` 与偏移），解析失败时退回字符串比较。
- **`baselineRef` 形式化（F-13）**：`docs/task-contract.md` §3.1 规定可解析形式（`<tag>@<commit>` / 40 位 SHA / 适配层等价形式），禁止「最新」「当前分支」这类不可比较值；跨仓解析归适配层（`NON-GOALS.md` #8），本仓首个锚点为 `v2.0.0` tag。
- **指针与枚举修正（F-23 / F-24）**：`docs/task-contract.md` §7 的章节指针由 `acceptance.md` §4 改为 §2.4 的 4.3；`$defs/reference.kind` 引用 `artifactKind` 8 值、工具 `category` 引用 `toolCategory` 8 值（V14 镜像）。
- **校验器单测（13 条）**：`conformance/tests/test_checks.py` 锁定 `if/then` 空真、枚举镜像路径、投影确定性与任务排序、迁移表出边、反例登记完整性、仓外输出；CI 增加 `python -m unittest discover -s conformance/tests -v` 步骤。
- **非目标与台账**：`NON-GOALS.md` 登记 11 项明确不做的事（含替代路径）与 6 项「已从非目标转为已落地」对照；`reviews/2026-11-16-缺陷闭环台账.md` 把审查 26 条逐条对到证据（23 闭环 / 3 部分闭环）并单列 10 条过程缺陷（N-01…N-10）。
- **版本锚定**：本仓首个 annotated tag `v2.0.0`，与 `schemas/versions.json` 的 `framework` 版本一致。

### 兼容性（准破坏性变更）

| 变更 | 影响 | 适配方式 |
| --- | --- | --- |
| `finalStatus` 由 3 值扩为 4 值（新增 `canceled`） | 严格校验旧枚举的消费方会拒收 | 适配层声明 `unknownEnumPolicy: tolerant`（默认）；`canceled` 必填 `cancellationReason` |
| 任务单 `status` 语义降级为"立项快照" | 依赖任务单回写运行态的流程失效 | 运行态改读状态索引；任务单冻结，不再回写 |
| `auth-required` 冻结 | 依赖该状态的流程无出边 | 一律改走 `input-required` + `escalation` |
| `finalStatus` / `reviewVerdict` 分离 | 原先混用一个字段的流程需拆分 | 终态看 `finalStatus`，验收结论看 `reviewVerdict` |
| `archivedTask` 收紧 | 归档条目带运行态字段会被拒 | 归档只留 `taskId` / `status` / `artifacts` |

### 历史留痕补记（F-07）

1.4.0 的变更记录声称"字段集合均未调整"，但 commit `49f0eb5` 实际改动 4 文件、+127 行且未入 CHANGELOG。本次补记：该提交属**未记录的契约扩展**，已在 2.0.0 的 schema 重写中一并归位并纳入版本三轴；此后契约改动必须同时更新 `CHANGELOG.md` 与 `schemas/versions.json`，否则 V11 / V12 拦截。

### 校验与回归

- 全套 schema 由 `Draft202012Validator` + `FormatChecker` 校验样例与 fixtures；
- 反例统计口径修正：反例必须**触发**登记的预期错误码且不得零触发才算通过（此前把"预期失败"误记为 fixture 失败，导致 34/34 被误报为 10/34）；
- 枚举镜像路径修正：`agent-card` 的角色 / 可用性走 `$defs.role.enum` / `$defs.availability.enum`；
- `receipt.gateResults[].specFiles` 由 `integer` 改为 `["integer","null"]`（用例数不适用时显式 `null`）；
- `reviews/evidence/*.out.txt` 行尾归一为 LF，全仓文本无 BOM、无 CRLF。

---

## [1.4.0] - 2026-11-16

契约复用与协商轮意见标准件成型：跨契约枚举 / 标识模式收敛为单一数据真相源；新增意见交接件 Schema、模板与中性样例；补熔断扩展位参数与计数口径。纯规范与 Schema 新增，无运行时代码、无脚本、无依赖清单。

本次为**向后兼容的新增规范章节、契约文件与内部结构收敛**，按上表递增次版本；既有契约的 `$id`、字段集合、枚举取值集合与既有字段语义保持不变。

### 新增

**枚举与模式数据真相源**

- `schemas/contract-enums.json`：跨契约复用的任务类型、任务状态、终态、验收三级结论枚举与 `taskId` 标识模式；供适配层读取常量，避免在适配层手写镜像。本文件为数据真相源，本身不是 JSON Schema。

**契约 Schema（新增第 5 份，JSON Schema Draft 2020-12）**

- `schemas/review-handover.schema.json`：协商轮意见交接件契约（标识头部、建议方案、风险、备选、争议点、建议结论、可选裁决）。

**模板与样例**

- `templates/review.template.md`：意见交接件骨架。
- `examples/example-review-handover.json`：中性占位意见交接件样例，标识均为演示值。

**规范正文**

- `docs/reliability.md` §5.1：熔断扩展位参数与计数口径 —— 通用计数维度、阈值参数归属、状态概念位、快速失败事件、与死信的分工；不固化阈值数值、不实现熔断逻辑。
- `docs/roles.md` §2.6、`docs/autonomous-loop.md` §9：补意见交接件契约指针。

### 结构收敛（取值不变）

- `schemas/task-sheet.schema.json`：任务类型、任务状态、`taskId` 模式收敛到内部 `$defs` 并以 `$ref` 复用；枚举取值与正则模式未变。
- `schemas/task-state-index.schema.json`：`taskId` 模式收敛到内部 `$defs`；状态枚举取值未变，并标注与 `contract-enums.json` 同源。

### 不变项

- 通用层零业务耦合不变：新增内容不含项目取值、命令名、路径与真实代理标识。
- 既有契约 Schema 不变：任务单、状态索引、工具契约、能力声明 Schema 的 `$id`、字段集合与枚举取值集合均未调整。
- 框架仓形态不变：仍无可执行代码、无脚本、无 CI 配置、无依赖清单。

---

## [1.3.0] - 2026-11-15

自治循环规范成型：新增环上自治循环规范与代理能力声明（Agent Card）标准件；纯规范与 schema 新增，无运行时代码、无脚本、无依赖清单。

本次为**向后兼容的新增规范章节与契约文件**，按上表递增次版本；既有任务单 / 状态索引 / 工具契约 schema 的字段集合与语义保持不变。

### 新增

**规范正文**

- `docs/autonomous-loop.md`：自治循环规范 —— 环上循环模型、自动决策与冻结动作边界、返修限次、死信与熔断预留位、崩溃恢复、夜间交付包结构、代理接入中性抽象。

**契约 Schema（新增第 4 份，JSON Schema Draft 2020-12）**

- `schemas/agent-card.schema.json`：代理能力声明契约（角色、能力标签、允许工具、资源范围、边界、可用性）。

**模板与样例**

- `templates/agent-card.template.md`：能力声明骨架。
- `examples/example-agent-card.json`：中性占位能力声明样例。

### 不变项

- 通用层零业务耦合不变：新增内容不含项目取值、命令名、路径与真实代理标识。
- 既有契约 schema 不变：任务单、状态索引、工具契约 schema 的 `$id` 与字段集合均未调整。
- 框架仓形态不变：仍无可执行代码、无脚本、无 CI 配置、无依赖清单；调度器、持久存储、协议客户端等承载属适配层 / 工具链演进，不在本版本实现。

---

## [1.2.0] - 2026-11-15

L1 工具契约标准件成型：新增工具契约规范、工具声明 schema、声明模板与中性样例；纯规范与 schema 新增，无运行时代码、无脚本、无依赖清单。

本次为**向后兼容的新增规范章节与契约文件**，按上表递增次版本；既有任务单 / 状态索引两份 schema 的字段集合与语义保持不变。

### 新增

**规范正文**

- `docs/tools.md`：工具契约规范 —— 工具原语分类、声明结构、输入 / 输出契约、副作用分级、权限收口、调用审计记录，以及六项标准机读校验护栏。

**契约 Schema（新增第 3 份，JSON Schema Draft 2020-12）**

- `schemas/tool-contract.schema.json`：工具声明契约（标识、类别、授权角色、副作用级别、资源范围、IO 契约、审计字段）。

**模板与样例**

- `templates/tool.template.md`：工具声明骨架（头部字段 + 正文各节占位）。
- `examples/example-tool-contract.json`：中性占位工具声明样例，标识与资源范围均为演示值。

### 不变项

- 通用层零业务耦合不变：新增内容不含项目取值、命令名、路径与真实任务标识。
- 既有契约 schema 不变：任务单与状态索引 schema 的 `$id` 与字段集合均未调整。
- 框架仓形态不变：仍无可执行代码、无脚本、无 CI 配置、无依赖清单；工具运行时与服务化属 L1 / L2 演进承载，不在本版本实现。

---

## [1.1.0] - 2026-11-15

规范边界补齐：终态工件归宿、归档条目字段口径、残留文件识别判据、历史回溯约定。

本次为**向后兼容的新增规范章节**，按上表递增次版本；契约字段未新增、未删除，状态枚举、字段必填性与既有字段语义保持 1.0.0 不变。

### 新增

**规范正文**

- `docs/state-machine.md` §5：新增状态规则 9「终态工件只登记已交付」与 §5.1「终态任务的工件归宿」——终态任务只登记已交付的工件指针，清单之外的半成品文件不登记为交付工件、不混入交付提交。
- `docs/task-contract.md` §6：新增 §6.1「归档条目字段口径」与 §6.2「历史回溯约定」——归档条目字段集合固定为 `taskId` / `status` / `artifacts`，运行态字段不回填、不二次补录；返修关联沿用 `priorTasks` 与同一 `contextId`，不新增字段。
- `docs/reliability.md` §6：新增第 5 条「残留文件识别」——以 `artifacts` 清单与 `scope.files` 为基线比对工作区实际新增文件，清单外文件判为残留，不进提交分组、不计入交付清单，并在交付记录落地组登记排除。

### 不变项

- 通用层零业务耦合不变：本次新增段落不含项目取值、命令名、路径与真实任务标识。
- schema 契约版本不变：两份 schema 的 `$id` 与字段集合均未调整。

---

## [1.0.0] - 2026-11-15

首个正式版本：规范正文、契约 schema、模板、适配层规范与示例一次成型。

### 新增

**入口**

- `README.md`：框架定位、两层模型、目录导览、快速上手、版本与兼容性。
- `CHANGELOG.md`：语义化版本记录规范（本文）。

**规范正文（10 篇）**

- `docs/roles.md`：角色模型（人 / 编排者 / 执行者 / 验收者 / 取证者 / 批评者）、职责与边界、角色隔离硬规则、编排模式选型与能力声明。
- `docs/task-contract.md`：任务单字段组、工件模型、概念映射、来源追溯与工件不可变规则。
- `docs/state-machine.md`：九态状态枚举、迁移路径、有效迁移约束、状态规则与协议映射注释。
- `docs/receipt-contract.md`：回执 / 交付记录七组字段、审计链、交付前自查清单。
- `docs/acceptance.md`：验收五类核对、脚本化项与人工判断分界、三级结论、验收独立性。
- `docs/reliability.md`：幂等、领取租约与超时释放、重试与失败定性、熔断与死信预留位、崩溃恢复、任务不可变。
- `docs/context-and-memory.md`：上下文隔离、四层记忆、跨代理传递规则、上下文压缩与重建。
- `docs/security-and-policy.md`：角色—工具—资源三级最小权限、工具副作用分级、策略即代码、机读与人工分层、机密处理、审计关联标识。
- `docs/human-in-the-loop.md`：环内 / 环上两种模式、审批节点、升级触发条件、升级消息标准字段。
- `docs/evolution.md`：四级演进路线、各级触发条件与不变项、协议概念扩展位。

**契约 Schema（2 份，JSON Schema Draft 2020-12）**

- `schemas/task-sheet.schema.json`：任务单契约。
- `schemas/task-state-index.schema.json`：状态索引契约。

**模板（2 份）**

- `templates/task-sheet.template.md`：任务单骨架，frontmatter + 正文章节占位。
- `templates/receipt.template.md`：交付记录骨架，七组字段占位。

**适配层与示例**

- `adapters/README.md`：适配层必须声明的六类映射项，只定义字段，不含任何项目取值。
- `examples/example-task-state-index.json`：中性占位样例，任务号与归组标识均为演示值。

### 许可

- `LICENSE`：MIT License，版权人 Zoran（2026）；通用层规范、schema 与模板的使用、修改与再分发遵循该许可。

### 约定

- 通用层零业务耦合：业务实体、工具链名称、真实任务标识与仓库路径不出现在本仓库。
- 协议相关内容只作为概念扩展位出现，本版本不实现任何协议适配。
- 仓库只含文档与 schema：无可执行代码、无脚本、无 CI 配置、无依赖清单。
