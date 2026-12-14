import json, os, re, sys, pathlib
from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]  # reviews/evidence/<file>.py → 仓根
# 快照说明：本脚本是某次人工审计的复现件，随真相源演进可能需要小改；它不是门禁，
# 也不构成「当前合规」的证据——当前状态以 `python conformance/run.py` 的输出为准。
out = []
def p(*a):
    line = " ".join(str(x) for x in a)
    out.append(line)

# ---------- 1. JSON 解析 ----------
p("=== [1] JSON 解析 ===")
jsonfiles = sorted(list(ROOT.glob("schemas/*.json")) + list(ROOT.glob("examples/*.json")))
docs = {}
for f in jsonfiles:
    try:
        docs[f.relative_to(ROOT).as_posix()] = json.loads(f.read_text(encoding="utf-8"))
        p("OK   ", f.relative_to(ROOT).as_posix())
    except Exception as e:
        p("FAIL ", f.relative_to(ROOT).as_posix(), e)

ids = {v.get("$id"): k for k, v in docs.items() if "$id" in v}
p("schema $id ->", json.dumps(ids, ensure_ascii=False))

# ---------- 2. 样例对 schema 校验 ----------
p("\n=== [2] 样例对 schema 校验（按 schemaRef 解析） ===")
FR = "https://json-schema.org/draft/2020-12/schema"
validators = {}
for k, v in docs.items():
    if k.startswith("schemas/") and "$id" in v:
        Draft202012Validator.check_schema(v)
        validators[v["$id"]] = Draft202012Validator(v)
    elif k.startswith("schemas/"):
        p("NOT-A-SCHEMA (无 $id):", k)

for k, v in docs.items():
    if not k.startswith("examples/"):
        continue
    ref = v.get("$id") or v.get("schemaRef")
    if ref in validators:
        errs = sorted(validators[ref].iter_errors(v), key=lambda e: list(e.path))
        if not errs:
            p("PASS ", k, "->", ref)
        else:
            p("FAIL ", k, "->", ref, "错误数", len(errs))
            for e in errs[:6]:
                p("      -", "/".join(map(str, e.path)) or "<root>", ":", e.message[:160])
    else:
        p("UNRESOLVED", k, "schemaRef =", ref, "（仓库内不存在该 $id）")

p("\n--- 2b. 附加：不按 schemaRef、按“对象类型”交叉试探 ---")
probe = {
    "examples/example-tool-audit-record.json": "urn:agent-collaboration-framework:schema:tool-contract:1.0.0",
    "examples/example-protocol-view.json": "urn:agent-collaboration-framework:schema:task-state-index:1.0.0",
}
for k, ref in probe.items():
    if ref not in validators:
        # 探针引用的是历史 $id：仓库里已升版，探针本身过期。显式报过期，不静默跳过。
        p(k, "按", ref, "校验 => STALE_PROBE（仓库内无此 $id，探针已过期）")
        continue
    errs = sorted(validators[ref].iter_errors(docs[k]), key=lambda e: list(e.path))
    p(k, "按", ref, "校验 =>", "PASS" if not errs else f"FAIL({len(errs)})")
    for e in errs[:4]:
        p("      -", "/".join(map(str, e.path)) or "<root>", ":", e.message[:140])

# ---------- 3. 枚举 / 模式真相源一致性 ----------
p("\n=== [3] contract-enums.json 与各 schema 的枚举镜像一致性 ===")
enums = docs["schemas/contract-enums.json"]
ts = docs["schemas/task-sheet.schema.json"]
si = docs["schemas/task-state-index.schema.json"]
tc = docs["schemas/tool-contract.schema.json"]
ac = docs["schemas/agent-card.schema.json"]

def cmp(label, canonical, mirror, where):
    same = canonical == mirror
    p(("MATCH " if same else "DRIFT ") + label, f"@ {where}")
    if not same:
        p("   canonical:", canonical)
        p("   mirror   :", mirror)

cmp("taskTypes", enums["taskTypes"], ts["$defs"]["taskType"]["enum"], "task-sheet/$defs/taskType")
cmp("taskStatuses", enums["taskStatuses"], ts["$defs"]["taskStatus"]["enum"], "task-sheet/$defs/taskStatus")
cmp("taskStatuses", enums["taskStatuses"], si["$defs"]["taskStatus"]["enum"], "state-index/$defs/taskStatus")
cmp("taskIdPattern", enums["taskIdPattern"], ts["$defs"]["taskId"]["pattern"], "task-sheet/$defs/taskId")
cmp("taskIdPattern", enums["taskIdPattern"], si["$defs"]["taskId"]["pattern"], "state-index/$defs/taskId")
cmp("taskIdPattern", enums["taskIdPattern"], docs["schemas/review-handover.schema.json"]["$defs"]["taskId"]["pattern"], "review-handover/$defs/taskId")
cmp("reviewVerdicts", enums["reviewVerdicts"], si["$defs"]["taskRecord"]["properties"]["verdict"]["oneOf"][0]["properties"]["result"]["enum"], "state-index/verdict.result")

