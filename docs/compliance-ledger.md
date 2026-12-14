# 回传、台账与跨项目看板

> 一句话：`run_adapter` 证明「此刻这个仓合规」，本文件描述的是**怎么证明它下周还合规**。
>
> 定位：接入方读完 `docs/adapter-conformance.md` 之后读这一篇。未接入的话，这篇可以跳过。

---

## 1. 为什么要有第二层

一次性接入有三个典型结局，而且都不报错：

1. **门禁停了**：workflow 被改名、被 `continue-on-error`、被注释掉——单仓的下一次运行不会发生，所以没人发现它没发生。
2. **版本漂了**：框架发到 2.4，接入仓还按 2.2 的判据在自证合规；报告是绿的，结论其实是旧的。
3. **人走了**：接入时的负责人离职，报告没人看，红着也没人修。

单仓校验对这些失效方式完全无感——它只在你让它跑的那一刻有效。所以需要一份**有时间维度**的账：
每个接入仓在什么时候、对哪个提交、按哪个框架版本、得了什么结论。

---

## 2. 回传契约（`adapter-report` 1.0.0）

回传的是 `run_adapter --report-json` 的产物，形状由 `schemas/adapter-report.schema.json` 定义。

```bash
# 接入仓 CI 内
python -m conformance.adapter.run_adapter \
  --manifest <清单> --root . --level must \
  --report-json acf-report.json --report-junit acf-report.xml
```

最少要有的字段（缺则拒收）：

| 字段 | 为什么必须要 |
| --- | --- |
| `tool` + `reportVersion` | 防止别的工具产出同形状 JSON 冒充合规结论；major 不认识直接拒 |
| `generatedAt` | 新鲜度的唯一依据；没时间戳的报告无法判断「上周是不是绿的」 |
| `provenance.repo` | 归属；决定这份报告写进台账的哪一行 |
| `provenance.commit` | 去重与回溯；同一提交重复回传只算一次，不同提交按时间取最新 |
| `provenance.frameworkVersion` | 判定依据的版本；2.2 的绿不能算 2.4 的绿 |
| `level` | 必须 `must`（或更严的 `all`）；`should` 档的通过不能当合并门禁 |
| `result` + `blocking` | 二者必须自洽：`PASS` 却 `blocking > 0` 直接判报告非法 |
| `manualChecks` | 人工核验项单列；台账只计数展示，**永不计入自动通过** |

`provenance` 由 CLI 自动补齐（`--repo` / `--commit` 可显式覆盖），无需手工填写：

```bash
python -m conformance.adapter.run_adapter --manifest <清单> --root . --level must \
  --repo owner/name --commit "$(git rev-parse HEAD)" --report-json acf-report.json
```

---

## 3. 台账口径（`compliance/ledger.json`）

台账是**派生视图**，由 `conformance/collect_reports.py` 从 `compliance/reports/` 重算，`V19` 保证它不会被手改。

| 状态 | 判定 | 典型原因 |
| --- | --- | --- |
| **绿** | 最近一份 `PASS`，龄期 ≤ 该仓 `cadenceHours`，判级 `must`（或 `all`） | 正常 |
| **红** | 最近一份 `FAIL` | 真实不合规；按 `blocking_detail` 修 |
| **陈旧** | 最近一份 `PASS` 但超龄 | 门禁停了、workflow 改名、没人回传 |
| **缺报** | 在 `registry.json` 里，收件箱没有合法报告 | 接入未形成回传闭环 |
| **报告非法** | 有报告但形状/自洽性不合法 | 缺出生证明、结论与计数矛盾、时间不可解析 |
| **未登记** | 有报告但不在清单里 | 需要登记，或停止回传 |

三条实现细节，都会影响你读这张表的方式：

- **同一仓多份报告，按 `generatedAt` 取最新**，其余计为「已由新报告取代」，不删——历史要能回看。
- **台账时刻 `asOf` 取报告里最晚的 `generatedAt`**，不取墙钟。这样同一批报告无论何时重算都得到同一份台账（V19 才能逐字节比对）。墙钟只在周检时通过 `--now` 引入。
- **缺报也必须占一行**。清单里登记了却没有任何报告，是这一层最重要的信号；让它「不出现」等于让问题消失。

---

## 4. 健康度分档（为什么有两档退出码）

```bash
python conformance/collect_reports.py            # 默认：只有「红」算失败
python conformance/collect_reports.py --strict    # 周检：陈旧 / 缺报 / 非法 / 未登记 一并算失败
```

分档的理由是告警疲劳：如果一个「还没接入」的仓能让日常闸门天天红，所有人会很快学会忽略它。
所以日常只拦真问题，**周检才把「没人回传」当故障**。周检失败不阻断任何人的合并，只负责把沉默变成通知。

---

## 5. 与 V19 的分工

| | 管什么 | 不管什么 |
| --- | --- | --- |
| `collect_reports.py` | 重算、判状态、出退出码（健康度） | 不管报告是自报的，也不管接入方有没有真的在跑 |
| `V19`（`checks.py`） | 台账/看板必须等于重算结果；未登记回传必须为零；清单里的仓必须都有一行 | **不判「必须全员绿」**——红是合法状态，要修的是接入方，不是把台账改绿 |

这条分工是刻意的：框架仓的日常闸门不该被别人的红拖死，而「谁没回传」又不能在框架仓里被静默。

---

## 6. 它证明什么、不证明什么

**证明**：某个提交上存在一份形状合法、带出生证明的 `must` 档合规结论，且它来自 `run_adapter`。

**不证明**：

- 报告未被伪造。自报属性决定了这一层无法自证；能提高成本的是「报告必须由 CI 在仓库内生成并随流水线归档」（A8 已取证），以及「提交 SHA 必须对得上」。
- 人工核验项（M1–M4）已确认。它们在设计上就不进自动结论。
- 运行时行为合规。那是接入仓自己的运行时审计，不是静态判据能覆盖的。

**不替代**：单仓 `run_adapter` 的那次结论。榜是趋势视图；判定永远以各自 CI 的实际运行结果为准。

---

## 7. 新增一个接入方

1. 在 `compliance/registry.json` 的 `entries` 里加一行：`repo`、`role`（它在体系里承担什么）、`cadenceHours`（多久没回传算陈旧）；
2. 接入仓 CI 里加上回传步骤（见 §2），产物落到 `compliance/reports/`；
3. 跑 `python conformance/collect_reports.py`，确认该行变绿，且 `python conformance/collect_reports.py --check` 通过；
4. 提交：台账、看板、报告三者一起进 commit——**报告是证据，台账是结论，缺一个另一个就不可复核**。

---

## 8. 已知边界

- **收件箱是文件，不是服务**：报告要靠 CI 推或人搬，本仓不轮询任何平台的 API。好处是「谁在什么时候说了什么」始终有文件留痕；代价是需要一次搬运，搬运失败就表现为「陈旧」。
- **文件名不参与判定**：归属只认 `provenance.repo`。所以把别人的报告改个名放进来不会变成你的绿，但也没人阻止你把一份合法报告复制两份——去重按 (repo, commit, generatedAt) 做，重复只计一次。
- **陈旧阈值是统一的直觉，不是精确的 SLA**：`cadenceHours` 默认 168 小时只为与发版节奏对齐。真要按仓定 SLA，就在条目里各写各的。
- **周检失败需要有人看**：本仓只负责让失败发生。通知链路（邮件、IM、看板订阅）属于接入方的平台层。