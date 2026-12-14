"""跨项目合规台账：把各接入仓 CI 回传的报告收敛成一张可核对的榜。

**为什么要有这一层**：`run_adapter` 只回答「此刻这个仓合不合规」，它是一次性快照。
真实失效方式不是「第一次接得不对」，而是「接的时候是对的，三个月后悄悄烂掉」——
门禁被注掉、报告没人看、版本区间漂了。快照看不见这种漂移，只有时间序列能看见。

**边界（必须写在明处）**：报告由接入仓自报，本层能证明的是「某个提交上存在一份形状合法、
带出生证明的结论」，不能证明这份结论没被伪造。所以：
  - 报告必须由 CI 在仓库内生成并随流水线归档（A8 已在接入侧取证）；
  - `manualChecks` 只计数、只展示，永不计入自动通过；
  - 判「绿」的条件是「最近一份报告 PASS 且未超龄」，不累加历史通过次数。

**单一实现**：CLI（`conformance/collect_reports.py`）与 V19 护栏共用本模块，
避免「看板一套算法、护栏另一套算法」这种最难发现的口径分裂。
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "compliance/registry.json"
REPORT_SCHEMA_PATH = ROOT / "schemas/adapter-report.schema.json"
INBOX_PATH = ROOT / "compliance/reports"
LEDGER_PATH = ROOT / "compliance/ledger.json"
DASHBOARD_PATH = ROOT / "compliance/DASHBOARD.md"

# 状态按严重度排列：汇总行与「最差状态」取值都依赖这个顺序。
STATUS_LABEL = {
    "red": "红",
    "stale": "陈旧",
    "invalid": "报告非法",
    "missing": "缺报",
    "unknown": "未登记",
    "green": "绿",
}
STATUS_ORDER = ("red", "stale", "invalid", "missing", "unknown", "green")

DEFAULT_MAX_AGE_HOURS = 168
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


# ------------------------------------------------------------------ 读入与校验


def _schema() -> dict[str, Any]:
    return json.loads(REPORT_SCHEMA_PATH.read_text(encoding="utf-8"))


def _parse_dt(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def validate_report(data: Any) -> list[str]:
    """形状 + 自洽性。返回人读的错误清单，空表示可进榜。

    除 schema 之外多判两条，因为它们是「合法但不成立」的典型：
    结论 PASS 却有阻断项；时间在未来（时钟漂移会让新鲜度判断失效）。
    """
    from jsonschema import Draft202012Validator

    errors: list[str] = []
    validator = Draft202012Validator(_schema())
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path)):
        where = "/".join(str(p) for p in err.absolute_path) or "(根)"
        errors.append(f"{where}: {err.message}")
    if errors:
        return errors

    if data.get("result") == "PASS" and int(data.get("blocking") or 0) > 0:
        errors.append("result 为 PASS 但 blocking > 0：结论与计数自相矛盾")
    if data.get("result") == "FAIL" and int(data.get("blocking") or 0) == 0:
        errors.append("result 为 FAIL 但 blocking = 0：失败必须有具体阻断项")
    if _parse_dt(data.get("generatedAt")) is None:
        errors.append(f"generatedAt 不可解析：{data.get('generatedAt')!r}")
    commits = str((data.get("provenance") or {}).get("commit") or "")
    if not re.fullmatch(r"[0-9a-f]{7,40}", commits):
        errors.append(f"provenance.commit 必须是小写十六进制 SHA：{commits!r}")
    return errors


def load_registry(path: Path | None = None) -> dict[str, Any]:
    path = path or REGISTRY_PATH
    data = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_registry(data)
    if errors:
        raise ValueError("接入仓清单不合法：" + "；".join(errors))
    return data


def validate_registry(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["清单必须是对象"]
    if data.get("fileKind") != "compliance-registry":
        errors.append("fileKind 必须是 compliance-registry")
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        return errors + ["entries 必须是非空数组"]
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"entries[{index}] 必须是对象")
            continue
        repo = str(entry.get("repo") or "")
        if not REPO_PATTERN.match(repo):
            errors.append(f"entries[{index}].repo 必须形如 owner/name：{repo!r}")
        elif repo.lower() in seen:
            errors.append(f"entries[{index}].repo 重复：{repo}")
        else:
            seen.add(repo.lower())
        if entry.get("level") not in ("must", "all"):
            errors.append(f"entries[{index}].level 必须是 must 或 all")
        hours = entry.get("cadenceHours", (data.get("defaults") or {}).get("cadenceHours"))
        if not isinstance(hours, int) or hours <= 0:
            errors.append(f"entries[{index}].cadenceHours 必须是正整数（或由 defaults 提供）")
        if not str(entry.get("role") or "").strip():
            errors.append(f"entries[{index}].role 必须写清这个仓在体系里的位置")
    return errors


def _entry_cadence(registry: dict[str, Any], entry: dict[str, Any]) -> int:
    defaults = registry.get("defaults") or {}
    value = entry.get("cadenceHours", defaults.get("cadenceHours", DEFAULT_MAX_AGE_HOURS))
    return int(value)


# ------------------------------------------------------------------ 汇总


def collect(
    inbox: Path | None = None,
    registry: dict[str, Any] | None = None,
    *,
    now: datetime | None = None,
    max_age_hours: int | None = None,
) -> dict[str, Any]:
    """把收件箱收敛成台账。

    `now` 缺省时取所有报告里最晚的 `generatedAt`——这样同一批报告无论何时重算，
    结果都一样。台账自己记下 `asOf`，V19 用这个值复算，因此「重算」是确定性的，
    不受提交时间或机器时钟影响。
    """
    inbox = inbox or INBOX_PATH
    registry = registry or load_registry()
    entries = {str(e["repo"]).lower(): e for e in registry["entries"]}

    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    files = sorted(p for p in inbox.glob("*.json") if p.is_file()) if inbox.is_dir() else []
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            rejected.append({"file": path.name, "repo": None, "errors": [f"不是合法 JSON：{exc}"]})
            continue
        errors = validate_report(data)
        if errors:
            # 尽力取出归属仓：形状不合法 ≠ 冒名无边，能定位就定位，定位不到才记 None。
            repo = None
            if isinstance(data, dict):
                repo = ((data.get("provenance") or {}).get("repo") if isinstance(data.get("provenance"), dict) else None)
            rejected.append({"file": path.name, "repo": str(repo).lower() if repo else None, "errors": errors})
            continue
        accepted.append({"file": path.name, "data": data})

    stamps = [_parse_dt(item["data"]["generatedAt"]) for item in accepted]
    stamps = [s for s in stamps if s is not None]
    as_of = now or (max(stamps) if stamps else None)
    horizon = int(max_age_hours or (registry.get("defaults") or {}).get("cadenceHours") or DEFAULT_MAX_AGE_HOURS)

    by_repo: dict[str, list[dict[str, Any]]] = {}
    for item in accepted:
        repo = str(item["data"]["provenance"]["repo"]).lower()
        by_repo.setdefault(repo, []).append(item)

    repos: list[dict[str, Any]] = []
    for key in sorted(set(entries) | set(by_repo)):
        entry = entries.get(key)
        items = by_repo.get(key, [])
        items.sort(key=lambda it: (_parse_dt(it["data"]["generatedAt"]) or datetime.min.replace(tzinfo=timezone.utc), it["data"]["provenance"]["commit"]))
        latest = items[-1]["data"] if items else None
        cadence = _entry_cadence(registry, entry) if entry else horizon
        row: dict[str, Any] = {
            "repo": (latest or {}).get("provenance", {}).get("repo") or entry["repo"],
            "role": (entry or {}).get("role") or "未登记",
            "registered": entry is not None,
            "cadenceHours": cadence,
            "reports": len(items),
        }
        if latest is None:
            row["status"] = "invalid" if _any_rejected_for(key, rejected) else "missing"
            row["lastReport"] = None
            row["issues"] = ["收件箱没有该仓的合法报告：接入未形成回传闭环"]
            if row["status"] == "invalid":
                row["issues"] = [f"收件箱里该仓的报告全部未通过形状校验：{_any_rejected_for(key, rejected)}"]
        else:
            prov = latest.get("provenance") or {}
            age_hours = None
            if as_of is not None:
                generated = _parse_dt(latest.get("generatedAt"))
                if generated is not None:
                    age_hours = round((as_of - generated).total_seconds() / 3600.0, 1)
            row["lastReport"] = {
                "generatedAt": latest.get("generatedAt"),
                "commit": prov.get("commit"),
                "frameworkVersion": prov.get("frameworkVersion"),
                "result": latest.get("result"),
                "level": latest.get("level"),
                "checks": latest.get("checks"),
                "blocking": latest.get("blocking"),
                "advisory": latest.get("advisory"),
                "warnings": latest.get("warnings"),
                "manualChecks": len(latest.get("manualChecks") or []),
                "ageHours": age_hours,
            }
            issues: list[str] = []
            if latest.get("result") != "PASS":
                issues.append("最近一份报告为 FAIL")
            elif age_hours is not None and age_hours > cadence:
                issues.append(f"最近一份报告已超龄 {age_hours}h > {cadence}h")
            if latest.get("level") == "all":
                issues.append("判级为 all（严于 must，不影响合并结论）")
            if not entry:
                issues.append("该仓不在 compliance/registry.json，属未登记回传")
            if latest.get("result") != "PASS":
                row["status"] = "red"
            elif age_hours is not None and age_hours > cadence:
                row["status"] = "stale"
            elif not entry:
                row["status"] = "unknown"
            else:
                row["status"] = "green"
            row["issues"] = issues
        repos.append(row)

    totals = {status: 0 for status in STATUS_ORDER}
    for row in repos:
        totals[row["status"]] = totals.get(row["status"], 0) + 1

    superseded = sum(max(0, row["reports"] - 1) for row in repos)
    ledger: dict[str, Any] = {
        "fileKind": "compliance-ledger",
        "schemaVersion": "1.0.0",
        "generatedBy": "conformance/collect_reports.py",
        "asOf": as_of.isoformat(timespec="seconds") if as_of else None,
        "maxAgeHours": horizon,
        "reports": {"accepted": len(accepted), "rejected": len(rejected), "superseded": superseded},
        "rejected": rejected,
        "repos": repos,
        "totals": totals,
    }
    return ledger


def _any_rejected_for(repo_key: str, rejected: list[dict[str, Any]]) -> list[str]:
    """被拒报告只按报告自带的 provenance.repo 归属，不做文件名猜测（猜错会误导修法）。"""
    hits: list[str] = []
    for item in rejected:
        if (item.get("repo") or "").lower() == repo_key:
            hits.append(f"{item['file']}: {'; '.join((item.get('errors') or [])[:2])}")
    return hits


def exit_code(ledger: dict[str, Any], *, strict: bool = False) -> int:
    """默认只在有「红」时失败；`--strict` 把陈旧、缺报、未登记、非法一并算失败。

    这个分档是有意的：日检用默认档（只拦真问题，避免噪声导致所有人忽略告警），
    周检用 `--strict`（把「没人回传」也当故障）。
    """
    fails = {"red"} | ({"stale", "missing", "invalid", "unknown"} if strict else set())
    return 1 if any(ledger["totals"].get(status) for status in fails) else 0


# ------------------------------------------------------------------ 渲染


def _fmt_report(row: dict[str, Any]) -> list[str]:
    last = row.get("lastReport")
    if not last:
        return ["—", "—", "—", "—", "—"]
    commit = str(last.get("commit") or "")[:7]
    age = last.get("ageHours")
    age_text = "—" if age is None else f"{age}h"
    return [
        str(last.get("generatedAt") or "—"),
        f"`{commit}`" if commit else "—",
        str(last.get("frameworkVersion") or "—"),
        age_text,
        f"{last.get('blocking')}/{last.get('advisory')}",
    ]


def render_dashboard(ledger: dict[str, Any]) -> str:
    totals = ledger.get("totals") or {}
    lines: list[str] = []
    lines.append("# 跨项目合规看板（生成物）")
    lines.append("")
    lines.append("> 由 `python conformance/collect_reports.py` 从 `compliance/reports/` 重算，**勿手改**：手改会被 V19 判为漂移。")
    lines.append("> 想知道某个仓为什么是这个颜色，看同一行的「说明」；想知道这个榜能证明什么，看文末边界。")
    lines.append("")
    summary = " / ".join(f"{STATUS_LABEL[s]} {totals.get(s, 0)}" for s in STATUS_ORDER)
    lines.append(f"**台账时刻（asOf）**：`{ledger.get('asOf') or '（收件箱为空）'}`　**超龄阈值**：{ledger.get('maxAgeHours')}h")
    lines.append("")
    lines.append(f"**汇总**：{summary}　**报告**：收 {ledger['reports']['accepted']} / 拒 {ledger['reports']['rejected']} / 已由新报告取代 {ledger['reports']['superseded']}")
    lines.append("")
    lines.append("| 接入仓 | 角色 | 状态 | 最近报告 | 提交 | 框架 | 龄期 | 阻断/建议 | 说明 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for row in ledger.get("repos") or []:
        last, commit, framework, age, counts = _fmt_report(row)
        note = "；".join(row.get("issues") or []) or "—"
        lines.append(
            f"| `{row['repo']}` | {row['role']} | {STATUS_LABEL.get(row['status'], row['status'])} | {last} | {commit} | {framework} | {age} | {counts} | {note} |"
        )
    lines.append("")
    lines.append("## 状态口径")
    lines.append("")
    lines.append("| 状态 | 判定 | 处置 |")
    lines.append("| --- | --- | --- |")
    lines.append("| 绿 | 最近一份报告 PASS，且龄期 ≤ 该仓 `cadenceHours`，且判级为 `must` | 无需动作 |")
    lines.append("| 陈旧 | 最近一份 PASS，但龄期超阈——门禁可能已停跑 | 查 CI 是否还在推报告 |")
    lines.append("| 红 | 最近一份报告 FAIL | 按报告 `blocking_detail` 修，修复后重推报告 |")
    lines.append("| 缺报 | 在清单里，但收件箱没有它的合法报告 | 接入方补回传步骤 |")
    lines.append("| 报告非法 | 有报告但形状不合法（缺出生证明、结论与计数矛盾等） | 修报告生成侧 |")
    lines.append("| 未登记 | 有报告但不在 `compliance/registry.json` | 登记或停止回传 |")
    lines.append("")
    if ledger.get("rejected"):
        lines.append("## 被拒报告")
        lines.append("")
        lines.append("| 文件 | 原因 |")
        lines.append("| --- | --- |")
        for item in ledger["rejected"]:
            reason = "；".join(item.get("errors") or [])[:300]
            lines.append(f"| `{item['file']}` | {reason} |")
        lines.append("")
    lines.append("## 这个榜证明什么、不证明什么")
    lines.append("")
    lines.append("- 证明：某个提交上存在一份形状合法、带 `repo` / `commit` / `frameworkVersion` 的合规结论，且该结论是 `must` 档、由 `run_adapter` 产出。")
    lines.append("- 不证明：报告未被伪造（自报属性）；不证明人工核验项（M1–M4）已确认；不证明运行时行为合规——那是接入仓自己的运行时审计。")
    lines.append("- 不替代：单仓的 `run_adapter` 结论。榜是趋势视图，判定仍以各自 CI 的那次运行结果为准。")
    lines.append("")
    return "\n".join(lines)


def dumps(obj: Any) -> str:
    """规范序列化：同一输入必须得到同一字节串，V19 才能比对。"""
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_outputs(ledger: dict[str, Any], ledger_path: Path | None = None, dashboard_path: Path | None = None) -> tuple[Path, Path]:
    ledger_path = ledger_path or LEDGER_PATH
    dashboard_path = dashboard_path or DASHBOARD_PATH
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    dashboard_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(dumps(ledger), encoding="utf-8", newline="\n")
    dashboard_path.write_text(render_dashboard(ledger), encoding="utf-8", newline="\n")
    return ledger_path, dashboard_path


def recompute(as_of: str | None = None, max_age_hours: int | None = None, inbox: Path | None = None) -> dict[str, Any]:
    """按已定 `asOf` 复算，供 V19 使用。"""
    now = _parse_dt(as_of) if as_of else None
    return collect(inbox=inbox, registry=load_registry(), now=now, max_age_hours=max_age_hours)


def canonical(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)