p("\n--- 3b. 终态集合一致性 ---")
terminals_doc = ["completed", "failed", "canceled", "rejected"]
p("docs/state-machine.md §3 终态（人工摘录）:", terminals_doc)
p("contract-enums.terminalStatuses   :", enums["terminalStatuses"])  # v2.4 起 finalStatuses 更名为 terminalStatuses
p("=> 缺口:", [x for x in terminals_doc if x not in enums["terminalStatuses"]])

p("\n--- 3c. 角色枚举三处镜像 ---")
if "enum" not in ts.get("properties", {}).get("agentRole", {}):
    # 本脚本是 2026-11 的审计快照，写死了当时的 schema 形状（agentRole 内联 enum）。
    # 真相源演进后它跑不完，这是预期行为——快照不该为了"还能跑"而改写判据。
    out.append("\n[快照到期] agentRole 已从内联 enum 改为 $defs 引用，本脚本固定于旧形状，到此为止。")
    out.append("它不是门禁：当前合规状态以 `python conformance/run.py` 与 `run_adapter` 的输出为准。")
    print("\n".join(out))
    raise SystemExit(2)
cmp("role(task-sheet agentRole)", ts["properties"]["agentRole"]["enum"], ts["properties"]["agentRole"]["enum"], "task-sheet")
cmp("role(tool-contract)", ts["properties"]["agentRole"]["enum"], tc["$defs"]["role"]["enum"], "tool-contract/$defs/role")
cmp("role(agent-card)", ts["properties"]["agentRole"]["enum"], ac["$defs"]["role"]["enum"], "agent-card/$defs/role")
p("contract-enums 是否收录 role 枚举:", "role" in enums or "roles" in enums)
p("contract-enums 是否收录 sideEffect 枚举:", "sideEffects" in enums or "sideEffect" in enums)
p("contract-enums 是否收录 artifact kind 枚举:", "artifactKinds" in enums)
p("contract-enums 是否收录 availability 枚举:", "availabilities" in enums)
p("contract-enums 键集合:", list(enums.keys()))

p("\n--- 3d. 无 schema 覆盖的契约（有规范/模板/样例但无机读契约） ---")
have = {k.split("/")[-1].replace(".schema.json", "") for k in validators}
p("已有 schema:", sorted(have))
p("规范中存在的契约但无 schema: receipt(回执/交付记录) / escalation(升级消息) / delivery-package(夜间交付包) / audit-record(调用审计独立记录) / protocol-view(协议视图)")

# ---------- 4. Markdown 链接与章节引用可达性 ----------
p("\n=== [4] 引用可达性（文档相对链接 + § 章节指针） ===")
mds = sorted(ROOT.glob("*.md")) + sorted(ROOT.glob("docs/*.md")) + sorted(ROOT.glob("adapters/*.md")) + sorted(ROOT.glob("templates/*.md"))
secs = {}
for f in mds:
    rel = f.relative_to(ROOT).as_posix()
    text = f.read_text(encoding="utf-8")
    found = set()
    for m in re.finditer(r"^#{2,4}\s+(\d+(?:\.\d+)?)[\.\s、]", text, re.M):
        found.add(m.group(1))
    secs[rel] = found

link_re = re.compile(r"(?<![\w/])((?:docs|adapters|templates|examples|schemas)/[A-Za-z0-9\-_./]+\.(?:md|json))")
broken, dangling_sec, total_links = [], [], 0
for f in mds:
    rel = f.relative_to(ROOT).as_posix()
    text = f.read_text(encoding="utf-8")
    for m in link_re.finditer(text):
        total_links += 1
        target = m.group(1)
        if not (ROOT / target).exists():
            broken.append((rel, target))
    # \(\`docs/x.md\`\) §N 形式：向后 20 字符内找 §
    for m in re.finditer(r"((?:docs|adapters)/[A-Za-z0-9\-_./]+\.md)`?(?:[^§\n]{0,6})§(\d+(?:\.\d+)?)", text):
        target, num = m.group(1), m.group(2)
        if target in secs and num.split(".")[0] in {s.split(".")[0] for s in secs[target]} or num in secs.get(target, set()):
            pass
        else:
            dangling_sec.append((rel, target, num, sorted(secs.get(target, set()))))
    # 自指 §N（如 “见 §6.1”）
    for m in re.finditer(r"见[^§\n]{0,12}§(\d+(?:\.\d+)?)", text):
        num = m.group(1)
        if num not in secs.get(rel, set()):
            dangling_sec.append((rel, "(self)", num, sorted(secs.get(rel, set()))))

