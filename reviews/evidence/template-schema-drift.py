import json, re, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]  # reviews/evidence/<file>.py → 仓根
out = []
def p(*a): out.append(" ".join(str(x) for x in a))

def schema_paths(obj, prefix=""):
    """收集 schema 中的字段路径（properties 一层 + 一层嵌套）。"""
    paths = set()
    def walk(node, pre, depth):
        if not isinstance(node, dict) or depth > 2:
            return
        for k, v in (node.get("properties") or {}).items():
            paths.add(pre + k)
            walk(v, pre + k + ".", depth + 1)
        for sub in ("oneOf", "allOf", "anyOf"):
            for s in node.get(sub, []) or []:
                walk(s, pre, depth)
    walk(obj, prefix, 0)
    
    return paths

def template_tokens(md):
    """模板里出现的字段名：frontmatter 键 + 反引号内的点路径标识。"""
    toks = set()
    fm = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    if fm:
        for line in fm.group(1).splitlines():
            m = re.match(r"^([A-Za-z][A-Za-z0-9_]*):", line.strip())
            if m: toks.add(m.group(1))
    for m in re.finditer(r"`([a-zA-Z][A-Za-z0-9_]*(?:\.[a-zA-Z][A-Za-z0-9_]*)*(?:\[\])?)`", md):
        toks.add(m.group(1).replace("[]", ""))
    return toks

pairs = [
    ("schemas/task-sheet.schema.json", "templates/task-sheet.template.md", "任务单"),
    ("schemas/tool-contract.schema.json", "templates/tool.template.md", "工具声明"),
    ("schemas/agent-card.schema.json", "templates/agent-card.template.md", "能力声明"),
    ("schemas/review-handover.schema.json", "templates/review.template.md", "意见交接件"),
]

for sf, tf, label in pairs:
    schema = json.loads((ROOT / sf).read_text(encoding="utf-8"))
    props = schema_paths(schema)
    required = set(schema.get("required", []))
    md = (ROOT / tf).read_text(encoding="utf-8")
    toks = template_tokens(md)
    p(f"\n=== {label}：{tf} vs {sf} ===")
    p("schema 字段数:", len(props), "| required:", sorted(required))
    unknown = sorted(t for t in toks if t not in props and t not in {"field", "schemaRef", "note", "handoverKind"} )
    p("模板中出现但 schema 未定义的字段（疑似漂移）:", unknown or "无")
    missing = sorted(r for r in required if r not in toks)
    p("schema 必填但模板未出现:", missing or "无")

# 回执：规范表 vs 模板
receipt_doc = (ROOT / "docs/receipt-contract.md").read_text(encoding="utf-8")
sec = receipt_doc[receipt_doc.find("## 1. 七组字段总览"):receipt_doc.find("## 2. 头部")]
doc_fields = set(re.findall(r"`([a-zA-Z][A-Za-z0-9_]*)`", sec))
tpl = template_tokens((ROOT / "templates/receipt.template.md").read_text(encoding="utf-8"))
p("\n=== 回执：receipt-contract.md §1 规范清单 vs receipt.template.md ===")
p("规范字段数:", len(doc_fields), sorted(doc_fields))
p("模板缺失的规范字段:", sorted(doc_fields - tpl) or "无")
p("模板多出的字段:", sorted(tpl - doc_fields) or "无")

# acceptance 五类 vs receipt 七组（人工映射核对，输出分组覆盖情况）
p("\n=== 回执七组 vs 验收五类的覆盖 ===")
groups = {
    "落地": ["changedFiles", "artifactRefs"],
    "证据": ["gateResults", "reproNotes"],
    "范围": ["scopeCheck", "parallelArtifactsExcluded", "noOutscopeRefactor"],
    "契约": ["contractChecks", "schemaVersion", "fieldAlignment"],
    "遗留": ["backlogItems", "openQuestions", "manualReviewList"],
    "偏差": ["deviationTable"],
    "结论": ["finalStatus", "reviewVerdict", "verdictRationale"],
}
acc = (ROOT / "docs/acceptance.md").read_text(encoding="utf-8")
acc_sec = acc[acc.find("## 2. 五类核对"):acc.find("## 3. 脚本化")]
for g, fs in groups.items():
    mentioned = sum(1 for f in fs if f in acc_sec)
    p(f"  {g}: 字段 {len(fs)} 个，在 acceptance §2 出现 {mentioned} 个")

# 输出落在证据目录里，默认值不指向任何一台机器的会话路径——写死本机绝对路径的脚本，
# 换个人跑就静默写到不存在的目录（或别人的会话目录），取证结果随之消失。
_out_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "reviews" / "evidence" / "template-schema-drift.txt"
_out_path.parent.mkdir(parents=True, exist_ok=True)
_out_path.write_text("\n".join(out), encoding="utf-8", newline="\n")
print("\n".join(out))
