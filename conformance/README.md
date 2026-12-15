# conformance — 契约校验器

> 本目录是"规范 + 契约 + 校验"里的**校验**部分。它只做一件事：把 `docs/` 与 `schemas/` 里写下的规则，变成能跑、能失败、能复现的检查。
> 规则正文见 `docs/tools.md` §8；不变量目录见 `schemas/invariants.yaml`；契约清单见 `CONTRACTS.md`。

---

## 1. 用法

```bash
python conformance/run.py                    # 全量：静态检查 + fixtures + 不变量
python conformance/run.py --verbose          # 逐项打印（含通过项），用于取证
python conformance/run.py --changelog-gate   # 额外启用 V11：改规范面必须同带 CHANGELOG（读工作区）
python conformance/run.py --changelog-base origin/main  # CI 口径：与基线比对改动集
python conformance/run.py --report-json out.json                    # 结构化结果（CI 归档 / 趋势对比）
python -m conformance.adapter.run_adapter --manifest examples/example-adapter-manifest.json --root .  # 仓内示例，应 0 error
python -m unittest discover -s conformance/tests -v   # 校验器单测
python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓>   # 适配层合规（校真实数据）
python conformance/rebuild_index.py --journal state/journal.jsonl --out state/index.json
python conformance/rebuild_index.py --journal state/journal.jsonl --out state/index.json --stamp
```

| 参数 | 作用 |
| --- | --- |
| `--verbose` | 打印每一项检查与 fixtures 明细 |
| `--changelog-gate` | 启用 V11（读工作区 `git status`；工作区干净时判「无法判定」，见 §6） |
| `--changelog-base <ref>` | 启用 V11（与基线比对：`git diff <ref>...HEAD`，CI 用这个） |
| `--changelog-base REF` | CI 用：以 `git diff REF...HEAD` 取改动集做 V11，避免干净 checkout 下恒真 |
| `--report-json PATH` | 输出结构化结果：检查项总数、各护栏命中数、fixtures 通过数、不变量覆盖、退出码、失败明细；支持仓外绝对路径 |
| `--stamp`（rebuild） | 写入 `projection.rebuiltAt`；不加时该字段为 `null`，便于逐字节比对 |

输出读法：`检查项 N，失败 M`、`fixtures：X/Y 通过`、`不变量落地覆盖 N/N`。退出码非 0 表示有失败项。

---

## 2. 结构

| 文件 | 职责 |
| --- | --- |
| `run.py` | CLI 入口：装配注册表、跑静态检查、跑 fixtures、跑不变量、汇总 |
| `gen_docs.py` | 从真相源渲染 `CONFORMANCE.md` / `llms.txt` / `llms-full.txt`；V18 用同一套渲染结果比对仓内文件 |
| `checks.py` | V1–V22 中除 V15 以外的实现与 `invariants()`（32 条不变量的函数注册表） |
| `ledger.py` | 台账口径的唯一实现：收件箱 → 台账 → 看板；CLI 与 V19 共用，避免两套算法 |
| `collect_reports.py` | 台账 CLI：重算 / `--check` 防漂移 / `--strict` 周检 / `--now` 定台账时刻 |
| `guard-registry.json` | 护栏编号与每条护栏的 `limit`（拦不住什么），V17 / V18 的真相源 |
| `acf_core.py` | schema 注册表（`SCHEMA_FILES` / `SCHEMA_CODES`）、frontmatter / journal / JSON 加载器、`Facts` |
| `state_projection.py` | `project(events, journal_pointer)` 纯函数 + `normalize()`；唯一允许的投影实现 |
| `rebuild_index.py` | 投影重建 CLI |
| `expected.json` | 52 个反例的**预期错误码**与理由 |
| `adapter/run_adapter.py` | V15 适配层合规入口：吃接入仓的清单 / 日志 / 索引 / 任务单 / 回执 / 策略包 |
| `normative-anchors.json` | 规范正文条款锚点清单：每条短语必须在对应文档出现；改条款必须同步改清单（改动可见于 diff） |
| `guard-registry.json` | 护栏编号真相源：连续编号、实现文件、V15 子码；V17 逐值比对文档表格与「V1–Vn」范围声明 |
| `neutrality-rules.json` | V16 的数据面：项目标识 / 项目目录布局 / 项目工具链命令 / 本机绝对路径四类形态规则 |
| `tests/` | 校验器单测：锁定易回归判定，不替代 fixtures |
| `fixtures/valid/` | 必须全绿的正例单元 |
| `fixtures/invalid/` | 必须**触发**预期错误码的反例单元 |

