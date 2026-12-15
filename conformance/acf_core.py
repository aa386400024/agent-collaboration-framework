"""ACF 契约核心：路径、加载器、schema 注册表、事实装载。

被 conformance.run / checks / state_projection / rebuild_index 共用。
只做加载与注册，不做判定；判定在 checks.py。
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent

# 契约名 → schema 相对路径
SCHEMA_FILES: dict[str, str] = {
    "task-sheet": "schemas/task-sheet.schema.json",
    "task-state-index": "schemas/task-state-index.schema.json",
    "state-event": "schemas/state-event.schema.json",
    "executor-session": "schemas/executor-session.schema.json",
    "receipt": "schemas/receipt.schema.json",
    "escalation": "schemas/escalation.schema.json",
    "approval": "schemas/approval.schema.json",
    "delivery-package": "schemas/delivery-package.schema.json",
    "tool-contract": "schemas/tool-contract.schema.json",
    "tool-audit-event": "schemas/tool-audit-event.schema.json",
    "agent-card": "schemas/agent-card.schema.json",
    "review-handover": "schemas/review-handover.schema.json",
    "protocol-view": "schemas/protocol-view.schema.json",
    "adapter-manifest": "schemas/adapter-manifest.schema.json",
    "adapter-report": "schemas/adapter-report.schema.json",
    "policy-pack": "schemas/policy-pack.schema.json",
    "model-identity": "schemas/model-identity.schema.json",
    "dashboard-block": "schemas/dashboard-block.schema.json",
}

# 契约名 → 护栏编号（用于错误码前缀）
SCHEMA_CODES: dict[str, str] = {
    "task-sheet": "V1",
    "task-state-index": "V2",
    "state-event": "V2",
    "tool-contract": "V6",
}

DEFAULT_SCHEMA_CODE = "V7"

# 目录名 → 契约名（fixtures 子目录以契约名命名）
FIXTURE_SCHEMA_BY_DIR: dict[str, str] = {
    "task-sheet": "task-sheet",
    "receipt": "receipt",
    "escalation": "escalation",
    "approval": "approval",
    "delivery-package": "delivery-package",
    "tool-contract": "tool-contract",
    "tool-audit-event": "tool-audit-event",
    "agent-card": "agent-card",
    "review-handover": "review-handover",
    "model-identity": "model-identity",
    "protocol-view": "protocol-view",
    "state": "task-state-index",
    "state-event": "state-event",
    "executor-session": "executor-session",
    "dashboard-block": "dashboard-block",
}


def rel(path: Path, base: Path | None = None) -> str:
    """把路径显示成相对 base 的 POSIX 串；base 默认为框架仓根。

    仓外路径（接入仓的数据面）不能直接 relative_to(ROOT)——那会抛 ValueError，
    于是「拿框架判据去判接入仓」这件事在第一步就崩了，判据只能留在框架仓自己用。
    仓外路径回退成绝对路径：信息不少，调用方照样能定位到文件。

    base 传接入仓根时，接入仓内的路径按接入仓相对路径显示——
    报告里出现 `docs/team/...` 比出现一长串 `D:/work/Project/...` 可读得多，
    而且两仓的报告形状一致，跨仓对比才成立。
    """
    target = path.resolve()
    root = (base or ROOT).resolve()
    try:
        return target.relative_to(root).as_posix()
    except ValueError:
        return target.as_posix()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def _normalize_scalars(value: Any) -> Any:
    """把 YAML 隐式类型还原成契约里的字面量形状。

    YAML 会把 `createdAt: 2026-11-25T09:45:00+08:00` 解析成 datetime、把
    `createdAt: 2026-11-15` 解析成 date。契约要求这些字段是字符串（ISO 8601），
    不还原就会让每一张任务单都"不合规"——怪到作者头上，其实是加载器的手感问题。
    """
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _normalize_scalars(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_scalars(item) for item in value]
    return value


def load_frontmatter(path: Path) -> tuple[dict[str, Any], str]:
    """解析 Markdown 的 YAML frontmatter；无 frontmatter 视为空元数据。"""
    text = path.read_text(encoding="utf-8")
    m = FRONTMATTER_RE.match(text)
    if not m:
        return {}, text
    meta = yaml.safe_load(m.group(1)) or {}
    if not isinstance(meta, dict):
        raise ValueError(f"{rel(path)} frontmatter 必须是映射")
    return _normalize_scalars(meta), text[m.end():]


def load_journal(path: Path) -> list[dict[str, Any]]:
    """读取事件日志（JSON Lines）。

    `.gz` 段按 gzip 解压后同样逐行解析：接入仓把历史日志分段压缩归档，
    那几段与当前 journal 是**同一条逻辑日志**，必须能一起读进来重建索引。
    """
    if path.suffix == ".gz":
        raw = gzip.decompress(path.read_bytes()).decode("utf-8")
    else:
        raw = path.read_text(encoding="utf-8")
    events: list[dict[str, Any]] = []
    for i, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{rel(path)}:{i} 非法 JSON 行：{exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"{rel(path)}:{i} 事件必须是对象")
        events.append(obj)
    return events


@dataclass
class Registry:
    schemas: dict[str, dict[str, Any]]
    validators: dict[str, Draft202012Validator]
    by_id: dict[str, str]
    enums: dict[str, Any]
    versions: dict[str, Any]

    @classmethod
    def load(cls) -> Registry:
        schemas: dict[str, dict[str, Any]] = {}
        validators: dict[str, Draft202012Validator] = {}
        by_id: dict[str, str] = {}
        for name, path in SCHEMA_FILES.items():
            data = load_json(ROOT / path)
            Draft202012Validator.check_schema(data)
            schemas[name] = data
            validators[name] = Draft202012Validator(data, format_checker=FormatChecker())
            by_id[data["$id"]] = name
        enums = load_json(ROOT / "schemas/contract-enums.json")
        versions = load_json(ROOT / "schemas/versions.json")
        return cls(schemas, validators, by_id, enums, versions)

    def contract_of_ref(self, ref: str | None) -> str | None:
        """把文档里的 contractRef 解析成契约名。

        先按 $id 精确匹配；匹配不到时退到「同一族」匹配——引用里的版本号落后于当前 $id 是常态
        （接入仓 vendored 的是旧契约包），因为一次 $id 升版就让所有历史引用变成「无法推断」，
        等于把版本升级代价转嫁给每一份历史文档。实际校验仍用当前 schema 跑，语义不合规照样报错，
        所以放宽的只是「这是哪种契约」的判定，不是合规判定。
        """
        if not ref:
            return None
        exact = self.by_id.get(ref)
        if exact:
            return exact
        family = ref.rsplit(":", 1)[0]
        for known_ref, name in self.by_id.items():
            if known_ref.rsplit(":", 1)[0] == family:
                return name
        return None

    def validate(self, contract: str, instance: Any) -> list[str]:
        """返回错误消息列表（路径 + 说明），已排序以稳定输出。"""
        validator = self.validators[contract]
        errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.path))
        out = []
        for err in errors:
            path = "/".join(str(p) for p in err.path) or "<root>"
            out.append(f"{path}: {err.message}")
        return out


@dataclass
class Facts:
    """一组待验事实：同一 fixture 或同一有效语料内的所有对象。"""

    sheets: list[dict[str, Any]] = field(default_factory=list)
    receipts: list[dict[str, Any]] = field(default_factory=list)
    indexes: list[dict[str, Any]] = field(default_factory=list)
    journals: list[tuple[str, list[dict[str, Any]]]] = field(default_factory=list)
    escalations: list[dict[str, Any]] = field(default_factory=list)
    approvals: list[dict[str, Any]] = field(default_factory=list)
    packages: list[dict[str, Any]] = field(default_factory=list)
    audits: list[dict[str, Any]] = field(default_factory=list)
    protocol_views: list[dict[str, Any]] = field(default_factory=list)
    sessions: list[dict[str, Any]] = field(default_factory=list)
    agent_cards: list[dict[str, Any]] = field(default_factory=list)
    handovers: list[dict[str, Any]] = field(default_factory=list)
    model_identities: list[dict[str, Any]] = field(default_factory=list)

    def merge(self, other: Facts) -> Facts:
        return Facts(
            sheets=self.sheets + other.sheets,
            receipts=self.receipts + other.receipts,
            indexes=self.indexes + other.indexes,
            journals=self.journals + other.journals,
            escalations=self.escalations + other.escalations,
            approvals=self.approvals + other.approvals,
            packages=self.packages + other.packages,
            audits=self.audits + other.audits,
            protocol_views=self.protocol_views + other.protocol_views,
            sessions=self.sessions + other.sessions,
            agent_cards=self.agent_cards + other.agent_cards,
            handovers=self.handovers + other.handovers,
            model_identities=self.model_identities + other.model_identities,
        )


def fixture_cases(fixtures_dir: Path) -> list[Path]:
    """fixtures 的「用例」根：valid/ 与 invalid/ 下，契约目录再展开一层。

    这段枚举被 run.py（跑用例）与 checks.py 的 V21（核对文档里写的条数）共用。
    两处各写一份的后果是：文档依据的是另一套计数规则，数字对不上时没人知道谁错。
    """
    roots: list[Path] = []
    for base in (fixtures_dir / "valid", fixtures_dir / "invalid"):
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if child.is_dir() and child.name in FIXTURE_SCHEMA_BY_DIR:
                roots.extend(sorted(child.iterdir()))
            else:
                roots.append(child)
    return sorted(roots)


def facts_from_dir(
    path: Path,
    registry: Registry,
    base: Path | None = None,
    *,
    strict: bool = False,
) -> Facts:
    """把一个目录（或单文件）内可识别对象装进 Facts。

    - *.json：按目录名推断契约，或按 $id/contractRef 反查；
    - *.jsonl：事件日志；
    - *.md：frontmatter 作为任务单/回执人读载体（仅取元数据）。

    `base`：路径显示的基准根（接入仓根）。默认框架仓根。
    `strict`：无法推断契约类型时是否抛错。
        接入仓的数据面里混着交付记录（人读 Markdown）、证据日志等非契约文件，
        它们不是「坏数据」，只是不属于任何契约——strict=False 时跳过并记账，
        strict=True（框架仓自身反例场景）时仍然抛错。

    接入仓的数据面按目录名猜契约类型是不成立的（它们的目录叫 tasks / receipts /
    records，不叫 task-sheet），所以接入仓场景靠 frontmatter 里的 contractRef /
    schemaRef / $id 反查；反查不到再退回目录名猜测。
    """
    facts = Facts()
    files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
    for f in files:
        suffix = f.suffix.lower()
        try:
            if suffix == ".jsonl":
                facts.journals.append((rel(f, base), load_journal(f)))
                continue
            if suffix == ".md":
                meta, _ = load_frontmatter(f)
                if meta:
                    contract = _guess_contract(f, meta, registry, base=base, strict=False)
                    if contract:
                        _attach(facts, contract, meta)
                continue
            if suffix == ".json":
                data = load_json(f)
                contract = _guess_contract(f, data, registry, base=base, strict=False)
                if contract is None:
                    continue
                if contract == "task-state-index" and "tasks" in data:
                    facts.indexes.append(data)
                else:
                    _attach(facts, contract, data)
        except Exception:
            # 加载失败由具体检查项报告，此处不吞掉结构性问题
            raise
    return facts


def _guess_contract(
    path: Path,
    data: dict[str, Any],
    registry: Registry,
    base: Path | None = None,
    strict: bool = True,
) -> str | None:
    """推断一份数据属于哪份契约。

    strict=True（默认）：推断不出时抛错——框架仓自身的 fixture 场景要求坏样本必须显式失败。
    strict=False：推断不出时返回 None，由调用方决定跳过还是报告。

    接入仓的数据面里混着大量**非契约**文件（工具声明、清单、策略包、纯业务 JSON），
    它们不是「坏数据」，只是不属于任何契约——推断不出时跳过是正确处置，
    否则一个无关文件就能让整轮装载中断，而真正的红项一条都报不出来。
    """
    for key in ("contractRef", "schemaRef", "$id"):
        value = data.get(key)
        if isinstance(value, str):
            name = registry.contract_of_ref(value)
            if name:
                return name
    for parent in path.parents:
        if parent.name in FIXTURE_SCHEMA_BY_DIR:
            return FIXTURE_SCHEMA_BY_DIR[parent.name]
        if parent == ROOT:
            break
    if not strict:
        return None
    raise ValueError(f"无法推断 {rel(path, base)} 的契约类型")


def _attach(facts: Facts, contract: str, data: dict[str, Any]) -> None:
    mapping = {
        "task-sheet": "sheets",
        "receipt": "receipts",
        "escalation": "escalations",
        "approval": "approvals",
        "delivery-package": "packages",
        "tool-audit-event": "audits",
        "protocol-view": "protocol_views",
        "executor-session": "sessions",
        "task-state-index": "indexes",
        "agent-card": "agent_cards",
        "review-handover": "handovers",
        "model-identity": "model_identities",
    }
    attr = mapping.get(contract)
    if attr is None:
        return
    getattr(facts, attr).append(data)
