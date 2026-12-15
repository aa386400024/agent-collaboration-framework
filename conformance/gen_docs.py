"""对外入口件的生成器：CONFORMANCE.md / llms.txt / llms-full.txt。

为什么要有这个文件
------------------
这三份文件都是「从真相源派生出来的」，不是新的真相源：
  - CONFORMANCE.md：不变量 → 执行点 → 钉住它的反例，三列必须能与代码对齐；
  - llms.txt：给接入 Agent 的一页索引（读什么、按什么顺序、哪些话是命令）；
  - llms-full.txt：全部规范正文（篇数由阅读清单算出）的「合规摘编」（章节骨架 + 可判定条款），
    让 Agent 一次吞下也不会抓错重点。

手写它们必然会漂移——本项目已经因为「文档写 V15、代码写 V14」翻过一次车。因此：
真相源（invariants.yaml / guard-registry.json / versions.json / expected.json / docs/）
→ 本文件（确定性渲染）→ 落盘三份文件 → V18 比对，任何一侧手改都会失败。

渲染必须是确定性的：不写生成时间、不写机器名、不写随机顺序，否则每次生成都产生 diff，
漂移校验就退化成「永远失败」。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent

VERSIONS = ROOT / "schemas/versions.json"
INVARIANTS = ROOT / "schemas/invariants.yaml"
REGISTRY = ROOT / "conformance/guard-registry.json"
EXPECTED = ROOT / "conformance/expected.json"
CHECKS_PY = ROOT / "conformance/checks.py"
ADAPTER_PY = ROOT / "conformance/adapter/run_adapter.py"

CONFORMANCE_OUT = ROOT / "CONFORMANCE.md"
LLMS_OUT = ROOT / "llms.txt"
LLMS_FULL_OUT = ROOT / "llms-full.txt"

BANNER = "<!-- 本文件由 `python conformance/gen_docs.py` 生成，勿手改；手改会被 V18 拦下 -->"

# 描述性文字的短名：这些是「人写的常量」，不是派生数据，改动会在 diff 里出现。
DOC_NOTES: dict[str, str] = {
    "README.md": "仓的全貌、三层模型、护栏清单、口径数字",
    "QUICKSTART.md": "从 clone 到第一条记录的最短路径（含最小可跑闭环）",
    "CONTRACTS.md": "契约变更流程、新增护栏的硬规定、反例优先",
    "GLOSSARY.md": "术语的唯一解释处",
    "NON-GOALS.md": "明确的边界声明：本仓不做什么",
    "AGENTS.md": "接入 Agent 的唯一入口：真相源优先级、接入步骤、禁止项",
    "CONFORMANCE.md": "条款 → 执行点 → 用例的机检映射表（生成物）",
}

CORE_READING = [
    ("AGENTS.md", "先读这一份：真相源优先级、接入步骤、不许做的事"),
    ("CONTRACTS.md", "契约怎么改、新护栏怎么加、为什么反例优先"),
    ("schemas/invariants.yaml", "32 条不变量的规范目录（机检与反例的锚点）"),
    ("conformance/README.md", "校验器怎么跑、错误码怎么读、检查怎么加"),
    ("docs/task-contract.md", "任务单与工件契约（Core）"),
    ("docs/state-machine.md", "状态机与事件溯源（Core）"),
    ("docs/receipt-contract.md", "回执契约与验收结论（Core）"),
    ("docs/acceptance.md", "验收口径与判定顺序（Core）"),
]

OPTIONAL_READING = [
    ("docs/human-in-the-loop.md", "升级、审批、拍板（按需）"),
    ("docs/policy-packs.md", "项目级可执行断言（按需）"),
    ("docs/reliability.md", "死信、重试、降级（按需）"),
    ("docs/context-and-memory.md", "上下文隔离与记忆分层（按需）"),
    ("docs/security-and-policy.md", "安全与策略（按需）"),
    ("docs/autonomous-loop.md", "自治循环（按需）"),
    ("docs/evolution.md", "演进与版本策略（按需）"),
    ("docs/tools.md", "工具类别、护栏编号表（查阅）"),
    ("docs/adapter-conformance.md", "适配层合规校验怎么用（接入时读）"),
    ("docs/compliance-ledger.md", "回传、台账与看板：谁在什么时候是绿的（接入后读）"),
    ("docs/model-identity.md", "模型身份与产物溯源：为什么回执要引用它（多模型混用时读）"),
    ("docs/solo-review.md", "一人开发下的终审：自签的声明、补偿控制与边界（小团队/单人必读）"),
    ("docs/private-repo-branch-guard.md", "私有仓分支门禁的两层落地（接入时读）"),
    ("docs/roles.md", "角色模型（查阅）"),
    ("docs/dashboard-contract.md", "看板数据块：静态可视化页面的数据来源与区块规则（要出看板时读）"),
    ("docs/agent-onboarding.md", "接入手册：把一个项目接进来的可执行步骤、占位符与验收口径（接入方先读）"),
    ("docs/rfc/", "RFC 提案模板与已接受提案（改动规范前读）"),
]

# 正文篇数一律由阅读清单算出：写死的数字迟早与目录对不上，而「篇数」正是
# 读者用来自查「我是不是漏读了」的锚点，错了比不写更糟。
DOC_COUNT = len([path for path, _ in CORE_READING + OPTIONAL_READING if path.startswith("docs/") and path.endswith(".md")])

MANDATORY_MARKERS = ("必须", "不得", "禁止", "视为", "一律", "只能", "不可")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_versions() -> dict[str, Any]:
    return _load_json(VERSIONS)


def load_registry() -> dict[str, Any]:
    return _load_json(REGISTRY)


def load_invariants() -> list[dict[str, Any]]:
    data = yaml.safe_load(INVARIANTS.read_text(encoding="utf-8")) or {}
    return list(data.get("invariants") or [])


def load_expected() -> dict[str, dict[str, Any]]:
    data = _load_json(EXPECTED)
    return dict(data.get("fixtures") or {})


def _source_text() -> dict[str, str]:
    return {
        "conformance/checks.py": CHECKS_PY.read_text(encoding="utf-8"),
        "conformance/adapter/run_adapter.py": ADAPTER_PY.read_text(encoding="utf-8"),
    }


def _emitters(invariant_id: str, sources: dict[str, str]) -> list[str]:
    return [name for name, text in sources.items() if f'"{invariant_id}"' in text]


def _counterexamples(invariant_id: str, expected: dict[str, dict[str, Any]]) -> list[str]:
    return sorted(key for key, entry in expected.items() if invariant_id in (entry.get("codes") or []))


def invariant_rows() -> list[dict[str, Any]]:
    """每行不变量：执行点 + 钉住它的反例 + 状态。

    状态只有三种，且第三种（缺失）会让 V18 直接失败：
      - ENFORCED：有实现、有登记反例；
      - DOCUMENTED ONLY：条款在，实现不在，且 invariants.yaml 里写明了 `status: documented-only` 与理由；
      - 其它：视为未落地。
    """
    sources = _source_text()
    expected = load_expected()
    rows: list[dict[str, Any]] = []
    for item in load_invariants():
        inv = str(item.get("id") or "")
        emitters = _emitters(inv, sources)
        exes = _counterexamples(inv, expected)
        declared_status = str(item.get("status") or "").strip()
        if declared_status == "documented-only":
            status = "DOCUMENTED ONLY"
        elif emitters and exes:
            status = "ENFORCED"
        else:
            status = "MISSING"
        rows.append(
            {
                "id": inv,
                "title": str(item.get("title") or ""),
                "applies": str(item.get("applies") or ""),
                "rule": str(item.get("rule") or ""),
                "emitters": emitters,
                "counterexamples": exes,
                "reason": str(item.get("why") or item.get("rationale") or ""),
                "status": status,
            }
        )
    return rows


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_conformance() -> str:
    versions = load_versions()
    framework = (versions.get("framework") or {}).get("version")
    registry = load_registry()
    guards = list(registry.get("guards") or [])
    rows = invariant_rows()
    expected = load_expected()

    enforced = [r for r in rows if r["status"] == "ENFORCED"]
    missing = [r for r in rows if r["status"] == "MISSING"]
    documented = [r for r in rows if r["status"] == "DOCUMENTED ONLY"]

    out: list[str] = []
    out.append(BANNER)
    out.append("")
    out.append("# CONFORMANCE：条款 → 执行点 → 钉住它的用例")
    out.append("")
    out.append(f"> framework {framework} ｜ 不变量 {len(rows)} 条（ENFORCED {len(enforced)} / DOCUMENTED ONLY {len(documented)} / 缺失 {len(missing)}）｜ 护栏 {len(guards)} 条 ｜ 登记反例 {len(expected)} 条")
    out.append(">")
    out.append("> 这张表的用途有两个，缺一不可：")
    out.append("> 1. **对内**：证明每条规范条款都由某段代码强制、并被某个反例钉住，而不是只写在文档里；")
    out.append("> 2. **对外**：它是接入 Agent 的验收清单——能照着它逐条自查，而不是靠通读全部正文自己总结。")
    out.append("")
    out.append("## 0. 怎么读")
    out.append("")
    out.append("| 状态 | 含义 | 允许存在吗 |")
    out.append("| --- | --- | --- |")
    out.append("| ENFORCED | 有实现、有登记反例；反例不触发即视为护栏失效 | 应当是这个 |")
    out.append("| DOCUMENTED ONLY | 条款在、实现不在，且写明理由 | 允许，但必须在「覆盖缺口」里列出 |")
    out.append("| MISSING | 有条款、无实现或无反例 | **不允许**，V18 直接失败 |")
    out.append("")
    out.append("「钉住它」一列给出的是反例文件：反例必须触发所列错误码，否则 `run.py` 判该反例失效。")
    out.append("换句话说，**这一列就是条款的真实测试覆盖率**，不是示意。")
    out.append("")
    out.append("**「约束的契约」就是适用范围。** 同一条不变量对不同接入方效力不同：只有当你真的提交某类契约时，")
    out.append("这条才落到你头上。列里出现多个契约名时（如 `task-sheet、receipt`），要逐个对照自己的落点，")
    out.append("不能只在其中一个上生效就算过。接入方核对自己的路径时，用清单里 `directories` / `statePlane` 声明的落点对照这一列。")
    out.append("")
    out.append("**这张表是框架维护者自己的解读，不是第三方认证。** 机检保证的是三件事：每条条款有实现指针、")
    out.append("有登记反例、且反例确实被触发过；它**不保证**这些反例真的证明了该条款的全部语义——")
    out.append("反例由写判定的人自己写，「反例触发了预期错误码」证明不了判定逻辑写对了。")
    out.append("补这一点的是 `conformance/tests/test_mutation.py`：挖掉一条判定，登记它的反例必须集体失守。")
    out.append("")

    out.append(f"## 1. 不变量（{len(rows)} 条）")
    out.append("")
    out.append("| 条款 | 内容 | 约束的契约 | 执行点 | 钉住它 | 状态 |")
    out.append("| --- | --- | --- | --- | --- | --- |")
    for r in rows:
        impl = "、".join(f"`{p.split('/')[-1]}`" for p in r["emitters"]) or "—"
        if r["counterexamples"]:
            first = r["counterexamples"][0]
            more = f" 等 {len(r['counterexamples'])} 条" if len(r["counterexamples"]) > 1 else ""
            ce = f"`{first}`{more}"
        else:
            ce = "—"
        out.append(f"| {r['id']} | {_cell(r['title'])} | {_cell(r['applies']) or '—'} | {impl} | {ce} | {r['status']} |")
    out.append("")

    out.append(f"## 2. 护栏（{len(guards)} 条）")
    out.append("")
    out.append("| 编号 | 名称 | 实现 | 它拦不住什么 |")
    out.append("| --- | --- | --- | --- |")
    for g in guards:
        impl = "、".join(f"`{p}`" for p in (g.get("impl") or [])) or "—"
        out.append(f"| {g.get('id')} | {_cell(str(g.get('title') or ''))} | {impl} | {_cell(str(g.get('limit') or '—'))} |")
    out.append("")

    out.append("## 3. 接入方验收清单（祈使句，照着做）")
    out.append("")
    out.append("1. 先读 `AGENTS.md`，按它给的真相源优先级取版本与编号，**不要**从 README 概述或旧会话推断当前协议。")
    out.append("2. 复制 `examples/example-adapter-manifest.json` 为接入仓的清单，把目录、状态面、门禁命令、策略包换成接入仓的真实取值。")
    out.append("3. 在接入仓根执行 `python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --report-json acf-report.json`，**报告为绿才算接好**，自我判断不算。")
    out.append("4. 把同一条命令挂进接入仓 CI，并用 `--level must` 卡住合并；「已挂 CI」必须能被报告证明，不能被声明。")
    out.append("5. 逐条核对本表第 1 节里 `applies` 命中你所用契约的条款，每条都要能指出在接入仓的哪份数据上生效。")
    out.append("6. 有 `DOCUMENTED ONLY` 条款且落在你的路径上时，在接入仓写明补偿措施——不要假设闸门替你兜住了。")
    out.append("")

    out.append("## 4. 覆盖缺口（自动生成）")
    out.append("")
    if missing:
        out.append("**缺失（必须修）**：")
        out.append("")
        for r in missing:
            out.append(f"- {r['id']} {r['title']}：实现 {len(r['emitters'])} 处、反例 {len(r['counterexamples'])} 条")
        out.append("")
    else:
        out.append("无缺少实现或反例的不变量。")
        out.append("")
        out.append("「无缺口」只针对**有没有实现指针、有没有登记反例**这一层。它不代表反例的语义强度足够，")
        out.append("也不代表这些条款在你那条接入路径上的判定顺序是对的——前者的证据是变异测试，后者要靠真实接入仓的第一轮跑。")
        out.append("")
    if documented:
        out.append("**仅文档级（需补偿措施）**：")
        out.append("")
        for r in documented:
            out.append(f"- {r['id']} {r['title']}：{r['reason'] or '未写理由'}")
        out.append("")
    no_ce_guards = [g for g in guards if not (g.get("limit") or "").strip()]
    if no_ce_guards:
        out.append("**未写 limit 的护栏**：" + "、".join(str(g.get("id")) for g in no_ce_guards))
        out.append("")
    out.append("---")
    out.append("")
    out.append("本表由 `conformance/gen_docs.py` 从 `schemas/invariants.yaml`、`conformance/expected.json`、")
    out.append("`conformance/guard-registry.json` 与实现源码渲染；任一处手改都会与真相源不一致，由 V18 拦下。")
    out.append("")
    return "\n".join(out)


def _doc_summary(path: Path) -> str:
    """取文档第一段引用块摘要（`> ...`），没有就退回一级标题。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    title = ""
    quote: list[str] = []
    for line in lines:
        if line.startswith("# ") and not title:
            title = line[2:].strip()
            continue
        if title and line.startswith(">"):
            quote.append(line.lstrip("> ").strip())
            continue
        if title and quote and line.strip() == "":
            pass
        if title and quote and not line.startswith(">"):
            break
    return title, "；".join(q for q in quote if q)