---

## 3. V1–V22 错误码

| 码 | 含义 | 失败即说明 |
| --- | --- | --- |
| V1 | 任务单契约 | `frontmatter` 不符合 `task-sheet.schema.json` |
| V2 | 状态平面 | 索引 / 事件结构不符合 schema（`if` 条件缺 `required` 曾导致空真误判，已修） |
| V3 | 工件指针 | 回执或索引登记的指针不存在 |
| V4 | 相对链接 | Markdown 相对链接目标不存在（**只覆盖真超链接**，见 §6） |
| V5 | 编码 | 带 BOM / 含 CRLF / 非 UTF-8 |
| V6 | 工具契约 | 工具声明不符合 schema，或类别不在 8 值枚举 |
| V7 | 其余契约族 | 回执 / 升级 / 审批 / 交付包 / 协议视图 / 审计事件 / 能力声明 / 交接件不合规 |
| V8 | 不变量 | INV-01…INV-32 任一条被违反 |
| V9 | 模板漂移 | 模板字段不在 schema 路径内，或 schema 必填字段在模板缺失 |
| V10 | README 覆盖 | 规范 / 契约 / 模板 / 样例 / 校验器 / 治理件未被 README 收录 |
| V11 | CHANGELOG 同步 | 改动触及规范面但未改 `CHANGELOG.md` |
| V12 | 版本三轴 | `$id` 版本 ≠ `versions.json`，或 framework 版本无 CHANGELOG 条目 |
| V13 | 重放幂等 | 日志重建结果与提交索引不一致（INV-15 的机读入口） |
| V14 | 枚举镜像 | schema 枚举 / 模式与 `contract-enums.json` 不逐值一致 |
| V15 | 适配层合规 | 接入仓清单、真实事件 `verdict`、范围语义、回执必备组、策略断言不合规（见 `docs/adapter-conformance.md`） |
| V16 | 通用层中性占位 | 通用层契约面出现项目标识、项目目录布局、项目工具链命令或本机绝对路径（`reviews/` 与 `CHANGELOG.md` 例外） |
| V17 | 护栏编号自洽 | 注册表编号不连续、实现产出注册表外的码、文档编号表或「V1–Vn」范围声明与注册表不一致 |
| V18 | 对外入口自洽 | 生成物（`CONFORMANCE.md` / `llms.txt` / `llms-full.txt`）被手改或未随真相源重生成；不变量缺实现/缺反例且未降级；护栏没写 `limit`；`AGENTS.md` 的版本、路径、命令与真相源对不上 |
| V19 | 合规台账自洽 | `compliance/ledger.json` 或 `DASHBOARD.md` 与收件箱重算结果不一致；存在未登记回传；清单里的仓在台账里没有行（见 `docs/compliance-ledger.md`） |
| V20 | 门禁分档完备 | `conformance/tiers.json` 的词表或键集与实现不一致（新增阶段忘了分档）；`gateProfileFloor` 与 `riskClasses` 不同源或档位随风险下坠；某一档下没有任何阶段会运行（见 `conformance/tiers.json`） |
| V21 | 文档条数口径 | 正文里的条数与真相源推算值不一致（「36 个反例」而登记表有 48 条），或该断言已被改写/删除到无法命中（视为护栏失去落点） |
| V22 | 接入指引同源 | 接入手册（`docs/agent-onboarding.md`）与机读清单（`docs/agent-onboarding.json`）的步骤 id、槽位对不上；手册内嵌的清单骨架与机读副本不一致或过不了 `adapter-manifest` 契约；手册声明的契约版本与真相源不符；指引里提到的仓内路径不存在；声明的兼容区间不含当前框架版本；两仓互指的地址没出现在 README 里 |

---

## 4. 门禁分档（--profile）

默认 `full`。档位只决定**跑哪些阶段**，不改变判定强度：同一档内部仍是全量判定、失败即阻断。