p("相对链接总数:", total_links, "| 断链:", len(broken))
for b in broken:
    p("   BROKEN", b)
p("可疑章节指针:", len(dangling_sec))
for d in dangling_sec:
    p("   SEC?", d[0], "->", d[1], "§" + d[2], "| 该文件已有章节:", d[3][:20])

# ---------- 5. 编码 / BOM / CRLF ----------
p("\n=== [5] 编码一致性（V5：无 BOM + LF） ===")
bom, crlf = [], []
for f in sorted(ROOT.rglob("*")):
    if ".git" in f.parts or not f.is_file():
        continue
    raw = f.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        bom.append(f.relative_to(ROOT).as_posix())
    if b"\r\n" in raw:
        crlf.append(f.relative_to(ROOT).as_posix())
p("BOM 文件:", bom or "无", "| CRLF 文件:", crlf or "无")

# ---------- 6. 通用层零业务耦合（泄漏扫描） ==-
p("\n=== [6] 零业务耦合泄漏扫描 ===")
# 接入方标识取单一真相源：conformance/neutrality-rules.json 的 N-01 兜底名单。
# 这里再抄一份真实接入方名字，等于把「谁是接入方」变成两处维护的事实——改一处漏一处，
# 而且这份脚本是审计证据，硬编码的人名会让取证脚本本身成为泄漏点。
_rules = json.loads((ROOT / "conformance" / "neutrality-rules.json").read_text(encoding="utf-8"))
# N-01 的形态是「字面量之间用 | 分隔」的正则；只取纯字面量分支，含元字符的分支跳过并计数。
_vendor = []
_skipped = 0
for _rule in _rules.get("rules", []):
    if _rule.get("id") != "N-01":
        continue
    for _alt in str(_rule.get("pattern", "")).split("|"):
        _alt = _alt.strip()
        if not _alt:
            continue
        if not re.search(r"[\\^$*+?()\[\]{}]", _alt):
            _vendor.append(_alt)
        else:
            _skipped += 1
if _skipped:
    print(f"!! N-01 有 {_skipped} 个分支含正则元字符，未作为字面量扫描（该分支由 V16 直接评估）")
if not _vendor:
    print("!! N-01 兜底名单为空或结构已变，泄漏扫描失去输入（快照到期，需重读 neutrality-rules.json）")
    raise SystemExit(2)
tokens = _vendor + ["D:\\", "C:\\", "localhost", "MCP-", "roleBindings", "projectId"]
hits = {}
for f in sorted(ROOT.rglob("*")):
    if ".git" in f.parts or not f.is_file() or f.suffix.lower() not in {".md", ".json", ".gitattributes"}:
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for tok in tokens:
        if tok in t:
            hits.setdefault(tok, []).append(f.relative_to(ROOT).as_posix())
for k, v in hits.items():
    p(f"  {k!r}: {v}")

# ---------- 7. README 目录导览 vs 实际文件 ----------
p("\n=== [7] README 声明 vs 实际文件 ===")
actual = {f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*") if f.is_file() and ".git" not in f.parts}
readme = (ROOT / "README.md").read_text(encoding="utf-8")
tree_part = readme[readme.find("```text"):readme.find("```\n\n阅读顺序")] if "```text" in readme else ""
listed = set(re.findall(r"[├└]── (\S+)", tree_part))
p("README 树中列出的一级条目:", sorted(listed))
for sub in ["docs", "schemas", "templates", "examples"]:
    la = set(re.findall(rf"[├└│\s]{{0,8}}[├└]── (\S+)", tree_part))
p("README 树列出的 examples:", sorted(n for n in listed if n.endswith(".json"))); 

# 简单统计：README 里是否提到每个 examples 文件名
for f in sorted(ROOT.glob("examples/*.json")):
    name = f.name
    p(("MENTIONED " if name in readme else "MISSING-IN-README "), "examples/" + name)

p("\n=== [8] 文档入链统计（README 七个问题表覆盖） ===")
for f in sorted(ROOT.glob("docs/*.md")):
    name = "docs/" + f.name
    p(f"{name:38s} README 提及: {readme.count(name)}  全仓入链: {sum(1 for g in mds if name in g.read_text(encoding='utf-8'))}")

_out_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "reviews" / "evidence" / "contract-audit.txt"
_out_path.parent.mkdir(parents=True, exist_ok=True)
_out_path.write_text("\n".join(out), encoding="utf-8", newline="\n")
print("\n".join(out))