def _doc_index() -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for rel_path, note in list(DOC_NOTES.items()):
        # 不过滤存在性：生成结果必须与仓内文件是否已存在无关，否则「第一次生成」与
        # 「第二次生成」得到两份不同内容，漂移校验会永远失败。存在性由 V18 单独检查。
        rows.append((rel_path, note, ""))
    for sub, note in OPTIONAL_READING + CORE_READING:
        key = sub if sub in DOC_NOTES else f"docs/{sub}" if not sub.startswith("docs/") else sub
        path = ROOT / key
        if not path.exists():
            continue
        if path.is_dir():
            rows.append((key, note, ""))
            continue
        title, _ = _doc_summary(path)
        rows.append((key, note, title))
    # 去重保序
    seen: set[str] = set()
    unique: list[tuple[str, str, str]] = []
    for row in rows:
        if row[0] in seen:
            continue
        seen.add(row[0])
        unique.append(row)
    return unique


def render_llms_index() -> str:
    versions = load_versions()
    framework = (versions.get("framework") or {}).get("version")
    enums = (versions.get("enums") or {}).get("version")
    registry = load_registry()
    guards = list(registry.get("guards") or [])
    invariants = load_invariants()
    expected = load_expected()

    out: list[str] = []
    out.append("# agent-collaboration-framework (ACF)")
    out.append("")
    out.append("> 规范 + 机读契约（JSON Schema 2020-12）+ 模板 + 可执行闸门。**不是运行时**：不做调度、编排、会话隔离与业务实现。")
    out.append(f"> 版本：framework {framework} ｜ enums {enums} ｜ 护栏 {len(guards)} 条 ｜ 不变量 {len(invariants)} 条 ｜ 登记反例 {len(expected)} 条")
    out.append("")
    out.append("## 1. 你是 Agent 时，先记这三条")
    out.append("")
    out.append("1. **真相源优先级**（冲突时左边赢）：`schemas/versions.json` > `schemas/contract-enums.json` > `schemas/invariants.yaml` > `conformance/guard-registry.json` > `CONFORMANCE.md`（生成物）> `docs/` 正文 > `README.md` 概述。")
    out.append("2. **不得从旧会话、旧文档副本或已生成的产物推断当前协议**；README 与 docs 的概述只用于建立印象，取具体编号与版本一律回真相源。")
    out.append("3. **「接好了」的凭证是报告，不是声明**：`run_adapter --report-json` 出绿才算接好；口头或自述完成不算（这条对应 INV-22 / INV-12 的同一精神）。")
    out.append("")
    out.append("## 2. 阅读顺序（最小必读集 → 按需）")
    out.append("")
    out.append(f"必读（Core，{len([p for p, _ in CORE_READING if p.startswith('docs/')])} 篇规范 + {len([p for p, _ in CORE_READING if not p.startswith('docs/')])} 份治理件）：")
    out.append("")
    for path, note in CORE_READING:
        out.append(f"- `{path}` — {note}")
    out.append("")
    out.append("按需（用到哪条读哪条）：")
    out.append("")
    for path, note in OPTIONAL_READING:
        out.append(f"- `{path}` — {note}")
    out.append("")
    out.append("## 3. 要把一个项目接进来（接入手册）")
    out.append("")
    out.append("`docs/agent-onboarding.md` 是**可执行**的接入手册：两条轨道（只要一张看板页面 / 完整接入），")
    out.append("每步的目的、动作、验证与失败处置，外加要替换的占位符清单。")
    out.append("机读副本 `docs/agent-onboarding.json`（步骤 id / 槽位 / 命令模板 / 验收口径）由 **V22** 保证与手册同源。")
    out.append("")
    out.append("接入要引入**两个**仓：本仓给契约与导出器，`https://github.com/aa386400024/dashboard-kit` 给看板渲染器。")
    out.append("只看规范、不接项目的话，第三节可以跳过。")
    out.append("")
    out.append("## 4. 命令（可以照抄）")
    out.append("")
    out.append("```bash")
    out.append("# 框架仓自身全量闸门（PASS 才算改动合法）")
    out.append("python conformance/run.py")
    out.append("python conformance/run.py --changelog-gate          # 本地提交前：改动是否带 CHANGELOG（读工作区）")
    out.append("python conformance/run.py --changelog-base origin/<base>  # CI：与基线比对改动集（本地复现用 HEAD~1；基线==HEAD 判「基线无效」）")
    out.append("python conformance/run.py --report-json acf.json     # 机读报告（CI 归档 / 回传同一形状）")
    out.append("")
    out.append("# 单测（判据回归）")
    out.append("python -m unittest discover -s conformance/tests")
    out.append("")
    out.append("# 适配层：接入仓自检，报告为绿才算接好")
    out.append("python -m conformance.adapter.run_adapter \\")
    out.append("  --manifest <接入仓清单> --root <接入仓> --level must --report-json acf-report.json")
    out.append("")
    out.append("# 对外入口件重新生成（改了真相源之后必须重跑）")
    out.append("python conformance/gen_docs.py")
    out.append("```")
    out.append("")
    out.append(f"## 5. 文件地图（规范正文 {DOC_COUNT} 篇，篇数由阅读清单算出）")
    out.append("")
    out.append("| 路径 | 一句话 |")
    out.append("| --- | --- |")
    for path, note, _title in _doc_index():
        out.append(f"| `{path}` | {_cell(note)} |")
    out.append("")
    out.append("## 6. 反例即覆盖率")
    out.append("")
    out.append(f"`conformance/expected.json` 登记了 {len(expected)} 条反例，每条带预期错误码与理由。")
    out.append("反例不触发预期错误码，等同于该条款失去护栏——这是本项目最硬的一条工程约定：")
    out.append("**新增条款/护栏时先写反例，再写实现**（见 `CONTRACTS.md`）。")
    out.append("")
    out.append("## 7. 合订本")
    out.append("")
    out.append("`llms-full.txt` 是规范正文的合规摘编（章节骨架 + 可判定条款），同目录下可直接读；")
    out.append("它由 `conformance/gen_docs.py` 从 `docs/` 生成，与正文不会漂移。")
    out.append("")
    return "\n".join(out)


