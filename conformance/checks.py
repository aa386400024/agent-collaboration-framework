"""全部静态检查与不变量实现。每个函数只报问题，不打印、不退出。

错误码（与 docs/tools.md §8 一一对应；编号真相源是 conformance/guard-registry.json）：
  V1 任务单契约校验      V2 状态平面契约校验    V3 工件指针存在性
  V4 相对链接可达        V5 编码一致性          V6 工具契约校验
  V7 其余契约校验        V8 不变量              V9 模板↔schema 漂移
  V10 README 索引覆盖    V11 CHANGELOG 同步与顺序  V12 版本三轴一致
  V13 事件日志重放幂等   V14 枚举镜像一致
  V16 通用层中性占位     V17 护栏编号自洽        （V15 适配层合规在 conformance/adapter）
  V18 对外入口自洽       V19 合规台账自洽        V20 门禁分档完备
  V21 文档条数口径       V22 接入指引同源
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC
from pathlib import Path
from typing import Any

from . import state_projection
from .acf_core import (
    DEFAULT_SCHEMA_CODE,
    ROOT,
    SCHEMA_CODES,
    SCHEMA_FILES,
    Facts,
    Registry,
    fixture_cases,
    load_frontmatter,
    load_json,
    rel,
)


@dataclass
class Report:
    failures: list[tuple[str, str]] = field(default_factory=list)
    checks: int = 0
    # 每个错误码执行了多少次检查：--report-json 用它回答"这轮到底验了什么"
    code_counts: dict[str, int] = field(default_factory=dict)

    def check(self, code: str, ok: bool, message: str) -> bool:
        self.checks += 1
        self.code_counts[code] = self.code_counts.get(code, 0) + 1
        if not ok:
            self.failures.append((code, message))
        return ok

    def fail(self, code: str, message: str) -> None:
        self.checks += 1
        self.code_counts[code] = self.code_counts.get(code, 0) + 1
        self.failures.append((code, message))

    def absorb(self, other: Report) -> None:
        """把子报告的计数与失败并入本报告（分段统计不丢）。"""
        self.checks += other.checks
        for code, count in other.code_counts.items():
            self.code_counts[code] = self.code_counts.get(code, 0) + count
        self.failures.extend(other.failures)


TEXT_SUFFIXES = {".md", ".json", ".jsonl", ".yaml", ".yml", ".py", ".txt"}
VALID_EXAMPLE_CONTRACTS = {
    "task-sheet",
    "task-state-index",
    "state-event",
    "receipt",
    "escalation",
    "approval",
    "delivery-package",
    "tool-contract",
    "tool-audit-event",
    "agent-card",
    "review-handover",
    "protocol-view",
    "adapter-manifest",
    "policy-pack",
}


# ---------------------------------------------------------------- 契约与样例


def check_schemas(reg: Registry, rep: Report) -> None:
    for name, doc in reg.schemas.items():
        code = "V1" if name == "task-sheet" else "V2" if "state" in name else "V6" if name == "tool-contract" else "V7"
        rep.check(code, doc.get("$id", "").startswith(f"urn:agent-collaboration-framework:schema:{name}:"), f"{name} 的 $id 与契约名不符：{doc.get('$id')}")
        rep.check(code, "$schema" in doc and "2020-12" in doc["$schema"], f"{name} 的 $schema 必须为 Draft 2020-12")


EXAMPLE_CONTRACTS: dict[str, str] = {
    "example-task-state-index.json": "task-state-index",
    "example-tool-contract.json": "tool-contract",
    "example-tool-audit-record.json": "tool-audit-event",
    "example-agent-card.json": "agent-card",
    "example-executor-session.json": "executor-session",
    "example-review-handover.json": "review-handover",
    "example-protocol-view.json": "protocol-view",
    "example-receipt.json": "receipt",
    "example-escalation.json": "escalation",
    "example-approval.json": "approval",
    "example-delivery-package.json": "delivery-package",
    "example-state-event.json": "state-event",
    "example-adapter-manifest.json": "adapter-manifest",
    "example-policy-pack.json": "policy-pack",
}


def check_examples(reg: Registry, rep: Report) -> None:
    for path in sorted((ROOT / "examples").glob("*.json")):
        contract = EXAMPLE_CONTRACTS.get(path.name)
        if contract is None:
            rep.fail("V7", f"{rel(path)} 未在 conformance 的样例登记表中登记契约类型")
            continue
        code = SCHEMA_CODES.get(contract, DEFAULT_SCHEMA_CODE)
        data = load_json(path)
        ref = data.get("schemaRef") or data.get("contractRef")
        if ref is not None and reg.contract_of_ref(ref) != contract:
            rep.fail(code, f"{rel(path)} 的契约引用 {ref} 解析不到 {contract}")
        for err in reg.validate(contract, data):
            rep.fail(code, f"{rel(path)} 不满足 {contract}：{err}")
    check_enum_pointers(reg, rep)


def check_enum_pointers(reg: Registry, rep: Report) -> None:
    """样例与 fixture 里出现的值必须能在 contract-enums 找到（防幻觉枚举值）。"""
    enums = reg.enums
    pv = ROOT / "examples/example-protocol-view.json"
    if not pv.exists():
        rep.fail("V7", "缺 example-protocol-view.json")
        return
    data = load_json(pv)
    status_map = data.get("statusMap", {})
    keys = set(status_map)
    rep.check("V7", keys == set(enums["taskStatuses"]), f"协议视图 statusMap 键集必须等于 taskStatuses，实为 {sorted(keys)}")
    for key, value in status_map.items():
        rep.check("V7", value == enums["statusMap"].get(key), f"statusMap[{key}] 与真相源不符：{value} != {enums['statusMap'].get(key)}")


# ---------------------------------------------------------------- 枚举镜像


def _get(doc: Any, dotted: str) -> Any:
    node = doc
    for part in dotted.split("."):
        if isinstance(node, dict):
            node = node.get(part)
        elif isinstance(node, list):
            try:
                node = node[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return node


MIRRORS: list[tuple[str, list[tuple[str, str]]]] = [
    ("taskTypes", [
        ("task-sheet", "$defs.taskType.enum"),
        ("receipt", "properties.type.enum"),
        ("protocol-view", "properties.tasks.items.properties.type.enum"),
        ("delivery-package", "properties.tasks.items.properties.type.enum"),
    ]),
    ("taskStatuses", [
        ("task-sheet", "$defs.taskStatus.enum"),
        ("task-state-index", "$defs.taskStatus.enum"),
        ("state-event", "properties.from.enum"),
        ("state-event", "properties.to.enum"),
        ("escalation", "properties.currentStatus.enum"),
        ("protocol-view", "properties.tasks.items.properties.status.properties.framework.enum"),
        ("delivery-package", "properties.queueSnapshot.items.properties.status.enum"),
    ]),
    ("riskClasses", [("task-sheet", "$defs.riskClass.enum")]),
    ("executorSessionStatuses", [("executor-session", "$defs.sessionStatus.enum")]),
    ("terminalStatuses", [
        ("task-state-index", "$defs.terminalStatus.enum"),
        ("task-state-index", "$defs.archivedTask.properties.status.$ref"),
        ("receipt", "properties.finalStatus.enum"),
        ("delivery-package", "properties.tasks.items.properties.finalStatus.enum"),
    ]),
    ("roles", [
        ("task-sheet", "$defs.role.enum"),
        ("agent-card", "$defs.role.enum"),
        ("protocol-view", "properties.tasks.items.properties.agentRole.enum"),
    ]),
    ("sideEffects", [
        ("tool-contract", "$defs.sideEffect.enum"),
        ("tool-audit-event", "properties.sideEffect.enum"),
    ]),
    ("artifactKinds", [("task-sheet", "$defs.artifactKind.enum")]),
    ("availabilities", [("agent-card", "$defs.availability.enum")]),
    ("toolCategories", [
        ("tool-contract", "$defs.toolCategory.enum"),
        ("tool-audit-event", "properties.category.enum"),
    ]),
    ("failureReasonCodes", [
        ("task-state-index", "$defs.failureReasonCode.enum"),
        ("receipt", "properties.failureReasonCode.enum"),
    ]),
    ("failureClasses", []),
    ("eventTypes", [("state-event", "properties.type.enum")]),
    ("approvalNodes", [
        ("approval", "properties.node.enum"),
        ("delivery-package", "properties.pendingApprovals.items.properties.node.enum"),
    ]),
    ("approvalDecisions", [("approval", "properties.decision.enum")]),
    ("approverKinds", [("approval", "properties.approverKind.enum")]),
    ("reviewIndependence", [("approval", "properties.reviewIndependence.enum")]),
    ("gateProfiles", [("task-sheet", "$defs.gateProfile.enum")]),
    ("deploymentModes", [("model-identity", "properties.deploymentMode.enum")]),
    ("reviewVerdicts", [
        ("task-state-index", "$defs.taskRecord.properties.verdict.oneOf.0.properties.result.enum"),
        ("receipt", "properties.reviewVerdict.enum"),
        ("delivery-package", "properties.tasks.items.properties.reviewVerdict.enum"),
        ("state-event", "properties.payload.properties.verdict.properties.result.enum"),
    ]),
    ("scopeMatches", [("task-sheet", "$defs.scopeMatch.enum")]),
    ("scopeDeltas", [("task-sheet", "$defs.scopeDelta.enum")]),
    ("policySeverities", [("policy-pack", "properties.rules.items.properties.severity.enum")]),
    ("capabilityStates", [("adapter-manifest", "$defs.capability.enum")]),
]


def check_enums(reg: Registry, rep: Report) -> None:
    enums = reg.enums
    for key, targets in MIRRORS:
        canonical = enums.get(key)
        if canonical is None:
            rep.fail("V14", f"contract-enums 缺真相源键 {key}")
            continue
        for contract, path in targets:
            actual = _get(reg.schemas[contract], path)
            if isinstance(actual, str) and actual.startswith("#"):
                actual = _resolve_local_ref(reg.schemas[contract], actual)
                if isinstance(actual, dict):
                    actual = actual.get("enum", actual.get("type"))
                    if actual == "string":
                        continue
            if actual is None:
                rep.fail("V14", f"{contract} 的 {path} 不存在，无法镜像 {key}")
                continue
            if contract in {"receipt", "delivery-package"} and key in ("failureReasonCodes", "reviewVerdicts"):
                actual = [v for v in actual if v is not None]
            if key == "gateProfiles":
                # gateProfile 允许显式 null（表示由适配层按风险推导），词表只约束非空取值；
                # 历史别名（light / strict）同样被接受，由 INV-32 读时映射，接入层单独计数告警。
                actual = [v for v in actual if v is not None]
                canonical = list(canonical) + list((enums.get("gateProfileAliases") or {}).keys())
            if sorted(actual) != sorted(canonical):
                rep.fail("V14", f"{contract}.{path} 与 contract-enums.{key} 不一致：多 {sorted(set(actual) - set(canonical))} 少 {sorted(set(canonical) - set(actual))}")
            else:
                rep.check("V14", True, f"{contract}.{path} 与 {key} 一致")

    # 非可派发角色不得出现在任何可派发枚举
    for role in enums.get("nonRoutableRoles", []):
        for contract in ("task-sheet", "agent-card", "protocol-view"):
            doc = reg.schemas[contract]
            for path in ("$defs.role.enum", "properties.role.enum", "properties.tasks.items.properties.agentRole.enum"):
                got = _get(doc, path)
                if isinstance(got, list):
                    rep.check("V14", role not in got, f"{contract}.{path} 不得包含非可派发角色 {role}")

    # taskIdPattern / contractRefPattern 全仓一致
    id_pattern = enums["taskIdPattern"]
    for contract in ("task-sheet", "task-state-index", "state-event", "receipt", "escalation", "approval", "delivery-package", "protocol-view"):
        doc = reg.schemas[contract]
        found = _collect_patterns(doc)
        rep.check("V14", id_pattern in found, f"{contract} 的 taskId 模式与 contract-enums.taskIdPattern 不一致")
    ref_pattern = enums["contractRefPattern"]
    for contract, path in (("task-sheet", "$defs.contractRef.pattern"), ("receipt", "properties.contractRef.pattern"), ("protocol-view", "properties.contractRef.pattern")):
        rep.check("V14", _get(reg.schemas[contract], path) == ref_pattern, f"{contract} 的 contractRef 模式与真相源不一致")

    # transitions 表自身健全：键集等于状态集，值域合法，冻结态与终态为空出边
    transitions = enums.get("transitions", {})
    rep.check("V14", set(transitions) == set(enums["taskStatuses"]), f"transitions 键集必须等于 taskStatuses，实为 {sorted(transitions)}")
    for src, dsts in transitions.items():
        rep.check("V14", set(dsts) <= set(enums["taskStatuses"]), f"transitions[{src}] 含未知状态：{sorted(set(dsts) - set(enums['taskStatuses']))}")
    for terminal in enums["terminalStatuses"] + enums.get("frozenStatuses", []):
        rep.check("V14", transitions.get(terminal) == [], f"{terminal} 必须是空出边状态")
    rep.check("V14", "auth-required" in enums.get("frozenStatuses", []), "auth-required 必须在 frozenStatuses 中")
    rep.check("V14", "auth-required" in enums["terminalStatuses"] or transitions.get("auth-required") == [], "auth-required 不得有出边")
    rep.check("V14", set(enums.get("statusMap", {})) == set(enums["taskStatuses"]), "statusMap 键集必须等于 taskStatuses")
    for src, dsts in transitions.items():
        rep.check("V14", all((src, to) in {(s, t) for s, ts in transitions.items() for t in ts} for to in dsts), "transitions 自洽")


def _resolve_local_ref(doc: Any, ref: str) -> Any:
    node = doc
    for part in ref.lstrip("#/").split("/"):
        node = node[part]
    return node


def _collect_patterns(node: Any) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "pattern" and isinstance(value, str):
                found.append(value)
            else:
                found.extend(_collect_patterns(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_collect_patterns(item))
    return found


# ---------------------------------------------------------------- 模板漂移


TEMPLATE_TARGETS: list[tuple[str, str, bool]] = [
    ("templates/task-sheet.template.md", "task-sheet", True),
    ("templates/tool.template.md", "tool-contract", True),
    ("templates/agent-card.template.md", "agent-card", True),
    ("templates/review.template.md", "review-handover", True),
    # 人读视图：机读本体是 receipt.json，模板只允许放指针字段
    ("templates/receipt.template.md", "receipt", False),
    # 机读模板同样是分发件：R2 回执照它产出，就必须带上 INVO-30 要的字段。
    # 它此前不在表里，于是「模板与契约分叉」在最该被拦的地方没人拦。
    ("templates/receipt.template.json", "receipt", True),
]

VIEW_ONLY_KEYS = {"receiptRef", "deliveryRecordRef", "sourceRef"}
# 模板里的说明性键（不是契约数据）：JSON 模板允许一个顶层 note
TEMPLATE_DOC_KEYS = {"note"}


def check_templates(reg: Registry, rep: Report) -> None:
    for relpath, contract, full in TEMPLATE_TARGETS:
        path = ROOT / relpath
        if not path.exists():
            rep.fail("V9", f"缺模板 {relpath}")
            continue
        if path.suffix.lower() == ".json":
            meta = json.loads(path.read_text(encoding="utf-8"))
            meta = {k: v for k, v in meta.items() if k not in TEMPLATE_DOC_KEYS}
        else:
            meta, _ = load_frontmatter(path)
        schema_paths = _schema_paths(reg.schemas[contract], reg.schemas[contract])
        keys = _instance_paths(meta)
        if full:
            for req in reg.schemas[contract].get("required", []):
                rep.check("V9", req in keys, f"{relpath} 缺必填字段 {req}")
            unknown = sorted(k for k in keys if k not in schema_paths and not k.endswith(".additionalProperties"))
            rep.check("V9", not unknown, f"{relpath} 含 schema 未定义字段：{unknown}")
        else:
            unknown = sorted(k for k in keys if k not in schema_paths and k not in VIEW_ONLY_KEYS)
            rep.check("V9", not unknown, f"{relpath} 含非指针字段：{unknown}")


def _schema_paths(schema: Any, root: Any, prefix: str = "") -> set[str]:
    out: set[str] = set()
    if not isinstance(schema, dict):
        return out
    if "$ref" in schema:
        try:
            target = _resolve_local_ref(root, schema["$ref"])
        except Exception:
            return out
        return _schema_paths(target, root, prefix)
    for combinator in ("oneOf", "anyOf", "allOf"):
        for branch in schema.get(combinator, []) if isinstance(schema.get(combinator), list) else []:
            out |= _schema_paths(branch, root, prefix)
    props = schema.get("properties")
    if isinstance(props, dict):
        for key, value in props.items():
            out.add(prefix + key)
            out |= _schema_paths(value, root, prefix + key + ".")
    items = schema.get("items")
    if isinstance(items, dict):
        out |= _schema_paths(items, root, prefix)
    return out


def _instance_paths(obj: Any, prefix: str = "") -> set[str]:
    out: set[str] = set()
    if isinstance(obj, dict):
        for key, value in obj.items():
            out.add(prefix + key)
            out |= _instance_paths(value, prefix + key + ".")
    elif isinstance(obj, list):
        for item in obj:
            out |= _instance_paths(item, prefix)
    return out


# ---------------------------------------------------------------- 链接 / 编码


LINK_RE = re.compile(r"\]\((?!http|https|mailto|#)([^)\s]+)")


def check_links(reg: Registry, rep: Report) -> None:
    # 扫描集与 V5 同源：仓库认得的 .md 文件。两套扫描集会出现「同一份文件，一条查一条不查」——
    # 接入方在仓里放一个被 .gitignore 排除的草稿，V4 会因它的断链报红，V5 却看不见它。
    # 解码失败不在这里判：交给 V5（编码一致性）给出可读结论，别让检查器自己抛异常变成 V0。
    for path in _scannable_text_files():
        if path.suffix.lower() != ".md":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for raw in LINK_RE.findall(text):
            target = raw.split("#")[0].strip()
            if not target or target.startswith("<"):
                continue
            resolved = (path.parent / target).resolve()
            rep.check("V4", resolved.exists(), f"{rel(path)} 的链接目标不存在：{raw}")
            if resolved.is_dir():
                continue


def check_encoding(reg: Registry, rep: Report) -> None:
    for path in _scannable_text_files():
        raw = path.read_bytes()
        rep.check("V5", not raw.startswith(b"\xef\xbb\xbf"), f"{rel(path)} 带 UTF-8 BOM")
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            rep.fail("V5", f"{rel(path)} 非 UTF-8：{exc}")
            continue
        rep.check("V5", b"\r\n" not in raw, f"{rel(path)} 含 CRLF 行尾")


def _scannable_text_files() -> list[Path]:
    """V5 的扫描集：仓库认得的文本文件。

    用 `git ls-files --cached --others --exclude-standard` 而不是 `rglob("*")`：
    后者会把 `.gitignore` 明确声明「不属于仓库」的文件也算进来（闸门报告、编辑器目录、虚拟环境），
    于是「文件在磁盘上存在」被当成「文件违约」——一条与 `.gitignore` 直接矛盾的判定。
    非 git 环境（例如解压出来的源码包）退回全量扫描，宁可多扫，不静默漏扫。
    """
    import subprocess

    try:
        proc = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
    except OSError:
        proc = None
    if proc is not None and proc.returncode == 0 and proc.stdout:
        files = [ROOT / name for name in proc.stdout.split("\0") if name]
        return sorted(p for p in files if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES)
    out = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if any(part in {".git", "node_modules", ".venv"} for part in path.parts):
            continue
        out.append(path)
    return out


# ---------------------------------------------------------------- 工件指针


def check_pointers(reg: Registry, rep: Report) -> None:
    pointer_dirs = list((ROOT / "examples").glob("*.json"))
    fixture_dir = ROOT / "conformance/fixtures"
    if fixture_dir.exists():
        pointer_dirs += [p for p in fixture_dir.rglob("*.json") if p.suffix == ".json"]
    for path in pointer_dirs:
        try:
            data = load_json(path)
        except Exception:
            continue
        for pointer in _collect_pointers(data):
            resolved = (ROOT / pointer).resolve()
            rep.check("V3", resolved.exists(), f"{rel(path)} 的工件指针不存在：{pointer}")


def _collect_pointers(node: Any) -> list[str]:
    out: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"taskSheet", "deliveryRecord", "reply"} and isinstance(value, str):
                if not value.startswith("<"):
                    out.append(value)
            out.extend(_collect_pointers(value))
    elif isinstance(node, list):
        for item in node:
            out.extend(_collect_pointers(item))
    return out


# ---------------------------------------------------------------- README 覆盖


def check_readme(reg: Registry, rep: Report) -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    groups = {
        "docs": sorted((ROOT / "docs").rglob("*.md")),
        "schemas": sorted((ROOT / "schemas").glob("*.json")),
        "templates": sorted((ROOT / "templates").glob("*")),
        "examples": sorted((ROOT / "examples").glob("*.json")),
        "conformance": [
            ROOT / "conformance/run.py",
            ROOT / "conformance/checks.py",
            ROOT / "conformance/acf_core.py",
            ROOT / "conformance/state_projection.py",
            ROOT / "conformance/rebuild_index.py",
            ROOT / "conformance/expected.json",
            ROOT / "conformance/gen_docs.py",
        ],
        "governance": [
            ROOT / "AGENTS.md",
            ROOT / "CONTRACTS.md",
            ROOT / "GLOSSARY.md",
            ROOT / "QUICKSTART.md",
            ROOT / "CODEOWNERS",
            ROOT / "CONFORMANCE.md",
            ROOT / "llms.txt",
            ROOT / "llms-full.txt",
        ],
    }
    for group, paths in groups.items():
        for path in paths:
            if not path.exists():
                rep.fail("V10", f"{group} 清单里的文件不存在：{rel(path)}")
                continue
            name = path.name
            rep.check("V10", name in readme, f"README 未收录 {rel(path)}")


# ---------------------------------------------------------------- 版本三轴


def check_versions(reg: Registry, rep: Report) -> None:
    versions = reg.versions
    declared = versions.get("contracts", {})
    rep.check("V12", set(declared) == set(SCHEMA_FILES), f"versions.json 契约集合与 schemas 目录不一致：缺 {sorted(set(SCHEMA_FILES) - set(declared))} 多 {sorted(set(declared) - set(SCHEMA_FILES))}")
    for name, entry in declared.items():
        doc = reg.schemas.get(name)
        if not doc:
            continue
        actual = doc["$id"].rsplit(":", 1)[-1]
        rep.check("V12", actual == entry.get("version"), f"{name} 的 $id 版本 {actual} 与 versions.json {entry.get('version')} 不一致")
        rep.check("V12", entry.get("path") == SCHEMA_FILES[name], f"versions.json 中 {name} 的 path 与 schemas 实际路径不一致")
    framework = versions.get("framework", {})
    rep.check("V12", bool(framework.get("version")), "versions.json 缺 framework.version")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    rep.check("V12", f"## [{framework.get('version')}]" in changelog, f"CHANGELOG 缺 framework {framework.get('version')} 条目")
    enums_version = (versions.get("enums") or {}).get("version")
    actual_enums = reg.enums.get("schemaVersion")
    rep.check("V12", enums_version == actual_enums, f"contract-enums 的 schemaVersion {actual_enums} 与 versions.json {enums_version} 不一致")
    compat = versions.get("compatibility", [])
    rep.check("V12", len(compat) >= 1 and all({"range", "meaning"} <= set(item) for item in compat), "versions.json 的 compatibility 每条必须含 range 与 meaning")

    # 2. README 目录树里逐个标注的契约版本号必须等于真相源。
    # 只校验 versions.json ↔ schema $id 是不够的：读者看的是 README 的目录树，
    # 那里把 task-sheet 写成 1.3.0（真值 1.4.1）时，没有任何一道闸门会响。
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    labelled = re.findall(r"^\s*[│├└─\s]*([a-z0-9-]+\.schema\.json)\s*#\s*([0-9]+\.[0-9]+\.[0-9]+)", readme, flags=re.M)
    rep.check("V12", bool(labelled), "README 目录树里没有识别到任何「<schema>.json # x.y.z」标注：标注格式被改形或删掉了")
    for filename, label in labelled:
        stem = filename[: -len(".schema.json")]
        entry = declared.get(stem)
        if not entry:
            rep.check("V12", False, f"README 目录树标注了 {filename}，但 versions.json 里没有这份契约")
            continue
        rep.check(
            "V12",
            label == entry.get("version"),
            f"README 目录树把 {filename} 标为 {label}，真相源是 {entry.get('version')}",
        )


# ---------------------------------------------------------------- CHANGELOG 闸门


def check_changelog(reg: Registry, rep: Report, enabled: bool, base: str | None = None) -> None:
    """V11：改动触及规范面时必须同时改 CHANGELOG。

    两种取改动集的方式：
      - 默认：读工作区 `git status --porcelain`（本地提交前用）；工作区干净时**判失败**——
        干净 checkout 下这个集合必然为空，「无违规」会退化成恒真，护栏变成绿灯装饰。
      - base：读 `git diff --name-only <base>...HEAD`（CI 里对基线比对）

    base 模式下必须区分三种情形，否则两种完全不同的失败会被合成一个：
      1. 有改动 → 正常判定；
      2. **基线解析出来就是 HEAD** → 判「基线无效」：此时 diff 恒空，闸门等于没跑。
         这不是「无法判定」，而是「传错了基线」，处置方式是把基线换成 `HEAD~1` 或
         `${{ github.event.before }}`——错误信息必须说这一句，否则排查会绕到别处去；
      3. **真的零改动提交**（基线是 HEAD 的祖先且中间无改动）→ 通过：没有变更就不需要 CHANGELOG。
         第 2 种与第 3 种在 diff 输出上完全一样，只能靠 `rev-parse` 比较基线与 HEAD 来分辨。
    """
    if not enabled:
        return
    import subprocess

    if base:
        cmd = ["git", "diff", "--name-only", f"{base}...HEAD"]
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            rep.fail("V11", f"git diff 基线 {base} 不可用：{proc.stderr.strip()}")
            return
        changed = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        if not changed:
            head = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8"
            )
            base_rev = subprocess.run(
                ["git", "rev-parse", "--verify", f"{base}^{{commit}}"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            if head.returncode == 0 and base_rev.returncode == 0 and head.stdout.strip() == base_rev.stdout.strip():
                rep.fail(
                    "V11",
                    f"基线无效：{base} 就是 HEAD（{head.stdout.strip()[:7]}），diff 恒为空，闸门等于没跑。"
                    "请换一个确实早于本次改动的基线：CI 用 ${{ github.event.before }}，本地用 HEAD~1",
                )
                return
            # 基线是 HEAD 的祖先且中间无改动：真的没有变更要同步，判通过并说明原因
            rep.check("V11", True, f"{base} 与 HEAD 之间没有改动，无需 CHANGELOG 条目")
            return
    else:
        cmd = ["git", "status", "--porcelain"]
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
        if proc.returncode != 0:
            rep.fail("V11", f"git status 不可用：{proc.stderr.strip()}")
            return
        changed = []
        for line in proc.stdout.splitlines():
            if not line.strip():
                continue
            path = line[3:].strip()
            if " -> " in path:  # 重命名条目取新路径
                path = path.split(" -> ")[-1].strip()
            changed.append(path)
        if not changed:
            # 干净 checkout 下 `git status` 必然为空 → governed 为空 → 「没有违规改动」恒真。
            # 恒真的护栏不是护栏，是绿灯装饰：CI 照着这条命令跑，规范面改动可以不带 CHANGELOG
            # 直接进主干，而框架侧一无所知。所以这里从「静默通过」改成「判定不可执行」。
            rep.fail(
                "V11",
                "改动集为空（干净工作区），无法判定 CHANGELOG 同步："
                "CI 请传 --changelog-base <基线>（如 origin/main 或 ${{ github.event.before }}）；"
                "本地请在提交前跑，或显式传 --changelog-base HEAD~1",
            )
            return

    governed = [p for p in changed if p.split("/")[0] in {"docs", "schemas", "templates", "examples", "adapters", "conformance"} or p in {"CODEOWNERS", "CONTRACTS.md", "GLOSSARY.md", "QUICKSTART.md"}]
    has_entry = "CHANGELOG.md" in changed
    rep.check("V11", not governed or has_entry, f"改动触及规范面但 CHANGELOG.md 未更新：{governed[:5]}")


def _changelog_versions() -> list[tuple[tuple[int, ...], str, int]]:
    """按出现顺序取 CHANGELOG 的 `## [x.y.z]` 标题：((major, minor, patch), 原文, 行号)。"""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    out: list[tuple[tuple[int, ...], str, int]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^##\s+\[([0-9]+)\.([0-9]+)\.([0-9]+)\]", line)
        if m:
            out.append(((int(m.group(1)), int(m.group(2)), int(m.group(3))), line.strip(), lineno))
    return out


def check_changelog_order(reg: Registry, rep: Report) -> None:
    """V11：条目必须按版本倒序。

    顺序错乱的代价不在读，而在 diff：最新版本若被埋在中段，评审时的第一屏就看不到
    这次到底改了什么，回滚点也失去"从上往下就是由新到旧"这条默认约定。
    """
    entries = _changelog_versions()
    rep.check("V11", bool(entries), "CHANGELOG.md 里没有任何 `## [x.y.z]` 条目")
    for index in range(1, len(entries)):
        previous = entries[index - 1]
        current = entries[index]
        rep.check(
            "V11",
            current[0] < previous[0],
            f"CHANGELOG 条目必须按版本倒序：第 {current[2]} 行的 {current[1]} 排在 {previous[1]} 之后"
            "（版本号更大者必须更靠上）",
        )


# ---------------------------------------------------------------- 中性占位（V16）

NEUTRALITY_RULES = ROOT / "conformance/neutrality-rules.json"


def _load_neutrality() -> dict[str, Any]:
    data = load_json(NEUTRALITY_RULES)
    if not isinstance(data.get("rules"), list) or not data["rules"]:
        raise ValueError("neutrality-rules.json 缺 rules")
    for index, rule in enumerate(data["rules"], 1):
        if not rule.get("id") or not rule.get("pattern"):
            raise ValueError(f"neutrality-rules.json 第 {index} 条规则缺 id 或 pattern")
        re.compile(rule["pattern"])  # 编译失败即规则本身坏了，必须当场抛
    return data


def neutrality_scan(path: Path, rules: dict[str, Any]) -> list[tuple[str, str]]:
    """对一个文件做中性占位扫描，返回 (rule_id, 说明) 列表。非文本文件跳过。"""
    if path.suffix.lower() not in TEXT_SUFFIXES:
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    out: list[tuple[str, str]] = []
    for rule in rules["rules"]:
        match = re.search(rule["pattern"], text, flags=re.M)
        if not match:
            continue
        out.append((rule["id"], f"命中「{rule.get('name') or rule['id']}」：{match.group(0)!r}"))
    return out


def check_neutrality(reg: Registry, rep: Report) -> None:
    """V16：通用层契约面不出现项目特定取值。

    这条规则从 v2.0.0 就写在 README 的硬不变量里，但一直没有闸门兜着——规则自己
    不被闸门覆盖，是本项目最容易被读者指出的自相矛盾。本检查把它变成可执行断言：
    判据是形态（项目名 / 项目目录 / 工具链命令 / 绝对路径），不是列举名单。

    `reviews/` 与 `CHANGELOG.md` 不参与：前者是历史证据，后者是发版记录，两者都要
    保留真实数字与真实接入方名称，把它们抹掉等于销毁证据。
    """
    rules = _load_neutrality()
    roots: list[str] = list(rules.get("roots") or [])
    rep.check("V16", bool(roots), "neutrality-rules.json 未声明扫描根（roots）")
    for root in roots:
        base = ROOT / root
        if not base.exists():
            rep.fail("V16", f"中性占位扫描根不存在：{root}")
            continue
        files = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for path in files:
            hits = neutrality_scan(path, rules)
            if not hits:
                rep.check("V16", True, f"{rel(path)} 无项目特定取值")
                continue
            for _rule_id, message in hits:
                rep.fail("V16", f"{rel(path)} {message}")


# ---------------------------------------------------------------- 护栏编号自洽（V17）

GUARD_REGISTRY = ROOT / "conformance/guard-registry.json"
GUARD_DOCS = ("docs/tools.md", "conformance/README.md")


def _registry_guard_ids() -> list[str]:
    data = load_json(GUARD_REGISTRY)
    return [g["id"] for g in data.get("guards", [])]


def check_doc_numbers(reg: Registry, rep: Report) -> None:
    """V21：手写文档里出现的条数必须等于真相源推算值。

    为什么需要这条：`AGENTS.md` §4 要求「数字以 run.py 输出为准」，但那条规矩只约束**生成物**。
    手写正文里的「36 个反例」「16 篇」「INV-28」「6 个审批节点」没有任何人核对，于是逐版漂移——
    而这份仓是给接入 Agent 读的，它会把过期数字当事实（以为只有 36 条反例而漏检新增的那些）。

    做法是「断言 + 覆盖」双查：每一条声明既要比对数值，也必须仍然能在文档里命中。
    只比对不覆盖的话，把句子删掉就能让护栏失效——去掉断言本身也是一种漂移。
    """
    for claim in DOC_NUMBER_CLAIMS:
        text = (ROOT / claim.path).read_text(encoding="utf-8")
        matches = claim.pattern.findall(text)
        if not matches:
            rep.fail("V21", f"{claim.path} 找不到「{claim.describe}」这条断言：文案被改形或删掉了，护栏随之失去落点")
            continue
        for found in matches:
            groups = found if isinstance(found, tuple) else (found,)
            keys = [claim.key] + [claim.second_key or claim.key] * (len(groups) - 1)
            for raw, key in zip(groups, keys, strict=True):
                actual = doc_number(key)
                rep.check(
                    "V21",
                    int(raw) == actual,
                    f"{claim.path} 写「{claim.describe}」为 {raw}，真相源是 {actual}（{claim.source}）",
                )


@dataclass(frozen=True)
class DocNumberClaim:
    path: str
    pattern: re.Pattern[str]
    key: str
    source: str
    describe: str
    second_key: str | None = None


def _count_docs_pages() -> int:
    return len([p for p in (ROOT / "docs").glob("*.md")])


def doc_number(key: str) -> int:
    """真相源推算：文档里能写的每个条数，都必须能从这里算出来。"""
    if key == "fixtures_total":
        return len(fixture_cases(ROOT / "conformance/fixtures"))
    if key == "fixtures_valid":
        return len([p for p in fixture_cases(ROOT / "conformance/fixtures") if "valid" in p.parts])
    if key == "fixtures_invalid":
        return len(load_json(ROOT / "conformance/expected.json").get("fixtures", {}))
    if key == "invariants":
        from . import gen_docs as _gen_docs

        return len(_gen_docs.invariant_rows())
    if key == "guards":
        return len(_registry_guard_ids())
    if key == "contracts":
        return len(load_json(ROOT / "schemas/versions.json").get("contracts", {}))
    if key == "docs_pages":
        return _count_docs_pages()
    if key == "quickstart_checks":
        text = (ROOT / "QUICKSTART.md").read_text(encoding="utf-8")
        return len(re.findall(r"^\s*- \[ \]", text, flags=re.M))
    if key == "approval_nodes":
        return len(load_json(ROOT / "schemas/contract-enums.json").get("approvalNodes", []))
    raise KeyError(f"未定义的文档数字口径：{key}")


DOC_NUMBER_CLAIMS: list[DocNumberClaim] = [
    DocNumberClaim("README.md", re.compile(r"expected\.json\s+#\s*(\d+) 个反例"), "fixtures_invalid", "conformance/expected.json", "反例条数"),
    DocNumberClaim("README.md", re.compile(r"(\d+) 个正例 \+ (\d+) 个反例"), "fixtures_valid", "conformance/fixtures/valid", "正例与反例条数", "fixtures_invalid"),
    DocNumberClaim("README.md", re.compile(r"\*\*(\d+) = `expected\.json` 的登记条目数\*\*"), "fixtures_invalid", "conformance/expected.json", "反例登记条目数"),
    DocNumberClaim("README.md", re.compile(r"(\d+) 条不变量（`schemas/invariants\.yaml`）"), "invariants", "schemas/invariants.yaml", "不变量条数"),
    DocNumberClaim("README.md", re.compile(r"规范正文（(\d+) 篇 \+ RFC）"), "docs_pages", "docs/*.md", "规范正文档数"),
    DocNumberClaim("conformance/README.md", re.compile(r"expected\.json` \| (\d+) 个反例"), "fixtures_invalid", "conformance/expected.json", "反例条数"),
    DocNumberClaim("GLOSSARY.md", re.compile(r"(\d+) 个必须人批的时刻"), "approval_nodes", "schemas/contract-enums.json:approvalNodes", "审批节点个数"),
    DocNumberClaim("QUICKSTART.md", re.compile(r"^## 7\. (\d+) 项自查", re.M), "quickstart_checks", "QUICKSTART.md §7 勾选项", "交付前自查项数"),
    DocNumberClaim("README.md", re.compile(r"^\s*(\d+) 类机读护栏（V1–V(\d+)", re.M), "guards", "conformance/guard-registry.json", "护栏条数与末位编号", "guards"),
    DocNumberClaim("README.md", re.compile(r"有（(\d+) 份契约 schema"), "contracts", "schemas/versions.json:contracts", "契约份数"),
]


def check_guard_registry(reg: Registry, rep: Report) -> None:
    """V17：护栏编号在「注册表 / 实现 / 文档表格 / 范围声明」四处必须同一口径。

    起因很具体：正文 §6 写 15 类（V1–V15），目录导览与 conformance/README 写 V1–V14，
    而 checks.py 里根本没有 V15 的实现。三套口径同时存在时，"到底有几条护栏"这个问题
    连维护者自己都要数一遍。这类漂移不可能靠自觉维持，只能靠逐值比对。
    """
    try:
        data = load_json(GUARD_REGISTRY)
    except (OSError, ValueError) as exc:
        rep.fail("V17", f"护栏编号注册表不可读：{exc}")
        return

    guards = data.get("guards") or []
    reserved = [entry["id"] for entry in data.get("reserved") or []]
    ids = [entry.get("id") for entry in guards]
    expected = [f"V{i}" for i in range(1, len(ids) + 1)]
    rep.check("V17", ids == expected, f"护栏编号必须从 V1 连续编号到 V{len(ids)}，实为 {ids}")

    for entry in guards:
        for path in entry.get("impl") or []:
            rep.check("V17", (ROOT / path).is_file(), f"{entry.get('id')} 声明的实现文件不存在：{path}")
        for path in entry.get("data") or []:
            rep.check("V17", (ROOT / path).is_file(), f"{entry.get('id')} 声明的数据文件不存在：{path}")

    # 实现侧产出的错误码不得超出注册表
    checks_text = (ROOT / "conformance/checks.py").read_text(encoding="utf-8")
    emitted = set(re.findall(r'"(V[0-9]+)"', checks_text))
    stray = sorted(emitted - set(ids) - set(reserved))
    rep.check("V17", not stray, f"conformance/checks.py 产出了注册表未登记的编号：{stray}")

    adapter_entry = next((entry for entry in guards if entry.get("id") == "V15"), None)
    if adapter_entry is not None:
        adapter_text = (ROOT / "conformance/adapter/run_adapter.py").read_text(encoding="utf-8")
        subcodes = sorted(set(re.findall(r'"(A[0-9]+)"', adapter_text)), key=lambda c: int(c[1:]))
        declared = sorted(adapter_entry.get("subcodes") or [], key=lambda c: int(c[1:]))
        rep.check("V17", subcodes == declared, f"V15 的子码在实现与注册表不一致：实现 {subcodes}，注册表 {declared}")

    # 文档表格里的编号行必须与注册表逐值一致
    for doc in GUARD_DOCS:
        text = (ROOT / doc).read_text(encoding="utf-8")
        rows = [m for m in re.findall(r"^\|\s*(V[0-9]+)\s*\|", text, flags=re.M)]
        rep.check("V17", rows == ids, f"{doc} 的护栏编号表与注册表不一致：文档 {rows}，注册表 {ids}")

    # 所有「V1–Vn」范围声明必须落在最后一号上
    last = ids[-1] if ids else "V0"
    for path in sorted(ROOT.rglob("*.md")):
        if any(part in {".git", "node_modules", ".venv"} for part in path.parts):
            continue
        name = rel(path)
        if name in {"CHANGELOG.md"} or name.startswith("reviews/"):
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for claimed in set(re.findall(r"V1\s*[–\-—~]\s*V([0-9]+)", line)):
                # 同一行里另写了末号（如「V1–V14 与 V16–V17」）时不算区间声明错位
                ok = f"V{claimed}" == last or last in line
                rep.check("V17", ok, f"{name}:{lineno} 声称护栏区间到 V{claimed}，注册表最后一号是 {last}")


# ---------------------------------------------------------------- 不变量


def invariants(reg: Registry, facts: Facts) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    enums = reg.enums
    transitions = enums["transitions"]
    terminals = set(enums["terminalStatuses"])

    # INV-01 任务单必填字段非空
    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        if not str(sheet.get("objective") or "").strip():
            out.append(("INV-01", f"{tid} 缺 objective"))
        if not sheet.get("successCriteria"):
            out.append(("INV-01", f"{tid} 的 successCriteria 为空"))
        scope_files = (sheet.get("scope") or {}).get("files") or []
        if not scope_files and not sheet.get("exclusions"):
            out.append(("INV-01", f"{tid} 既无 scope.files 也无 exclusions"))

    for index in facts.indexes:
        for task in index.get("tasks", []):
            tid = task.get("taskId", "<无 taskId>")
            status = task.get("status")
            history = task.get("history") or []

            # INV-02 状态词汇统一
            if status not in transitions:
                out.append(("INV-02", f"{tid} 的状态 {status} 不在 contract-enums.transitions 中"))

            # INV-03 history 起点与末条一致
            if history:
                if history[0].get("from") != "backlog":
                    out.append(("INV-03", f"{tid} 的首条迁移 from={history[0].get('from')}，应为 backlog"))
                if history[-1].get("to") != status:
                    out.append(("INV-03", f"{tid} 末条迁移 to={history[-1].get('to')} 与状态 {status} 不一致"))

            # INV-04 终态闭合
            verdict = task.get("verdict")
            if status in terminals:
                if status in {"completed", "rejected"}:
                    if not isinstance(verdict, dict):
                        out.append(("INV-04", f"{tid} 处于 {status} 但缺 verdict"))
                    elif status == "completed" and verdict.get("result") not in {"passed", "conditional-pass"}:
                        out.append(("INV-04", f"{tid} 状态 completed 但结论为 {verdict.get('result')}"))
                    elif status == "rejected" and verdict.get("result") != "rejected":
                        out.append(("INV-04", f"{tid} 状态 rejected 但结论为 {verdict.get('result')}"))

            # INV-04b 历史长度即迁移数，不为空
            if status != "backlog" and not history:
                out.append(("INV-03", f"{tid} 处于 {status} 但无迁移历史"))

            # INV-05 迁移合法 / INV-06 时间单调
            last_at = ""
            for entry in history:
                src, dst = entry.get("from"), entry.get("to")
                if src != dst and dst not in transitions.get(src, []):
                    out.append(("INV-05", f"{tid} 非法迁移 {src} -> {dst}"))
                at = str(entry.get("at") or "")
                if last_at and _is_backwards(last_at, at):
                    out.append(("INV-06", f"{tid} 历史时间倒退：{last_at} -> {at}"))
                last_at = at

            # INV-06b 领取不得晚于租约到期
            claimed, deadline = task.get("claimedAt"), task.get("deadline")
            if claimed and deadline and _is_backwards(str(deadline), str(claimed)):
                out.append(("INV-06", f"{tid} 领取时间 {claimed} 晚于租约到期 {deadline}"))

            # INV-07 裸中断
            if status == "input-required":
                if not str(task.get("waitingOn") or "").strip():
                    out.append(("INV-07", f"{tid} 处于 input-required 但缺 waitingOn"))
                if not str(task.get("triggerReason") or "").strip():
                    out.append(("INV-07", f"{tid} 处于 input-required 但缺 triggerReason"))

            # INV-08 死信隔离
            if task.get("deadLetter"):
                if status not in terminals:
                    out.append(("INV-08", f"{tid} 已标记死信但状态 {status} 不是终态"))
                if not str(task.get("deadLetterReason") or "").strip():
                    out.append(("INV-08", f"{tid} 已标记死信但缺 deadLetterReason"))
            elif task.get("deadLetterReason"):
                out.append(("INV-08", f"{tid} 有 deadLetterReason 但 deadLetter 未置真"))

        # INV-09 依赖无环
        graph = {t.get("taskId"): list(t.get("dependsOn") or []) for t in index.get("tasks", [])}
        for tid in graph:
            if _reaches(graph, tid, tid):
                out.append(("INV-09", f"{tid} 的 dependsOn 成环"))

        # INV-10 归档只收终态且无运行态字段；tasks[] 与 archivedTasks[] 不相交
        runtime_keys = {"agent", "verdict", "history", "waitingOn", "triggerReason", "claimedAt", "deadline", "deadLetter", "deadLetterReason", "riskClass", "dependencyResolutions", "timing"}
        for entry in index.get("archivedTasks", []):
            tid = entry.get("taskId", "<无 taskId>")
            if entry.get("status") not in terminals:
                out.append(("INV-10", f"{tid} 以非终态 {entry.get('status')} 归档"))
            extra = sorted(runtime_keys & set(entry))
            if extra:
                out.append(("INV-10", f"{tid} 归档残留运行态字段：{extra}"))
        active_ids = {t.get("taskId") for t in index.get("tasks", [])}
        archived_ids = {e.get("taskId") for e in index.get("archivedTasks", [])}
        overlap = active_ids & archived_ids
        if overlap:
            out.append(("INV-10", f"tasks[] 与 archivedTasks[] 的 taskId 重叠（同一任务既在途又归档）：{sorted(overlap)}"))

    # INV-11 回执与任务单/索引三方一致
    index_by_task: dict[str, dict[str, Any]] = {}
    for index in facts.indexes:
        for task in index.get("tasks", []):
            index_by_task[task.get("taskId")] = task
    for receipt in facts.receipts:
        tid = receipt.get("taskId")
        sheet = next((s for s in facts.sheets if s.get("taskId") == tid), None)
        if sheet is not None:
            for key in ("contextId", "type"):
                if sheet.get(key) != receipt.get(key):
                    out.append(("INV-11", f"{tid} 的 {key} 在任务单与回执不一致：{sheet.get(key)} != {receipt.get(key)}"))
            if _norm_baseline(sheet.get("baselineRef")) != _norm_baseline(receipt.get("baselineRef")):
                out.append(("INV-11", f"{tid} 的 baselineRef 在任务单与回执不一致"))
        record = index_by_task.get(tid)
        if record is not None:
            if record.get("status") != receipt.get("finalStatus") and record.get("status") not in terminals:
                out.append(("INV-11", f"{tid} 索引状态 {record.get('status')} 与回执 finalStatus {receipt.get('finalStatus')} 不一致"))
            if record.get("contextId") and record.get("contextId") != receipt.get("contextId"):
                out.append(("INV-11", f"{tid} 的 contextId 在索引与回执不一致"))

        # INV-12 证据无占位
        for gate in receipt.get("gateResults", []):
            command = str(gate.get("command") or "")
            if not command.strip() or "<" in command or "todo" in command.lower() or "待" in command:
                out.append(("INV-12", f"{tid} 的门禁证据是占位：{command!r}"))

        # INV-13 结论与范围一致
        if receipt.get("reviewVerdict") == "passed":
            if receipt.get("scopeCheck") != "in-scope":
                out.append(("INV-13", f"{tid} 结论 passed 但 scopeCheck={receipt.get('scopeCheck')}"))
            if receipt.get("parallelArtifactsExcluded") is not True:
                out.append(("INV-13", f"{tid} 结论 passed 但未声明并行产物已排除"))
            if receipt.get("noOutscopeRefactor") is not True:
                out.append(("INV-13", f"{tid} 结论 passed 但未声明无相邻重构"))

        # INV-14 终态必有原因
        terminal = receipt.get("finalStatus")
        if terminal in {"failed", "rejected"} and not receipt.get("failureReasonCode"):
            out.append(("INV-14", f"{tid} 终态 {terminal} 但缺 failureReasonCode"))
        if terminal == "canceled" and not str(receipt.get("cancellationReason") or "").strip():
            out.append(("INV-14", f"{tid} 终态 canceled 但缺 cancellationReason"))

    # INV-15 / INV-16 日志 → 投影
    for pointer, events in facts.journals:
        seqs = [e.get("eventSeq") for e in events]
        if len(set(seqs)) != len(seqs):
            out.append(("INV-16", f"{pointer} 的 eventSeq 重复"))
        ids = [e.get("eventId") for e in events]
        if len(set(ids)) != len(ids):
            out.append(("INV-16", f"{pointer} 的 eventId 重复"))
        keys = [e.get("idempotencyKey") for e in events]
        if len(set(keys)) != len(keys):
            out.append(("INV-16", f"{pointer} 的 idempotencyKey 重复"))
        if [s for s in seqs if isinstance(s, int)] != sorted(s for s in seqs if isinstance(s, int)):
            out.append(("INV-16", f"{pointer} 的事件未按 eventSeq 单调递增"))
        if any(not isinstance(s, int) for s in seqs):
            out.append(("INV-16", f"{pointer} 含非整数 eventSeq"))
        for index in facts.indexes:
            projection = index.get("projection")
            if not isinstance(projection, dict):
                continue
            if projection.get("journalPointer") != pointer:
                continue
            last = max([s for s in seqs if isinstance(s, int)], default=0)
            if projection.get("lastEventSeq") != last:
                out.append(("INV-15", f"索引 lastEventSeq={projection.get('lastEventSeq')} 与日志末条 {last} 不一致"))
            try:
                rebuilt = state_projection.normalize(state_projection.project(events, pointer))
            except state_projection.ProjectionError as exc:
                out.append(("INV-15", f"{pointer} 无法投影：{exc}"))
                continue
            # 只比**投影面**（projection 块 + tasks + archivedTasks）：索引里的说明性扩展
            # （归档说明侧车、索引备注等）不是状态面，判据不管它们。整份索引逐字节比较会
            # 把「仓库多写了一个说明字段」报成「索引被手改」，那是误报。
            if state_projection.projection_face(state_projection.normalize(index)) != state_projection.projection_face(rebuilt):
                out.append(("INV-15", "索引与日志重新投影结果不一致（索引被手改或投影器漂移）"))

    # 升级/审批/交付包的跨字段一致性（归入 INV-07 家族：中断必须可决断）
    for escalation in facts.escalations:
        tid = escalation.get("taskId")
        if len(escalation.get("options") or []) < 2:
            out.append(("INV-07", f"{tid} 的升级消息少于两个可选方案"))
        if not str(escalation.get("waitingOn") or "").strip():
            out.append(("INV-07", f"{tid} 的升级消息缺 waitingOn"))
    for approval in facts.approvals:
        if approval.get("decision") == "approved-with-conditions" and not approval.get("conditions"):
            out.append(("INV-14", f"{approval.get('approvalId')} 附条件通过但未写条件"))
        if approval.get("node") == "sensitive-action" and not approval.get("scope"):
            out.append(("INV-14", f"{approval.get('approvalId')} 敏感动作审批缺生效范围"))

    # INV-17 风险分级可判定
    risk_classes = set(enums.get("riskClasses", []))
    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        risk = sheet.get("riskClass") or "R1"
        if risk not in risk_classes:
            out.append(("INV-17", f"{tid} 的 riskClass={risk} 不在 contract-enums.riskClasses 中"))
            continue
        if risk == "R2" and not str(sheet.get("riskRationale") or "").strip():
            out.append(("INV-17", f"{tid} 为 R2 但缺 riskRationale"))
        profile = sheet.get("gateProfile")
        if profile is not None and not str(profile).strip():
            out.append(("INV-17", f"{tid} 的 gateProfile 为空字符串"))

    # INV-18 取代关系必须双向闭合
    sheets_by_id = {s.get("taskId"): s for s in facts.sheets}
    index_status: dict[str, str] = {}
    for index in facts.indexes:
        for task in index.get("tasks", []):
            index_status[task.get("taskId")] = task.get("status")
        for task in index.get("archivedTasks", []):
            index_status[task.get("taskId")] = task.get("status")
    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        for older in sheet.get("supersedes") or []:
            target = sheets_by_id.get(older)
            if target is None:
                out.append(("INV-18", f"{tid} 声明取代 {older}，但该任务单不在同一事实集中"))
                continue
            if target.get("supersededBy") != tid:
                out.append(("INV-18", f"{tid} 取代 {older}，但 {older}.supersededBy={target.get('supersededBy')}"))
            status = index_status.get(older)
            if status is not None and status not in terminals:
                out.append(("INV-18", f"{tid} 取代 {older}，但后者状态 {status} 不是终态"))

    # INV-19 上游被取代时依赖必须转接
    for index in facts.indexes:
        by_id = {t.get("taskId"): t for t in index.get("tasks", [])}
        for task in index.get("tasks", []):
            tid = task.get("taskId", "<无 taskId>")
            resolutions = task.get("dependencyResolutions") or []
            resolved_by_upstream = {r.get("upstreamTaskId"): r for r in resolutions if isinstance(r, dict)}
            for dep in task.get("dependsOn") or []:
                upstream = by_id.get(dep)
                if upstream is None:
                    continue
                if upstream.get("status") not in {"failed", "canceled", "rejected"}:
                    continue
                dep_sheet = sheets_by_id.get(dep) or {}
                successor = dep_sheet.get("supersededBy")
                if successor:
                    record = resolved_by_upstream.get(dep)
                    if not record:
                        out.append(("INV-19", f"{tid} 依赖 {dep}，后者已被 {successor} 取代，但缺 dependencyResolutions"))
                    elif record.get("basis") != "superseded" or record.get("resolvedTo") != successor:
                        out.append(("INV-19", f"{tid} 对 {dep} 的转接应为 superseded->{successor}，实为 {record.get('basis')}->{record.get('resolvedTo')}"))

    # INV-20 周期时间单调且分段非负
    for index in facts.indexes:
        for task in index.get("tasks", []):
            tid = task.get("taskId", "<无 taskId>")
            timing = task.get("timing")
            if not isinstance(timing, dict):
                continue
            points = [
                ("queuedAt", timing.get("queuedAt")),
                ("dispatchedAt", timing.get("dispatchedAt")),
                ("firstProgressAt", timing.get("firstProgressAt")),
                ("receiptAt", timing.get("receiptAt")),
                ("verifiedAt", timing.get("verifiedAt")),
                ("mergedAt", timing.get("mergedAt")),
            ]
            previous_name, previous_value = None, None
            for name, value in points:
                if value in (None, ""):
                    continue
                if _parse_dt(str(value)) is None:
                    out.append(("INV-20", f"{tid} 的 timing.{name} 不是合法 ISO 8601：{value}"))
                    continue
                if previous_value is not None and _is_backwards(str(previous_value), str(value)):
                    out.append(("INV-20", f"{tid} 的 timing 时间倒退：{previous_name}={previous_value} -> {name}={value}"))
                previous_name, previous_value = name, value
            durations = timing.get("stageDurationsMs") or {}
            if not isinstance(durations, dict):
                out.append(("INV-20", f"{tid} 的 timing.stageDurationsMs 必须是对象"))
            else:
                for stage, ms in durations.items():
                    if not isinstance(ms, int) or ms < 0:
                        out.append(("INV-20", f"{tid} 的 timing.stageDurationsMs.{stage} 必须为非负整数，实为 {ms!r}"))
            total = timing.get("totalMs")
            if total is not None and (not isinstance(total, int) or total < 0):
                out.append(("INV-20", f"{tid} 的 timing.totalMs 必须为非负整数，实为 {total!r}"))

    # INV-21 执行器会话心跳与租约自洽
    for session in facts.sessions:
        sid = session.get("sessionId", "<无 sessionId>")
        status = session.get("status")
        started, heartbeat, lease = session.get("startedAt"), session.get("heartbeatAt"), session.get("leaseExpiresAt")
        if started and heartbeat and _is_backwards(str(started), str(heartbeat)):
            out.append(("INV-21", f"{sid} 的心跳 {heartbeat} 早于会话开始 {started}"))
        if heartbeat and lease and _is_backwards(str(heartbeat), str(lease)):
            out.append(("INV-21", f"{sid} 的心跳 {heartbeat} 已超过租约到期 {lease}"))
        if status in {"completed", "failed", "lost", "canceled"} and not session.get("terminalAt"):
            out.append(("INV-21", f"{sid} 处于终态 {status} 但缺 terminalAt"))
        terminal = session.get("terminalAt")
        if terminal and heartbeat and _is_backwards(str(terminal), str(heartbeat)):
            out.append(("INV-21", f"{sid} 的 terminalAt {terminal} 早于最后心跳 {heartbeat}"))

    # INV-22 交付门禁不可绕过 / INV-23 远端保护缺失时降级不真空
    for card in facts.agent_cards:
        cid = card.get("agentId", "<无 agentId>")
        assurance = card.get("gateAssurance")
        if not isinstance(assurance, dict):
            continue
        if assurance.get("bypassProhibited") is not True:
            out.append(("INV-22", f"{cid} 的 gateAssurance.bypassProhibited 必须为真，不得声明可绕过门禁"))
        protection = assurance.get("remoteProtection")
        if isinstance(protection, dict):
            remote_status = protection.get("status")
            if remote_status in {"unavailable", "unknown"}:
                fallback = protection.get("localFallback") or []
                if not isinstance(fallback, list) or not fallback:
                    out.append(("INV-23", f"{cid} 远端保护状态 {remote_status} 但 localFallback 为空，集成分支处于无防护真空"))

    # INV-24 scope 原地追加只增不减且留痕
    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        scope = sheet.get("scope") if isinstance(sheet.get("scope"), dict) else {}
        amendments = scope.get("amendments") or []
        known = set(scope.get("files") or [])
        previous_at = sheet.get("createdAt")
        for seq, amendment in enumerate(amendments, 1):
            if not isinstance(amendment, dict):
                out.append(("INV-24", f"{tid} 的第 {seq} 条 scope.amendments 必须是对象"))
                continue
            if not str(amendment.get("reason") or "").strip():
                out.append(("INV-24", f"{tid} 的第 {seq} 条 scope 追加缺 reason：无理由的扩范围无法复核"))
            if not str(amendment.get("by") or "").strip():
                out.append(("INV-24", f"{tid} 的第 {seq} 条 scope 追加缺 by"))
            added = amendment.get("addedFiles") or []
            if not isinstance(added, list) or not added:
                out.append(("INV-24", f"{tid} 的第 {seq} 条 scope 追加没有新增条目（只增不减：删除或改写请走重签发）"))
            at = amendment.get("at")
            if not at:
                out.append(("INV-24", f"{tid} 的第 {seq} 条 scope 追加缺 at"))
            elif _parse_dt(str(at)) is None:
                out.append(("INV-24", f"{tid} 的第 {seq} 条 scope 追加的 at 不是合法 ISO 8601：{at}"))
            elif previous_at and _is_backwards(str(previous_at), str(at)):
                out.append(("INV-24", f"{tid} 的第 {seq} 条 scope 追加时间 {at} 早于前序时点 {previous_at}"))
            if at:
                previous_at = at
            for path in added if isinstance(added, list) else []:
                if path in known:
                    out.append(("INV-24", f"{tid} 追加的 {path} 已在范围内重复出现"))
                known.add(path)

    # INV-25 重签发必须声明范围关系
    deltas = set(enums.get("scopeDeltas", []))
    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        supersedes = sheet.get("supersedes") or []
        delta = sheet.get("supersedeScope")
        if supersedes:
            if delta is None:
                out.append(("INV-25", f"{tid} 是重签发单（被取代：{supersedes}）但未声明 supersedeScope 相对范围关系"))
            elif delta not in deltas:
                out.append(("INV-25", f"{tid} 的 supersedeScope={delta} 不在 contract-enums.scopeDeltas 中"))
            elif delta in {"narrowed", "disjoint"} and not str(sheet.get("supersedeScopeRationale") or "").strip():
                out.append(("INV-25", f"{tid} 把范围改为 {delta} 但未写 supersedeScopeRationale：被剔除的部分去了哪里必须可追"))
        elif delta is not None:
            out.append(("INV-25", f"{tid} 声明了 supersedeScope={delta} 却没有任何 supersedes，关系无对端"))

    # INV-26 scope 匹配语义与条目形式一致
    matches = set(enums.get("scopeMatches", []))
    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        scope = sheet.get("scope") if isinstance(sheet.get("scope"), dict) else {}
        match = scope.get("match") or "prefix"
        if match not in matches:
            out.append(("INV-26", f"{tid} 的 scope.match={match} 不在 contract-enums.scopeMatches 中"))
            continue
        entries = list(scope.get("files") or [])
        for amendment in scope.get("amendments") or []:
            if isinstance(amendment, dict):
                entries.extend(amendment.get("addedFiles") or [])
        if match != "glob":
            wild = [p for p in entries if "*" in str(p)]
            if wild:
                out.append(("INV-26", f"{tid} 的 scope.match={match} 却含通配符条目 {wild}：语义与写法不一致"))

    # INV-27 验收与驳回事件必须携带机读结论（自 verdictRequiredSince 起；此前是历史债务）
    verdicts = set(enums.get("reviewVerdicts", []))
    verdict_since = _parse_dt(str(enums.get("verdictRequiredSince") or ""))
    for origin, events in facts.journals:
        for event in events:
            if not isinstance(event, dict) or event.get("type") not in {"verified", "rejected"}:
                continue
            eid = event.get("eventId") or event.get("idempotencyKey") or "<无 eventId>"
            at = _parse_dt(str(event.get("at") or ""))
            if verdict_since is not None and at is not None:
                try:
                    if at < verdict_since:
                        continue  # 历史事件：契约切换前不追溯
                except TypeError:  # 混用 tz-aware / naive
                    if _strip_tz(at) < _strip_tz(verdict_since):
                        continue
            payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
            verdict = payload.get("verdict")
            if not isinstance(verdict, dict):
                out.append(
                    (
                        "INV-27",
                        f"{origin} 的 {eid}（{event.get('type')}）缺 payload.verdict："
                        f"{enums.get('verdictRequiredSince')} 之后的验收结论必须落在事件上",
                    )
                )
                continue
            if verdict.get("result") not in verdicts:
                out.append(("INV-27", f"{origin} 的 {eid} 的 verdict.result={verdict.get('result')} 不在 reviewVerdicts 中"))
            if event.get("type") == "rejected" and not str(verdict.get("failureReasonCode") or "").strip():
                out.append(("INV-27", f"{origin} 的 {eid} 是驳回事件但缺 verdict.failureReasonCode"))

    # INV-28 索引声明的修订次数必须等于任务单追加条数
    for index in facts.indexes:
        for task in index.get("tasks", []):
            if "scopeAmendmentCount" not in task:
                continue
            tid = task.get("taskId", "<无 taskId>")
            sheet = sheets_by_id.get(tid)
            if sheet is None:
                continue
            scope = sheet.get("scope") if isinstance(sheet.get("scope"), dict) else {}
            actual = len(scope.get("amendments") or [])
            if task.get("scopeAmendmentCount") != actual:
                out.append(("INV-28", f"{tid} 索引 scopeAmendmentCount={task.get('scopeAmendmentCount')} 与任务单追加 {actual} 条不一致"))

    # INV-29 交付终审必须由人签；一人开发可自签，但必须显式降级并带可判的补偿控制
    #
    # 这一条是 INV-22（门禁不可绕过）在「人」这一维的对偶：门禁拦住 Agent 自称完成，
    # 这条拦住「人的签名被 Agent 代劳」。
    #
    # 为什么允许自签：一人开发没有第二个主体。若一律禁止自签，R2 交付就永远收不了尾——
    # **约束一旦不可满足，执行者的选择不是更严，而是把闸门关掉**。所以这里不追求「人人有
    # 独立复核」，而是把独立性做成三件事：显式声明、可判的补偿控制、事后看得见的降级。
    #   independent —— 默认。签发人不是结论出具方。声明了却实际自签 = 谎报，直接失败。
    #   self        —— 自签。必须带 soloAttestation：冷却期不短于下限、签后重跑、R2 还要回滚方案。
    # 自签不是「通过」，它的保证等级更低；下游按 reviewIndependence 打折，而不是靠猜。
    receipts_by_task: dict[str, dict[str, Any]] = {}
    for receipt in facts.receipts:
        receipts_by_task.setdefault(receipt.get("taskId"), receipt)
    risk_by_task: dict[str, str] = {}
    for sheet in facts.sheets:
        risk_by_task[sheet.get("taskId")] = sheet.get("riskClass") or "R1"
    verifiers: dict[str, set[str]] = {}
    last_verdict_at: dict[str, Any] = {}
    for _origin, events in facts.journals:
        for event in events:
            if not isinstance(event, dict):
                continue
            if event.get("type") not in {"verified", "rejected"}:
                continue
            tid = event.get("taskId")
            by = str(event.get("by") or "").strip()
            if by:
                verifiers.setdefault(tid, set()).add(by)
            at = _parse_dt(str(event.get("at") or ""))
            if at is not None and (tid not in last_verdict_at or at > last_verdict_at[tid]):
                last_verdict_at[tid] = at

    independence_modes = list(enums.get("reviewIndependence") or [])
    solo_floor = enums.get("soloReviewFloor") or {}

    for approval in facts.approvals:
        if approval.get("node") != "final-review":
            continue
        aid = approval.get("approvalId")
        if approval.get("approverKind") != "human":
            out.append(
                (
                    "INV-29",
                    f"{aid} 的 approverKind={approval.get('approverKind')!r}："
                    "终审必须由人签发，Agent 不得代签",
                )
            )
        if approval.get("decision") == "approved-with-conditions" and not approval.get("validUntil"):
            out.append(("INV-29", f"{aid} 附条件通过但缺 validUntil：条件必须带到期时点，否则等于永久放行"))

        tid = approval.get("taskId")
        signer = str(approval.get("approvedBy") or "").strip()
        mode = str(approval.get("reviewIndependence") or "independent").strip()
        if independence_modes and mode not in independence_modes:
            out.append(("INV-29", f"{aid} 的 reviewIndependence={mode!r} 不在 reviewIndependence 词表中：独立性必须可判"))
            continue
        self_signed = bool(signer) and signer in verifiers.get(tid, set())
        if self_signed and mode != "self":
            out.append(
                (
                    "INV-29",
                    f"{aid} 由 {signer} 签发，而 {signer} 同时是该任务验收结论的出具方，"
                    "却声明 reviewIndependence=independent：这是把自签写成独立复核",
                )
            )
            continue
        if not self_signed:
            continue  # 独立的真人签发，本就不需要补偿控制

        # 自签路径：补偿控制必须齐、且不弱于风险档下限
        risk = risk_by_task.get(tid, "R1")
        floor = solo_floor.get(risk) or {}
        attestation = approval.get("soloAttestation")
        if not isinstance(attestation, dict):
            out.append(
                (
                    "INV-29",
                    f"{aid} 由结论出具方 {signer} 自签，但缺 soloAttestation："
                    "一人开发的终审必须带冷却期、签后重跑与回滚方案",
                )
            )
            continue
        declared = attestation.get("coolingOffHours")
        need = floor.get("coolingOffHours")
        if not isinstance(declared, (int, float)) or isinstance(declared, bool):
            out.append(("INV-29", f"{aid} 的 soloAttestation.coolingOffHours 缺失或不是数字：冷却期必须可计算"))
            declared = None
        elif isinstance(need, (int, float)) and declared < need:
            out.append(("INV-29", f"{aid} 声明冷却 {declared}h，低于 {risk} 的下限 {need}h：自签不得加速放行"))
        if floor.get("rerunAfterApproval") and attestation.get("rerunAfterApproval") is not True:
            out.append(("INV-29", f"{aid} 自签但未在签署后重跑门禁：自签的第一补偿控制就是「签完再跑一遍」"))
        if floor.get("rollbackPlanRequired") and not str(attestation.get("rollbackPlanRef") or "").strip():
            out.append(("INV-29", f"{aid} 为 {risk} 自签但缺 rollbackPlanRef：高风险自签必须写明怎么退回去"))
        approved_at = _parse_dt(str(approval.get("approvedAt") or ""))
        last_at = last_verdict_at.get(tid)
        if isinstance(declared, (int, float)) and approved_at is not None and last_at is not None:
            gap = (approved_at - last_at).total_seconds() / 3600.0
            if gap + 1e-9 < float(declared):
                out.append(
                    (
                        "INV-29",
                        f"{aid} 声明冷却 {declared}h，但结论事件到签署实际只隔 {gap:.1f}h："
                        "冷却期是「隔一段时间再看」，不是填一个数字",
                    )
                )

    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        if (sheet.get("riskClass") or "R1") != "R2":
            continue
        receipt = receipts_by_task.get(tid)
        if receipt is None or receipt.get("finalStatus") != "completed":
            continue
        finals = [a for a in facts.approvals if a.get("taskId") == tid and a.get("node") == "final-review"]
        if not finals:
            out.append(("INV-29", f"{tid} 为 R2 且已 completed，但没有任何 final-review 终审记录：高风险交付不得无终审放行"))
            continue
        if not any(a.get("decision") in {"approved", "approved-with-conditions"} for a in finals):
            out.append(("INV-29", f"{tid} 的 final-review 结论不足以放行 completed：{finals[0].get('decision')!r}"))

    # INV-30 R2 交付必须绑定可解析的模型身份
    #
    # 「谁改了什么、过了什么门禁」在 2.0 就能答；「这段产物是哪个模型生成的」答不了。
    # 多模型混用下这条链一断，事后只有两种结局：查不动，或查错人。
    identity_ids = {str(m.get("identityId") or "") for m in facts.model_identities}
    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        if (sheet.get("riskClass") or "R1") != "R2":
            continue
        receipt = receipts_by_task.get(tid)
        if receipt is None or receipt.get("finalStatus") != "completed":
            continue
        ref = str(receipt.get("modelIdentityRef") or "").strip()
        if not ref:
            out.append(("INV-30", f"{tid} 为 R2 且已 completed，但回执缺 modelIdentityRef：产物无法追溯到模型"))
        elif ref not in identity_ids:
            out.append(("INV-30", f"{tid} 的 modelIdentityRef={ref} 在同一事实集中解析不到 model-identity：引用悬空等于没有身份"))
    for card in facts.agent_cards:
        ref = str(card.get("modelIdentityRef") or "").strip()
        if ref and ref not in identity_ids:
            out.append(("INV-30", f"{card.get('agentId', '<无 agentId>')} 的 modelIdentityRef={ref} 解析不到 model-identity"))

    # INV-31 未消解分歧不得收尾
    #
    # 分歧有两种合法去处：被裁决（resolution.decision），或者这张单子别收尾。
    # 让它静默消失在 completed 里，是「多 Agent 并行」最典型的失真方式。
    for handover in facts.handovers:
        disputes = handover.get("disputes") or []
        if not disputes:
            continue
        resolution = handover.get("resolution")
        resolved = isinstance(resolution, dict) and bool(str(resolution.get("decision") or "").strip())
        if resolved:
            continue
        tid = handover.get("taskId")
        receipt = receipts_by_task.get(tid)
        completed = (receipt or {}).get("finalStatus") == "completed" or index_status.get(tid) == "completed"
        if completed:
            out.append(
                (
                    "INV-31",
                    f"{handover.get('reviewId', '<无 reviewId>')} 还有 {len(disputes)} 条未消解分歧，"
                    f"但 {tid} 已 completed：分歧必须先被裁决，再收尾",
                )
            )

    # INV-32 显式声明的门禁档不得低于风险档
    #
    # 历史别名（light / strict）在这里按 gateProfileAliases 读时映射后再比较：收紧词表时不带迁移窗口，
    # 等于把已经写下的历史单据一次性判死，而执行者不会因此更守规矩，只会去删记录或改档位。
    # 别名不是放行——映射后照样受下限约束，接入层另行计数告警，直到迁移完成。
    profile_order = list(enums.get("gateProfiles") or [])
    alias_map = dict(enums.get("gateProfileAliases") or {})
    floor = enums.get("gateProfileFloor") or {}
    for sheet in facts.sheets:
        tid = sheet.get("taskId", "<无 taskId>")
        profile = sheet.get("gateProfile")
        if profile in (None, ""):
            continue  # 缺省由适配层按 riskClass 推导，本仓不判
        if isinstance(profile, str) and profile in alias_map:
            profile = alias_map[profile]
        if profile not in profile_order:
            out.append(("INV-32", f"{tid} 的 gateProfile={profile!r} 不在 contract-enums.gateProfiles 中：档名必须可判"))
            continue
        risk = sheet.get("riskClass") or "R1"
        need = floor.get(risk)
        if need is None:
            out.append(("INV-32", f"{tid} 的 riskClass={risk} 在 gateProfileFloor 中无对应档位"))
            continue
        if profile_order.index(profile) < profile_order.index(need):
            out.append(("INV-32", f"{tid} 为 {risk}，门禁档下限是 {need}，但显式声明为 {profile}：低风险不等于免检"))

    return out


def _norm_baseline(value: Any) -> Any:
    return None if value in (None, "", "null") else value


def _parse_dt(value: str):
    """解析 ISO 8601；带 Z 的按 UTC。解析不了返回 None（交由字符串比较兜底）。"""
    from datetime import datetime

    text = value.strip().replace("Z", "+00:00", 1) if value.strip().endswith("Z") else value.strip()
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _strip_tz(value):
    """把时间统一成 naive UTC，用于跨时区比较（历史日志里既有 +08:00 也有 Z）。"""

    if getattr(value, "tzinfo", None) is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _is_backwards(earlier: str, later: str) -> bool:
    """判断 later 早于 earlier（时间倒退）。两者都能解析时按真实时刻比，否则按字符串比。"""
    a, b = _parse_dt(earlier), _parse_dt(later)
    if a is not None and b is not None:
        try:
            return b < a
        except TypeError:  # 一个带时区一个不带，退回字符串比较
            return later < earlier
    return later < earlier


def _reaches(graph: dict[str, list[str]], start: str, target: str) -> bool:
    stack = list(graph.get(start, []))
    seen = set()
    while stack:
        node = stack.pop()
        if node == target:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph.get(node, []))
    return False


CheckFn = Callable[[Registry, Report], None]


def check_normative_docs(reg: Registry, rep: Report) -> None:
    """规范正文条款锚点：`conformance/normative-anchors.json` 里每条短语都必须出现在对应文档。

    为什么需要它：schema 哈希只锁机读契约，`docs/` 正文不在哈希集合内，条款被改写、
    适配层仍在按旧口径实现时，CI 全绿却两套口径。本检查把「条款存在」变成可执行断言；
    真要删改条款，必须连锚点清单一起改，改动就出现在 diff 里，评审看得见。
    """
    manifest_path = ROOT / "conformance" / "normative-anchors.json"
    try:
        manifest = load_json(manifest_path)
    except (OSError, ValueError) as exc:  # 清单缺失或坏 JSON 都应报失败，不静默跳过
        rep.fail("V7", f"规范条款锚点清单不可读：{manifest_path}: {exc}")
        return
    anchors = manifest.get("anchors")
    if not isinstance(anchors, list) or not anchors:
        rep.fail("V7", "规范条款锚点清单为空：至少登记 §4.1 / §5.1 / receipt §3.1 三处")
        return
    for entry in anchors:
        if not isinstance(entry, dict):
            rep.fail("V7", "规范条款锚点条目必须是对象")
            continue
        rel_path = str(entry.get("file") or "")
        phrases = entry.get("anchors")
        section = str(entry.get("section") or "")
        if not rel_path or not isinstance(phrases, list) or not phrases:
            rep.fail("V7", f"条款锚点条目缺 file / anchors：{entry}")
            continue
        doc = ROOT / rel_path
        if not doc.is_file():
            rep.fail("V7", f"条款锚点指向的文档不存在：{rel_path}")
            continue
        text = doc.read_text(encoding="utf-8")
        for phrase in phrases:
            rep.check(
                "V7",
                str(phrase) in text,
                f"{rel_path} {section} 缺条款锚点「{phrase}」——若条款已改写，请同步更新 conformance/normative-anchors.json",
            )


# ---------------------------------------------------------------- 对外入口自洽（V18）

ENTRY_DOCS = ("AGENTS.md", "CONFORMANCE.md", "llms.txt", "llms-full.txt")
TRUTH_SOURCES = (
    "schemas/versions.json",
    "schemas/contract-enums.json",
    "schemas/invariants.yaml",
    "conformance/guard-registry.json",
)


def _rel_or_name(path: Path) -> str:
    """仓内路径用相对路径，仓外路径（如测试临时目录）退回文件名。

    `rel()` 在目标不在仓内时会抛 ValueError；报告里显示绝对路径既难读也泄露本机布局，
    所以这里只用文件名标注，判定逻辑完全不受影响。
    """
    try:
        return rel(path)
    except ValueError:
        return path.name


def check_entrypoints(reg: Registry, rep: Report) -> None:
    """V18：对外入口件与真相源不得脱钩。

    三件事分开验，因为它们的失效方式不同：

    1. **生成物漂移**：`CONFORMANCE.md` / `llms.txt` / `llms-full.txt` 是从
       不变量目录、护栏注册表、反例登记表渲染出来的。手改它们不会报错，只会让
       「文档说 28 条、代码里 27 条」这种漂移重新长出来。这里直接重新渲染一遍比对字节。
    2. **条款没落地**：不变量目录里每条都必须有实现与反例，或显式降级为
       `documented-only` 并写明理由。缺实现又没降级就是「写了不算数」。
    3. **入口件撒谎**：`AGENTS.md` 是接入 Agent 唯一必读的入口，它引用的路径必须真实存在、
       它写的版本必须等于真相源、它给的命令必须在 CLI 里真的有。入口件写错，
       Agent 会把错的东西当真执行，并随接入扩散。
    """
    from . import gen_docs

    # 1. 生成物不漂移
    try:
        expected_files = gen_docs.targets()
    except Exception as exc:  # 生成器坏掉本身就要显式失败，不能静默跳过
        rep.fail("V18", f"生成器执行失败：{type(exc).__name__}: {exc}")
        return
    for path, content in expected_files.items():
        name = _rel_or_name(path)
        if not path.is_file():
            rep.fail("V18", f"生成物缺失：{name}（跑 python conformance/gen_docs.py）")
            continue
        actual = path.read_text(encoding="utf-8")
        rep.check(
            "V18",
            actual == content,
            f"{name} 与真相源渲染结果不一致——勿手改生成物，改完真相源后重跑 conformance/gen_docs.py",
        )

    # 2. 条款必须落地，或显式降级
    rows = gen_docs.invariant_rows()
    rep.check("V18", bool(rows), "不变量目录为空：schemas/invariants.yaml 未登记任何条款")
    for row in rows:
        if row["status"] == "MISSING":
            rep.fail(
                "V18",
                f"{row['id']} 有条款但未落地：实现 {len(row['emitters'])} 处、反例 {len(row['counterexamples'])} 条"
                "——补实现与反例，或在 invariants.yaml 标注 status: documented-only 并写明理由",
            )
            continue
        rep.check("V18", True, f"{row['id']} 状态 {row['status']}")
        if row["status"] == "ENFORCED":
            for key in row["counterexamples"]:
                rep.check("V18", (gen_docs.EXPECTED.parent.parent / "conformance/fixtures" / key).exists(), f"{row['id']} 登记的反例不存在：{key}")

    # 3. 护栏必须写明它拦不住什么
    for guard in (load_json(GUARD_REGISTRY).get("guards") or []):
        rep.check("V18", bool(str(guard.get("limit") or "").strip()), f"{guard.get('id')} 未写 limit：只说拦得住什么，等于夸大覆盖面")

    # 4. 入口件自洽
    agents = (ROOT / "AGENTS.md")
    if not agents.is_file():
        rep.fail("V18", "缺 AGENTS.md：接入 Agent 没有唯一入口，只能从 docs/ 正文里自己猜顺序")
        return
    text = agents.read_text(encoding="utf-8")
    framework = (reg.versions.get("framework") or {}).get("version") or ""
    rep.check("V18", framework and framework in text, f"AGENTS.md 未声明当前 framework 版本 {framework}")
    for path in TRUTH_SOURCES:
        rep.check("V18", (ROOT / path).is_file(), f"AGENTS.md 引用的真相源不存在：{path}")
        rep.check("V18", path in text, f"AGENTS.md 未在真相源优先级里列出 {path}")
    for path in ENTRY_DOCS:
        rep.check("V18", (ROOT / path).is_file(), f"对外入口件缺失：{path}")
        rep.check("V18", path in text, f"AGENTS.md 未指向 {path}")
    # 契约版本表（CONTRACTS.md §1）与 versions.json 必须一致：
    # 这张表是接入方判断「我在用哪个版本」的第一入口，写错等于把版本协商变成猜谜。
    contracts_doc = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    for name, entry in (reg.versions.get("contracts") or {}).items():
        path = str(entry.get("path") or "")
        version = str(entry.get("version") or "")
        match = re.search(rf"\|\s*`{re.escape(path)}`\s*\|\s*([0-9]+\.[0-9]+\.[0-9]+)\s*\|", contracts_doc)
        rep.check("V18", bool(match), f"CONTRACTS.md §1 未列出契约 {name}（{path}）")
        if match:
            rep.check("V18", match.group(1) == version, f"CONTRACTS.md §1 把 {name} 写成 {match.group(1)}，versions.json 是 {version}")

    # 入口件给的命令必须真的存在：命令行开关写在文档里、代码里没有，是最典型的「文档撒谎」
    run_py = (ROOT / "conformance/run.py").read_text(encoding="utf-8")
    adapter_py = (ROOT / "conformance/adapter/run_adapter.py").read_text(encoding="utf-8")
    for flag, source, name in (
        ("--changelog-gate", run_py, "conformance/run.py"),
        ("--report-json", run_py, "conformance/run.py"),
        ("--profile", run_py, "conformance/run.py"),
        ("--with-adapter", run_py, "conformance/run.py"),
        ("--level", adapter_py, "conformance/adapter/run_adapter.py"),
        ("--report-json", adapter_py, "conformance/adapter/run_adapter.py"),
        ("--report-junit", adapter_py, "conformance/adapter/run_adapter.py"),
    ):
        rep.check("V18", flag in text, f"AGENTS.md 未给出 {flag} 的用法")
        rep.check("V18", flag in source, f"AGENTS.md 提到 {flag}，但 {name} 没有这个开关（文档比代码超前）")


# ---------------------------------------------------------------- 合规台账自洽（V19）

COMPLIANCE_LEDGER = ROOT / "compliance/ledger.json"
COMPLIANCE_DASHBOARD = ROOT / "compliance/DASHBOARD.md"
COMPLIANCE_REGISTRY = ROOT / "compliance/registry.json"


def check_compliance_ledger(reg: Registry, rep: Report) -> None:
    """V19：跨项目台账与看板必须等于由收件箱重算的结果。

    这一条拦的是**最容易被相信的东西**：看板。它长得像事实，实际是派生视图。
    手改一行状态、补一个仓、改一个时间，都不会有任何东西报错，但之后所有决策都
    建立在那行字上。所以这里重算一遍，逐字段比对。

    刻意不判「必须全员绿」：台账记录的是真实状态，红/陈旧是合法状态（要修的是接入方，
    不是把台账改绿）。健康度由 `collect_reports.py --strict` 在周检里判，判定权留在 CI。
    """
    from . import ledger as ledger_mod

    if not COMPLIANCE_REGISTRY.is_file():
        rep.fail("V19", "缺 compliance/registry.json：回传没有准入清单，任何仓都能往榜里塞数据")
        return
    try:
        registry = ledger_mod.load_registry(COMPLIANCE_REGISTRY)
    except (OSError, ValueError) as exc:
        rep.fail("V19", f"接入仓清单不合法：{exc}")
        return

    if not COMPLIANCE_LEDGER.is_file():
        rep.fail("V19", "缺 compliance/ledger.json（跑 python conformance/collect_reports.py）")
        return
    if not COMPLIANCE_DASHBOARD.is_file():
        rep.fail("V19", "缺 compliance/DASHBOARD.md（跑 python conformance/collect_reports.py）")
        return

    try:
        committed = load_json(COMPLIANCE_LEDGER)
    except (OSError, ValueError) as exc:
        rep.fail("V19", f"台账不是合法 JSON：{exc}")
        return

    try:
        rebuilt = ledger_mod.recompute(
            as_of=committed.get("asOf"),
            max_age_hours=committed.get("maxAgeHours"),
            inbox=ledger_mod.INBOX_PATH,
        )
    except Exception as exc:  # 收集器坏掉要显式失败，不能静默放过
        rep.fail("V19", f"台账重算失败：{type(exc).__name__}: {exc}")
        return

    rep.check(
        "V19",
        ledger_mod.canonical(committed) == ledger_mod.canonical(rebuilt),
        "compliance/ledger.json 与收件箱重算结果不一致——勿手改台账，改完报告或清单后重跑 collect_reports.py",
    )

    actual_dashboard = COMPLIANCE_DASHBOARD.read_text(encoding="utf-8")
    rep.check(
        "V19",
        actual_dashboard == ledger_mod.render_dashboard(rebuilt),
        "compliance/DASHBOARD.md 与台账渲染结果不一致——看板是派生视图，手改即失真",
    )

    # 未登记回传必须清零：它可以出现在收件箱里被拒，但不能静默进榜。
    unknown = [row["repo"] for row in (rebuilt.get("repos") or []) if row.get("status") == "unknown"]
    rep.check("V19", not unknown, f"存在未登记回传：{unknown}——先登记到 compliance/registry.json，或删除对应报告")

    # 台账必须覆盖清单里的每一个仓（缺报也要有一行，否则「谁没报」这件事会消失）。
    listed = {str(e["repo"]).lower() for e in registry["entries"]}
    recorded = {str(row["repo"]).lower() for row in (rebuilt.get("repos") or [])}
    missing = sorted(listed - recorded)
    rep.check("V19", not missing, f"清单里的仓没有出现在台账里：{missing}——缺报也必须占一行")

    for row in rebuilt.get("repos") or []:
        rep.check("V19", True, f"{row['repo']} 状态 {row['status']}")


TIERS_FILE = ROOT / "conformance/tiers.json"


def check_tiers(reg: Registry, rep: Report) -> None:
    """V20：门禁分档必须完备，且与风险档下限同源。

    分档最典型的失效方式不是「分错」，而是「漏分」：新增一个检查阶段却没登记档位，
    它就会在某些人的本地跑、在 CI 里从不跑——而「CI 绿」仍然成立。所以这里不比意愿，
    只比集合：分档表的键必须与 `run.py` 真实运行的阶段逐项相等。

    另一件事是把「下限」钉在枚举真相源上：`gateProfileFloor` 决定 R2 最少要跑多严，
    它一旦被改成「R2: fast」，所有任务单都会合法地降档。这类改动必须同时改
    `contract-enums.json`（会进 CHANGELOG 与版本流程），而不是改个 JSON 就生效。
    """
    try:
        data = load_json(TIERS_FILE)
    except (OSError, ValueError) as exc:
        rep.fail("V20", f"分档表不可读：{exc}")
        return

    profiles = list(data.get("profiles") or [])
    declared = dict(data.get("stageTiers") or {})
    enum_profiles = list(reg.enums.get("gateProfiles") or [])
    rep.check("V20", profiles == enum_profiles, f"分档表词表 {profiles} 与 contract-enums.gateProfiles {enum_profiles} 不一致")

    stages = {label for label, _ in STATIC_CHECKS} | {"fixtures", "invariants", "changelog", "adapter"}
    unassigned = sorted(stages - set(declared))
    extra = sorted(set(declared) - stages)
    rep.check("V20", not unassigned, f"有阶段没有分档（会悄悄不跑）：{unassigned}")
    rep.check("V20", not extra, f"分档表登记了不存在的阶段：{extra}")
    unknown = sorted({tier for tier in declared.values() if tier not in profiles})
    rep.check("V20", not unknown, f"分档表出现未声明的档位：{unknown}")

    floor = dict(reg.enums.get("gateProfileFloor") or {})
    risks = list(reg.enums.get("riskClasses") or [])
    rep.check("V20", set(floor) == set(risks), f"gateProfileFloor 的键集必须等于 riskClasses：{sorted(floor)} vs {risks}")
    rep.check("V20", all(v in profiles for v in floor.values()), f"gateProfileFloor 含未声明的档位：{sorted(set(floor.values()) - set(profiles))}")
    ranked = [profiles.index(floor[r]) for r in risks if floor.get(r) in profiles]
    rep.check("V20", ranked == sorted(ranked), f"gateProfileFloor 必须随风险等级单调不降，实为 {[floor.get(r) for r in risks]}")

    for profile in profiles:
        limit = profiles.index(profile)
        covered = [tier for tier in declared.values() if tier in profiles and profiles.index(tier) <= limit]
        rep.check("V20", bool(covered), f"{profile} 档下没有任何阶段会运行：分档把这一档变成免检")


# ---------------------------------------------------------------- 接入指引同源（V22）

ONBOARDING_DOC = ROOT / "docs/agent-onboarding.md"
ONBOARDING_JSON = ROOT / "docs/agent-onboarding.json"
ONBOARDING_README = ROOT / "README.md"

# 槽位：尖括号内不含空白与斜杠，避免把路径、比较式或 HTML 误判成槽位
PLACEHOLDER_RE = re.compile(r"<([^<>\s/]{2,40})>")
# 手册步骤标题：### A1 · 取渲染器仓
STEP_HEADING_RE = re.compile(r"^###\s+([A-Z]\d+)\s+·", flags=re.M)
# 手册内嵌的清单骨架：```json 围栏（自包含手册的机器可读落点）
JSON_BLOCK_RE = re.compile(r"```json\s*\n(.*?)\n```", flags=re.S)
# 手册占位符表的一行：| `<接入仓根>` | 含义 | 谁来填 |
SLOT_ROW_RE = re.compile(r"^\|\s*`(<[^<>\s/]{2,40}>)`\s*\|", flags=re.M)
# 指引里给出的仓内路径：必须是真实存在的文件或目录
REPO_PATH_RE = re.compile(
    r"(?<![\w/.-])((?:docs|schemas|templates|examples|conformance|tools|compliance|adapters)/[A-Za-z0-9_./-]+)"
)
REPO_PATH_ROOTS = ("docs", "schemas", "templates", "examples", "conformance", "tools", "compliance", "adapters")


def _parse_version_range(raw: str) -> tuple[tuple[int, int, int], tuple[int, int, int], bool] | None:
    """把 `>=2.10.0 <3.0.0` 解析成 (下界, 上界, 上界是否含端点)；解析不了返回 None。

    只认逗号或空白分隔的比较式，版本号必须是三段数字——语义化版本之外的东西
    一律当作「解析不了」，而不是猜一个区间出来。
    """
    lower: tuple[int, int, int] | None = None
    upper: tuple[int, int, int] | None = None
    upper_inclusive = False
    for token in re.split(r"[,\s]+", str(raw or "").strip()):
        if not token:
            continue
        m = re.fullmatch(r"(>=|<=|>|<|=)\s*(\d+)\.(\d+)\.(\d+)", token)
        if not m:
            return None
        ver = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
        op = m.group(1)
        if op in {">=", ">"}:
            lower = ver if lower is None else max(lower, ver)
        elif op in {"<=", "<"}:
            upper = ver if upper is None else min(upper, ver)
            upper_inclusive = upper_inclusive or op == "<="
        else:  # "=" 精确匹配：上下界取同值
            lower = ver if lower is None else max(lower, ver)
            upper = ver if upper is None else min(upper, ver)
            upper_inclusive = True
    if lower is None or upper is None:
        return None
    return lower, upper, upper_inclusive


def check_onboarding(reg: Registry, rep: Report) -> None:
    """V22：接入指引（人读手册）与机读清单必须同源，且给出的路径与仓库真实存在。

    为什么需要这条：接入指引是**唯一会被别人照着执行**的文档。它一旦与真实文件脱钩，
    照着做的人会得到一个跑不起来的接入——而这类错误此前没有任何闸门会叫：指南既不是
    契约也不是不变量，没人会想到去校验它，也没有第二份清单能暴露它。

    判定四件事：
      1. **同源**：手册里的步骤 id、槽位与清单逐项一致（双向：多一个少一个都判红）；
      2. **闭合**：手册与清单里出现的每个槽位都必须在清单里声明过；清单声明的每个槽位
         也必须在手册的占位符表里出现（否则清单里躺着一个没人知道怎么填的槽）；
      3. **不撒谎**：指引里给出的每个仓内路径都真实存在；声明的兼容区间必须包含当前框架版本；
      4. **交叉引用闭合**：清单里登记的两个配套仓地址必须出现在 README 里——
         「两个仓互相引用」这件事本身也要有人守，否则它会在某次改版里悄悄断掉。
    """
    doc_path = ONBOARDING_DOC
    json_path = ONBOARDING_JSON
    readme_path = ONBOARDING_README

    for path in (doc_path, json_path):
        if not path.is_file():
            rep.fail("V22", f"接入指引缺文件：{_rel_or_name(path)}")
    if not doc_path.is_file() or not json_path.is_file():
        return
    if not readme_path.is_file():
        rep.fail("V22", f"接入指引缺交叉引用载体：{_rel_or_name(readme_path)}")
        return

    doc_text = doc_path.read_text(encoding="utf-8")
    try:
        plan = json.loads(json_path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        rep.fail("V22", f"接入指引的机读清单不是合法 JSON：{exc}")
        return
    if not isinstance(plan, dict):
        rep.fail("V22", "接入指引的机读清单必须是 JSON 对象")
        return

    # 1. 槽位：清单声明 ↔ 手册占位符表，双向一致
    slots = plan.get("slots")
    declared: dict[str, str] = {}
    if not isinstance(slots, list) or not slots:
        rep.fail("V22", "机读清单缺 slots：槽位没有声明，接入方无从知道要替换什么")
        slots = []
    for entry in slots if isinstance(slots, list) else []:
        if not isinstance(entry, dict):
            rep.fail("V22", f"slots 条目必须是对象：{entry}")
            continue
        placeholder = str(entry.get("placeholder") or "")
        if not placeholder:
            rep.fail("V22", f"slots 条目缺 placeholder：{entry}")
            continue
        if placeholder in declared:
            rep.fail("V22", f"槽位重复声明：{placeholder}")
            continue
        declared[placeholder] = str(entry.get("meaning") or "")
        rep.check("V22", bool(str(entry.get("meaning") or "").strip()), f"槽位 {placeholder} 没写含义：接入方不知道该填什么")
    table_slots = set(SLOT_ROW_RE.findall(doc_text))
    rep.check(
        "V22",
        table_slots == set(declared),
        f"手册占位符表与机读清单的槽位不一致：手册 {sorted(table_slots)}，清单 {sorted(declared)}",
    )

    # 2. 步骤：手册标题 ↔ 清单步骤，双向一致且顺序相同
    steps = plan.get("steps")
    step_list = steps if isinstance(steps, list) else []
    step_ids = [str(entry.get("id") or "") for entry in step_list if isinstance(entry, dict)]
    rep.check("V22", bool(step_list), "机读清单缺 steps：手册里的步骤没有机读落点")
    rep.check("V22", len(step_ids) == len(set(step_ids)), f"步骤 id 重复：{step_ids}")
    heading_ids = STEP_HEADING_RE.findall(doc_text)
    rep.check(
        "V22",
        heading_ids == step_ids,
        f"手册步骤与机读清单不一致：手册 {heading_ids}，清单 {step_ids}",
    )
    for entry in step_list if isinstance(step_list, list) else []:
        if not isinstance(entry, dict):
            continue
        sid = str(entry.get("id") or "")
        for key in ("title", "purpose", "actions"):
            rep.check("V22", bool(entry.get(key)), f"步骤 {sid} 缺 {key}：Agent 读到空字段只能靠猜")
        rep.check("V22", isinstance(entry.get("onFailure"), list), f"步骤 {sid} 缺 onFailure 列表：没有失败处置的步骤等于没有步骤")

    # 3. 轨道：引用的步骤必须存在，每一步都要归属某条轨道
    tracks = plan.get("tracks")
    track_ids = {str(t.get("id") or "") for t in tracks if isinstance(t, dict)} if isinstance(tracks, list) else set()
    rep.check("V22", bool(track_ids), "机读清单缺 tracks：接入方不知道该按哪条轨道走")
    for track in tracks if isinstance(tracks, list) else []:
        if not isinstance(track, dict):
            continue
        for sid in track.get("steps") or []:
            rep.check("V22", str(sid) in step_ids, f"轨道 {track.get('id')} 引用了不存在的步骤：{sid}")
    for entry in step_list if isinstance(step_list, list) else []:
        if not isinstance(entry, dict):
            continue
        rep.check("V22", str(entry.get("track") or "") in track_ids, f"步骤 {entry.get('id')} 未归属任何轨道：{entry.get('track')}")

    # 4. 自包含：手册内嵌的清单骨架必须存在、与机读副本一致，且过清单契约
    #
    # 「自包含」是这一版手册的核心承诺：拿到这一份文件就能起步，不必再翻仓里的样例。
    # 承诺要成立，就得证明三件事——骨架真的内嵌在手册里、两处写的是同一份、
    # 而这份骨架真的能被校验器接受（否则接入方照抄了却过不了 schema）。
    blocks = JSON_BLOCK_RE.findall(doc_text)
    rep.check("V22", len(blocks) == 1, f"手册必须恰好内嵌一个 ```json 清单骨架块，实为 {len(blocks)} 个")
    template = plan.get("manifestTemplate")
    rep.check("V22", isinstance(template, dict) and bool(template), "机读清单缺 manifestTemplate：内嵌骨架没有机读落点")
    if blocks:
        try:
            skeleton = json.loads(blocks[0])
        except ValueError as exc:
            rep.fail("V22", f"手册内嵌的清单骨架不是合法 JSON：{exc}")
        else:
            rep.check(
                "V22",
                isinstance(template, dict) and skeleton == template,
                "手册内嵌的清单骨架与机读副本的 manifestTemplate 不一致：同一份东西写了两个版本",
            )
            errors = reg.validate("adapter-manifest", skeleton)
            rep.check(
                "V22",
                not errors,
                f"手册内嵌的清单骨架不满足 adapter-manifest 契约：{errors[:3]}（接入方照抄就会不合规）",
            )

    # 5. 契约版本要求必须等于真相源：手册写错的版本会让接入方按错的标准自证
    requirements = plan.get("contractRequirements")
    rep.check("V22", isinstance(requirements, list) and bool(requirements), "机读清单缺 contractRequirements：接入方不知道按哪个版本的契约自证")
    declared_contracts = reg.versions.get("contracts") or {}
    for item in requirements if isinstance(requirements, list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        version = str(item.get("version") or "")
        actual = str((declared_contracts.get(name) or {}).get("version") or "")
        rep.check(
            "V22",
            bool(actual) and version == actual,
            f"手册声明的契约 {name} 版本 {version}，真相源是 {actual or '（没有这份契约）'}",
        )

    # 6. 槽位闭合：手册与清单里出现的每个占位符都必须在清单里声明过
    for label, text in (("手册", doc_text), ("机读清单", json_path.read_text(encoding="utf-8"))):
        used = set(PLACEHOLDER_RE.findall(text))
        unknown = sorted(p for p in used if f"<{p}>" not in declared)
        rep.check("V22", not unknown, f"{label}里出现了未声明的占位符：{unknown}")

    # 7. 指引不撒谎：提到的仓内路径必须真实存在
    for label, text in (("手册", doc_text), ("机读清单", json_path.read_text(encoding="utf-8"))):
        for raw in sorted(set(REPO_PATH_RE.findall(text))):
            target = raw.rstrip("./")
            rep.check(
                "V22",
                (ROOT / target).exists(),
                f"{label}提到的仓内路径不存在：{target}（照着做的人会在这里卡住）",
            )

    # 8. 兼容区间必须包含当前框架版本
    framework_raw = str((reg.versions.get("framework") or {}).get("version") or "")
    parsed = _parse_version_range(str(plan.get("frameworkVersionRange") or ""))
    if parsed is None:
        rep.fail("V22", f"机读清单的 frameworkVersionRange 解析不了：{plan.get('frameworkVersionRange')!r}")
    else:
        lower, upper, inclusive = parsed
        current = tuple(int(part) for part in framework_raw.split(".")) if framework_raw else ()
        inside = len(current) == 3 and lower <= current and (current <= upper if inclusive else current < upper)
        rep.check(
            "V22",
            inside,
            f"机读清单声明的兼容区间 {plan.get('frameworkVersionRange')} 不含当前框架版本 {framework_raw}",
        )

    # 9. 交叉引用闭合：登记的配套仓地址必须出现在 README 里
    readme_text = readme_path.read_text(encoding="utf-8")
    repos = plan.get("repos")
    rep.check("V22", isinstance(repos, list) and bool(repos), "机读清单缺 repos：接入方不知道去哪儿取契约与渲染器")
    for repo in repos if isinstance(repos, list) else []:
        if not isinstance(repo, dict):
            continue
        url = str(repo.get("url") or "")
        role = str(repo.get("role") or "")
        rep.check("V22", url.startswith("https://"), f"配套仓 {role} 的地址不是 https：{url!r}")
        rep.check("V22", url in readme_text, f"配套仓 {role} 的地址没出现在 README 里：{url}（两仓互指的约定断了）")

    # 10. 验收口径必须写明「什么不算证据」
    acceptance = plan.get("acceptance")
    rep.check("V22", isinstance(acceptance, dict) and bool(acceptance.get("criteria")), "机读清单缺 acceptance.criteria：没有验收口径的接入等于没验收")
    rep.check(
        "V22",
        isinstance(acceptance, dict) and bool(acceptance.get("notEvidence")),
        "机读清单缺 acceptance.notEvidence：只写什么算证据、不写什么不算，接入方会把自查表当凭证",
    )


STATIC_CHECKS: list[tuple[str, CheckFn]] = [
    ("契约 $id 与声明一致", check_schemas),
    ("样例契约校验", check_examples),
    ("枚举镜像一致", check_enums),
    ("模板↔schema 漂移", check_templates),
    ("工件指针存在", check_pointers),
    ("相对链接可达", check_links),
    ("编码一致性", check_encoding),
    ("README 索引覆盖", check_readme),
    ("版本三轴一致", check_versions),
    ("CHANGELOG 条目顺序", check_changelog_order),
    ("样例枚举值采信真相源", check_enum_pointers),
    ("规范正文条款锚点一致", check_normative_docs),
    ("通用层中性占位", check_neutrality),
    ("护栏编号自洽", check_guard_registry),
    ("对外入口自洽", check_entrypoints),
    ("合规台账自洽", check_compliance_ledger),
    ("门禁分档完备", check_tiers),
    ("文档条数口径", check_doc_numbers),
    ("接入指引同源", check_onboarding),
]


def load_fixture_facts(path: Path, registry: Registry) -> Facts:
    from .acf_core import facts_from_dir

    return facts_from_dir(path, registry)


def fixture_contract(path: Path) -> str | None:
    for parent in path.parents:
        if parent.name in {"valid", "invalid"}:
            continue
        if parent.parent.name in {"valid", "invalid"}:
            from .acf_core import FIXTURE_SCHEMA_BY_DIR

            return FIXTURE_SCHEMA_BY_DIR.get(parent.name)
    return None