| 档 | 面向 | 包含的阶段 |
| --- | --- | --- |
| `fast` | R0（文档 / 注释 / 零运行时影响） | 契约 `$id`、模板漂移、工件指针、相对链接、编码、fixtures、不变量覆盖 |
| `standard` | R1（普通实现 / 修复） | fast + 样例契约、枚举镜像、版本三轴、CHANGELOG 顺序、规范锚点、中性占位、护栏编号、对外入口、README 覆盖 |
| `full` | R2（核心 / 安全 / 迁移 / 跨模块） | standard + 合规台账、CHANGELOG 同步闸门、适配层（`--with-adapter`） |

三条规矩：

1. **档位有下限。** 任务单显式声明的 `gateProfile` 不得低于 `gateProfileFloor[riskClass]`（INV-32）。R2 想跑 `fast` 会被拦。
2. **跳过的阶段必须看得见。** 输出里标 `SKIP`，结构化报告里进 `skippedStages`。一份「跳过 12 个阶段」的 PASS 和一份「全跑了」的 PASS 不是同一个结论。
3. **分档表必须完备。** `conformance/tiers.json` 的键集必须与 `run.py` 真实运行的阶段逐项相等（V20）。新增检查却忘了分档，会直接失败——否则它会只在本人本地跑、在 CI 里从不跑，而「CI 绿」仍然成立。

`--with-adapter` 把适配层 A 码纳入同一份计数与退出码；不传就该在结论里明说「本次不含适配层」，不要把两件事混成一句「全绿」。

---

## 5. fixtures 约定

1. 一个目录一个"单元"，目录名即契约族（`task-sheet` / `receipt` / `state` / `state-journal-dup` …）；
2. 正例放 `fixtures/valid/<族>/`，必须全绿；
3. 反例放 `fixtures/invalid/<族>/`，并**必须**在 `expected.json` 登记 `codes` 与 `why`；
4. 反例的通过判据是**触发预期错误码**，不是"文件读得进去"：零触发视为护栏失效，与预期不符的错误码也视为失败；
5. 新增契约 → 至少一正一反；新增不变量 → 必须一反。

---

## 6. 新增一条检查的正确顺序

1. 在 `conformance/guard-registry.json` 登记编号与实现文件（编号必须连续）；
2. 按护栏类型选证据：**对象级**（V1 至 V9、V14、V16）在 `fixtures/invalid/` 写反例，并在 `expected.json` 登记 `codes` 与 `why`——**反例先于实现**，否则很容易写出一个永远为真的判定；**仓库级**（V10 至 V12、V17 至 V22）没有「一份坏契约」可造，改用 `tests/` 单测（注入错处，断言闸门随之变红）。
3. `checks.py` 写函数并挂进 `STATIC_CHECKS`；
4. 同步 `docs/tools.md` §8 与本文件 §3 的编号表；若是新不变量，同时改 `schemas/invariants.yaml`；
5. `python conformance/run.py` 全绿，把真实数字写进交付记录；
6. 若新增/修改的判定容易被后续重构改坏（条件分支、路径解析、排序、CLI 参数），在 `tests/` 补一条单测。

顺序颠倒（先写实现再补反例）会得到一个"拦不住任何东西但显示 PASS"的护栏；先写实现再补文档则会造出"代码有、规范无"。前者 `TestCounterexampleAttribution` 抓，后者 V17 抓。

---

## 7. 实现边界（务必知道）

- **只做结构**：本校验器不判断"改动是否正确"，语义判断仍归 reviewer（`docs/acceptance.md` §5）。
- **V4 覆盖有限（已声明，不返工）**：V4 只校验**真正的 Markdown 超链接**（方括号文字后紧跟圆括号相对路径的写法）。本仓的交叉引用绝大多数写成行内代码形式（如 `` `docs/acceptance.md` §2.4 ``），这类**文本引用不是超链接**，V4 覆盖不到；当前实际覆盖约 1 条链接。判定：把全文改成超链接需要改动每一处引用、收益低于成本，故登记为非目标（`NON-GOALS.md` #11），文本引用由验收清单人工复核。**不要把"V4 通过"读成"全仓引用无断链"。**
- **V11 依赖改动集来源**：不带参数时读 `git status --porcelain`（本地提交前用），在干净 checkout 的 CI 里会恒真；CI 必须传 `--changelog-base origin/<base>` 改为与基线比对。两种模式共用同一判据表，不另写一份脚本。
- **输出可写到仓外**：`rebuild_index.py --out` 支持绝对路径（如 CI 的 `$RUNNER_TEMP`）；仓库内路径显示相对路径，仓库外显示绝对路径。
- **V13 依赖投影器**：重建使用 `state_projection.project`，与生产投影器必须是同一实现，否则校验的是另一套逻辑。
- **枚举不许运行时补**：`contract-enums.json` 缺键直接失败，不做默认值兜底。
- **平台**：Windows 上把输出重定向到仓内文件会产生 CRLF，触发 V5；需要落盘证据时写到仓外。