def _skeleton(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if re.match(r"^#{2,3} ", line)]


def _mandatory(text: str) -> list[str]:
    hits: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "|", "```", ">", "<!--")):
            continue
        if line.startswith(("- ", "* ")):
            line = line[2:].strip()
        if not any(marker in line for marker in MANDATORY_MARKERS):
            continue
        if len(line) > 240:
            line = line[:240] + "…"
        hits.append(line)
    return hits


def render_llms_full() -> str:
    versions = load_versions()
    framework = (versions.get("framework") or {}).get("version")
    docs: list[Path] = [ROOT / "CONTRACTS.md", ROOT / "NON-GOALS.md"]
    docs += [ROOT / name for name, _ in CORE_READING if name.startswith("docs/")]
    docs += [ROOT / name for name, _ in OPTIONAL_READING if name.startswith("docs/") and not name.endswith("/")]
    docs = [p for p in docs if p.is_file()]

    out: list[str] = []
    out.append(f"# ACF 规范合订本（framework {framework}）")
    out.append("")
    out.append("> 由 `conformance/gen_docs.py` 从 `docs/` 与治理件生成，勿手改。")
    out.append("> 收录口径：每篇给出「标题 / 摘要 / 章节骨架 / 可判定条款」。")
    out.append("> 「可判定条款」= 含「必须 / 不得 / 禁止 / 视为 / 一律 / 只能 / 不可」的句子；解释性段落不收，避免把合订本变成第二份正文。")
    out.append("> 约束力次序仍以原文档与真相源为准：合订本用于建立全局印象，取具体编号请回 `schemas/` 与 `conformance/guard-registry.json`。")
    out.append("")
    out.append("## 目录")
    out.append("")
    for i, path in enumerate(docs, 1):
        title, _ = _doc_summary(path)
        out.append(f"{i}. `{path.relative_to(ROOT).as_posix()}` — {title}")
    out.append("")

    for i, path in enumerate(docs, 1):
        rel_name = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        title, summary = _doc_summary(path)
        out.append("---")
        out.append("")
        out.append(f"## {i}. {title}")
        out.append("")
        out.append(f"`{rel_name}`")
        out.append("")
        if summary:
            out.append(f"> {summary}")
            out.append("")
        skeleton = _skeleton(text)
        if skeleton:
            out.append("### 章节骨架")
            out.append("")
            for line in skeleton:
                out.append(f"- {line.lstrip('#').strip()}")
            out.append("")
        rules = _mandatory(text)
        out.append(f"### 可判定条款（{len(rules)} 条）")
        out.append("")
        if rules:
            for line in rules:
                out.append(f"- {line}")
        else:
            out.append("- （本篇为查阅型文档，无强制条款）")
        out.append("")

    out.append("---")
    out.append("")
    out.append("## 附：护栏一览（编号真相源 `conformance/guard-registry.json`）")
    out.append("")
    out.append("| 编号 | 名称 | 它拦不住什么 |")
    out.append("| --- | --- | --- |")
    for g in load_registry().get("guards") or []:
        out.append(f"| {g.get('id')} | {_cell(str(g.get('title') or ''))} | {_cell(str(g.get('limit') or '—'))} |")
    out.append("")
    return "\n".join(out)


def targets() -> dict[Path, str]:
    return {
        CONFORMANCE_OUT: render_conformance(),
        LLMS_OUT: render_llms_index(),
        LLMS_FULL_OUT: render_llms_full(),
    }


def main() -> int:
    written = 0
    for path, content in targets().items():
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old == content:
            print(f"  未变  {path.relative_to(ROOT).as_posix()}")
            continue
        path.write_text(content, encoding="utf-8", newline="\n")
        print(f"  写入  {path.relative_to(ROOT).as_posix()}（{len(content.splitlines())} 行）")
        written += 1
    print(f"完成：{written} 份更新")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
