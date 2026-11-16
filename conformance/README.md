# conformance — 契约校验器

> 本目录是"规范 + 契约 + 校验"里的**校验**部分。它只做一件事：把 `docs/` 与 `schemas/` 里写下的规则，变成能跑、能失败、能复现的检查。
> 规则正文见 `docs/tools.md` §8；不变量目录见 `schemas/invariants.yaml`；契约清单见 `CONTRACTS.md`。

---

## 1. 用法

```bash
python conformance/run.py                    # 全量：静态检查 + fixtures + 不变量
python conformance/run.py --verbose          # 逐项打印（含通过项），用于取证
python conformance/run.py --changelog-gate   # 额外启用 V11：改规范面必须同带 CHANGELOG
python conformance/rebuild_index.py --journal state/journal.jsonl --out state/index.json
python conformance/rebuild_index.py --journal state/journal.jsonl --out state/index.json --stamp
```

| 参数 | 作用 |
| --- | --- |
| `--verbose` | 打印每一项检查与 fixtures 明细 |
| `--changelog-gate` | 启用 V11（读工作区 `git status`，见 §6 的实现边界） |
| `--changelog-base REF` | CI 用：以 `git diff REF...HEAD` 取改动集做 V11，避免干净 checkout 下恒真 |
| `--stamp`（rebuild） | 写入 `projection.rebuiltAt`；不加时该字段为 `null`，便于逐字节比对 |

输出读法：`检查项 N，失败 M`、`fixtures：X/Y 通过`、`不变量落地覆盖 16/16`。退出码非 0 表示有失败项。

---

## 2. 结构

| 文件 | 职责 |
| --- | --- |
| `run.py` | CLI 入口：装配注册表、跑静态检查、跑 fixtures、跑不变量、汇总 |
| `checks.py` | V1–V14 的实现与 `invariants()`（16 条不变量的函数注册表） |
| `acf_core.py` | schema 注册表（`SCHEMA_FILES` / `SCHEMA_CODES`）、frontmatter / journal / JSON 加载器、`Facts` |
| `state_projection.py` | `project(events, journal_pointer)` 纯函数 + `normalize()`；唯一允许的投影实现 |
| `rebuild_index.py` | 投影重建 CLI |
| `expected.json` | 22 个反例的**预期错误码**与理由 |
| `fixtures/valid/` | 必须全绿的正例单元 |
| `fixtures/invalid/` | 必须**触发**预期错误码的反例单元 |

---

## 3. V1–V14 错误码

| 码 | 含义 | 失败即说明 |
| --- | --- | --- |
| V1 | 任务单契约 | `frontmatter` 不符合 `task-sheet.schema.json` |
| V2 | 状态平面 | 索引 / 事件结构不符合 schema（`if` 条件缺 `required` 曾导致空真误判，已修） |
| V3 | 工件指针 | 回执或索引登记的指针不存在 |
| V4 | 相对链接 | Markdown 相对链接目标不存在 |
| V5 | 编码 | 带 BOM / 含 CRLF / 非 UTF-8 |
| V6 | 工具契约 | 工具声明不符合 schema，或类别不在 8 值枚举 |
| V7 | 其余契约族 | 回执 / 升级 / 审批 / 交付包 / 协议视图 / 审计事件 / 能力声明 / 交接件不合规 |
| V8 | 不变量 | INV-01…INV-16 任一条被违反 |
| V9 | 模板漂移 | 模板字段不在 schema 路径内，或 schema 必填字段在模板缺失 |
| V10 | README 覆盖 | 规范 / 契约 / 模板 / 样例 / 校验器 / 治理件未被 README 收录 |
| V11 | CHANGELOG 同步 | 改动触及规范面但未改 `CHANGELOG.md` |
| V12 | 版本三轴 | `$id` 版本 ≠ `versions.json`，或 framework 版本无 CHANGELOG 条目 |
| V13 | 重放幂等 | 日志重建结果与提交索引不一致（INV-15 的机读入口） |
| V14 | 枚举镜像 | schema 枚举 / 模式与 `contract-enums.json` 不逐值一致 |

---

## 4. fixtures 约定

1. 一个目录一个"单元"，目录名即契约族（`task-sheet` / `receipt` / `state` / `state-journal-dup` …）；
2. 正例放 `fixtures/valid/<族>/`，必须全绿；
3. 反例放 `fixtures/invalid/<族>/`，并**必须**在 `expected.json` 登记 `codes` 与 `why`；
4. 反例的通过判据是**触发预期错误码**，不是"文件读得进去"：零触发视为护栏失效，与预期不符的错误码也视为失败；
5. 新增契约 → 至少一正一反；新增不变量 → 必须一反。

---

## 5. 新增一条检查的正确顺序

1. `docs/tools.md` §8 登记编号与判据；
2. `checks.py` 写函数并挂进 `STATIC_CHECKS`；
3. `examples/` 或 `fixtures/` 补正例；
4. `fixtures/invalid/` + `expected.json` 补反例；
5. `python conformance/run.py` 全绿，把真实数字写进交付记录。

顺序颠倒（先写检查再补文档）会造成"代码有、规范无"，V10/V11 迟早会把这类漂移挑出来。

---

## 6. 实现边界（务必知道）

- **只做结构**：本校验器不判断"改动是否正确"，语义判断仍归 reviewer（`docs/acceptance.md` §5）。
- **V11 依赖改动集来源**：不带参数时读 `git status --porcelain`（本地提交前用），在干净 checkout 的 CI 里会恒真；CI 必须传 `--changelog-base origin/<base>` 改为与基线比对。两种模式共用同一判据表，不另写一份脚本。
- **输出可写到仓外**：`rebuild_index.py --out` 支持绝对路径（如 CI 的 `$RUNNER_TEMP`）；仓库内路径显示相对路径，仓库外显示绝对路径。
- **V13 依赖投影器**：重建使用 `state_projection.project`，与生产投影器必须是同一实现，否则校验的是另一套逻辑。
- **枚举不许运行时补**：`contract-enums.json` 缺键直接失败，不做默认值兜底。
- **平台**：Windows 上把输出重定向到仓内文件会产生 CRLF，触发 V5；需要落盘证据时写到仓外。

---

## 7. 依赖

```
jsonschema>=4.18
pyyaml>=6.0
```

无其他第三方依赖。CI 见 `.github/workflows/contracts.yml`。