---

## 8. 单测（`tests/`）

`tests/test_checks.py`（条数以 `CONFORMANCE.md` 与 `run.py --report-json` 为准，正文不硬写），覆盖 fixtures 覆盖不到的"判据本身"：

| 用例组 | 锁定的判定 |
| --- | --- |
| `TestConditionalTraps` | `if/then` 空真：字段缺失时不得触发 `then`；`deadLetter: true` 必须要求原因 |
| `TestEnumMirrors` | 20 组枚举镜像路径可解析、与真相源逐值一致 |
| `TestProjection` | 投影 / `normalize` 确定性、`tasks` 按 `taskId` 稳定排序 |
| `TestTransitionTable` | 终态与冻结态无出边、`submitted` 含 `completed`/`rejected`、`working` 含 `ready` |
| `TestV21Invariants` | 冻结态不可再变、R2 必带理由、supersede 双向一致、过期心跳 |
| `TestV22ScopeAndVerdict` | 追加必须真加条目（INV-24）、重签发必带范围关系（INV-25）、prefix 禁通配（INV-26）、验收必带 verdict（INV-27）、修订次数投影一致（INV-28）；含正例防误判 |
| `TestAdapterRunner` | 适配层语义：prefix/exact/glob 三种覆盖判定、策略断言命中与违规、框架版本区间不匹配必失败 |
| `TestCounterexamples` | 每个反例单元都已登记 `codes` + `why`（零触发守卫的前置条件） |
| `TestGuardSelfChecks` | 中性占位能拦住项目取值、护栏编号三处一致、CHANGELOG 倒序、示例清单在仓内跑通、`--report-json` 字段齐全 |
| `TestV26SoloReview` | 一人开发的自签路径：声明 self 的补偿控制（冷却期下限、签后重跑、R2 回滚方案）、"声明 24h 实际只等 2h"、以及独立签发不被自签要求拖住 |
| `TestV25HumanReviewAndModelIdentity` | 同一事实只改一个字段的对照：终审必须人签且不得代签（INV-29）、R2 模型身份必填且可解析（INV-30）、分歧先裁决再收尾（INV-31）、门禁档不得低于下限（INV-32） |
| `TestCounterexampleAttribution` | 反例归因：每个反例登记的不变量码必须来自 `invariants()`，否则说明它绿得不明不白 |
| `TestRebuildCli` | `rebuild_index.py` 写仓外路径不崩（CI 的 `$RUNNER_TEMP`） |
| `TestOnboardingGuide` | V22：接入手册与机读清单改坏任意一处（缺槽位 / 步骤 id 对不上 / 冒出未声明占位符 / 路径不存在 / 互指地址断裂 / 兼容区间排除当前版本 / 验收口径被删空），闸门必须随之报红 |

单测**不替代** fixtures：fixtures 证明"护栏能拦住已知坏样本"，单测证明"护栏的判据没被改坏"。两者任一失败都算闸门失败；CI 依次执行。

## 9. 依赖

依赖清单钉在仓库根的 `requirements.txt`（`jsonschema==4.23.0`、`PyYAML==6.0.2`）：CI 与本机装同一份，才不会出现"本机能跑、CI 数字不一样"。除这两项无其他第三方依赖。CI 见 `.github/workflows/contracts.yml`。

> 2026-12 的实测教训：此前依赖只在 CI 里 `pip install jsonschema pyyaml`（未钉版本），仓库内无 `requirements.txt`。结果在本机跑 `python conformance/run.py` 直接 `ModuleNotFoundError: No module named 'yaml'`——"565 项全绿"无法在干净环境自证。v2.2.0 起钉版本。
