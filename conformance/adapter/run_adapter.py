"""适配层合规校验入口。

与 conformance/run.py 的分工：
  - run.py 校验**框架仓自身**（契约面自洽、fixtures 正反例、不变量目录覆盖）；
  - 本模块校验**接入项目的真实数据**（状态事件日志、状态索引、任务单、回执、策略包）。

存在的理由很直接：框架侧 565 项全绿，不代表适配层没有 610 条验收结论为空。
只看框架自己的 fixtures，永远发现不了"契约发了但没人执行"。

用法：
    python -m conformance.adapter.run_adapter --manifest docs/team/adapter-manifest.json --root .
    python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --since 2026-12-01
    python -m conformance.adapter.run_adapter --manifest <清单> --root <接入仓> --report-only

退出码：0 通过（或 --report-only），1 存在 error 级问题。

历史债务口径：只认清单里的 legacyTolerance。基准之前的事实计入"历史容忍"并单独打印，
基准之后同类问题一律按 error 处理——容忍不得变成永久豁免。
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

FRAMEWORK_ROOT = Path(__file__).resolve().parents[2]
if str(FRAMEWORK_ROOT) not in sys.path:  # 作为脚本直跑时补路径
    sys.path.insert(0, str(FRAMEWORK_ROOT))

from conformance.acf_core import Facts, Registry, facts_from_dir, load_frontmatter, load_journal, load_json  # noqa: E402
from conformance import checks  # noqa: E402

RISK_RANK = {"R0": 0, "R1": 1, "R2": 2}


@dataclass
class AdapterReport:
    checks: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[tuple[str, str]] = field(default_factory=list)

    def ok(self, code: str, message: str, condition: bool) -> bool:
        self.checks += 1
        if not condition:
            self.errors.append((code, message))
        return condition

    def error(self, code: str, message: str) -> None:
        self.checks += 1
        self.errors.append((code, message))

    def warn(self, code: str, message: str) -> None:
        self.warnings.append((code, message))

    def section(self, before: int) -> bool:
        """收口一段：本段固定计 1 项检查，只有本段新增 error 才算失败。"""
        self.checks += 1
        return len(self.errors) == before


# ---------------------------------------------------------------- 路径与匹配


def _strip_dot(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def glob_regex(pattern: str) -> re.Pattern[str]:
    """把 glob 编译为正则：`**` 跨目录，`*` 单段，`?` 单字符。"""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "*":
            if pattern[i : i + 2] == "**":
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(ch))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def glob_match(pattern: str, path: str) -> bool:
    return bool(glob_regex(_strip_dot(pattern)).match(_strip_dot(path)))


def static_prefix(pattern: str) -> str:
    """取通配符之前的静态前缀（用于判断"范围是否覆盖某个区域"）。"""
    head = str(pattern)
    for token in ("*", "?"):
        if token in head:
            head = head.split(token, 1)[0]
    return head.rstrip("/")


def scope_covers(entry: str, match: str, pattern: str) -> bool:
    """scope 条目在给定匹配语义下是否覆盖 pattern 所指的是区域。

    不解析到具体文件，只按静态前缀判断包含关系；这是"够用且不撒谎"的口径，
    逐文件展开由适配层自己的守卫负责。
    """
    entry, pattern = _strip_dot(entry), _strip_dot(pattern)
    prefix = static_prefix(pattern)
    if match == "exact":
        return entry == pattern
    if match == "prefix":
        if entry == prefix or prefix.startswith(entry + "/"):
            return True
        return entry.startswith(prefix + "/") and prefix != ""
    # glob
    if glob_match(entry, prefix) or glob_match(entry, pattern):
        return True
    entry_prefix = static_prefix(entry)
    return bool(entry_prefix) and (prefix.startswith(entry_prefix) or entry_prefix.startswith(prefix))


def dotted_get(obj: Any, dotted: str) -> Any:
    node = obj
    for part in dotted.split("."):
        if isinstance(node, dict):
            node = node.get(part)
        elif isinstance(node, list) and part.isdigit():
            idx = int(part)
            node = node[idx] if idx < len(node) else None
        else:
            return None
    return node


def parse_dt(value: Any) -> datetime | None:
    """解析成「带时区的 UTC 时间」，供跨单据比较。

    历史单据里既有 `2026-11-25T09:45:00+08:00` 也有裸日期 `2026-11-15`；
    前者 aware、后者 naive，直接比较会抛 TypeError（naive 与 aware 不可比）。
    裸时间没有时区信息，按 UTC 解释——只用于和切点比较先后，不参与业务计时。
    """
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


# ---------------------------------------------------------------- 事实装载


def iter_task_sheets(root: Path, directory: str, pattern: str = "task-sheet*.md") -> Iterable[Path]:
    """遍历任务单文件。

    默认只认文件名形如 `task-sheet*.md` 的文件：任务单目录里同时躺着交付记录、回执、
    评审稿，全按任务单去校验会把每个项目的记录包都刷成一片红，红得没有信息量。
    命名不合约定的接入方可改清单 `directories.taskSheetGlob`。
    """
    base = root / directory
    if not base.exists():
        return []
    if not pattern:
        return sorted(p for p in base.rglob("*.md") if p.is_file())
    return sorted(p for p in base.rglob("*.md") if p.is_file() and fnmatch.fnmatch(p.name, pattern))


def load_sheet(path: Path) -> tuple[dict[str, Any], str | None]:
    try:
        meta, _ = load_frontmatter(path)
    except Exception as exc:  # noqa: BLE001 - 载入失败要报出来，不静默
        return {}, f"frontmatter 解析失败：{type(exc).__name__}: {exc}"
    return meta, None


def load_receipts(root: Path, directories: dict[str, Any]) -> list[tuple[Path, dict[str, Any]]]:
    out: list[tuple[Path, dict[str, Any]]] = []
    seen: set[Path] = set()
    for key in ("receipts", "deliveryRecords"):
        directory = directories.get(key)
        if not directory:
            continue
        base = root / directory
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.json")):
            if path in seen:
                continue
            try:
                data = load_json(path)
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(data, dict):
                continue
            if not ({"gateResults", "reviewVerdict"} & set(data)):
                continue  # 不是回执（manifest / 索引 / 策略包等）
            seen.add(path)
            out.append((path, data))
    return out


# ---------------------------------------------------------------- 各项校验


def section_ok(report: AdapterReport, before: int) -> bool:
    """某一段检查是否干净：只看这段新增的 error，不看前面累积的。

    早先各段共用 `not report.errors`，前一节红了后面全红，报告里会出现
    "策略断言 FAIL（0 个包，0 次求值）"这种自相矛盾的行。
    """
    return len(report.errors) == before


def check_manifest_shape(registry: Registry, manifest: dict[str, Any], report: AdapterReport) -> None:
    before = len(report.errors)
    for err in registry.validate("adapter-manifest", manifest):
        report.error("A1", f"manifest 不满足 adapter-manifest：{err}")
    if report.section(before):
        print(f"  PASS  清单契约                     ({manifest.get('projectId')} / {manifest.get('frameworkVersionRange')})")


def check_framework_range(registry: Registry, manifest: dict[str, Any], report: AdapterReport) -> None:
    current = registry.versions.get("framework", {}).get("version", "0.0.0")
    raw = str(manifest.get("frameworkVersionRange") or "")
    m = re.match(r"^>=([0-9.]+) <([0-9.]+)$", raw)
    if not m:
        report.error("A2", f"frameworkVersionRange 无法解析：{raw!r}")
        return
    low, high = m.group(1), m.group(2)

    def key(v: str) -> tuple[int, ...]:
        return tuple(int(x) for x in v.split("."))

    inside = key(low) <= key(current) < key(high)
    report.ok("A2", f"框架版本 {current} 不在清单声明的区间 {raw} 内（升级后未回填清单）", inside)


def check_journal(registry: Registry, root: Path, manifest: dict[str, Any], report: AdapterReport, since: datetime | None) -> dict[str, Any]:
    before = len(report.errors)
    journal_rel = (manifest.get("statePlane") or {}).get("journal") or (manifest.get("directories") or {}).get("stateJournal")
    stats = {"events": 0, "legacy_verdict": 0, "strict_verdict": 0}
    if not journal_rel:
        report.error("A3", "清单未声明 statePlane.journal")
        return stats
    path = root / journal_rel
    if not path.exists():
        report.error("A3", f"事件日志不存在：{journal_rel}")
        return stats
    events = load_journal(path)
    stats["events"] = len(events)
    tolerance = (manifest.get("legacyTolerance") or {}).get("verdictBefore")
    seqs = [e.get("eventSeq") for e in events if isinstance(e, dict)]
    if seqs != sorted(set(seqs)):
        report.error("A3", "eventSeq 必须严格递增且唯一")

    verdict_types = {"verified", "rejected"}
    for event in events:
        if not isinstance(event, dict):
            continue
        for err in registry.validate("state-event", event):
            report.error("A3", f"{journal_rel} 的 {event.get('eventId')} 不满足 state-event：{err}")
        if event.get("type") not in verdict_types:
            continue
        seq = event.get("eventSeq") or 0
        legacy = bool(tolerance) and isinstance(seq, int) and seq <= int(tolerance)
        if legacy:
            stats["legacy_verdict"] += 1
            continue
        stats["strict_verdict"] += 1
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        verdict = payload.get("verdict")
        if not isinstance(verdict, dict):
            report.error("INV-27", f"{journal_rel} 的 {event.get('eventId')}（{event.get('type')}）缺 payload.verdict")
            continue
        if verdict.get("result") not in set(registry.enums.get("reviewVerdicts", [])):
            report.error("INV-27", f"{journal_rel} 的 {event.get('eventId')} verdict.result={verdict.get('result')} 非法")
        if event.get("type") == "rejected" and not str(verdict.get("failureReasonCode") or "").strip():
            report.error("INV-27", f"{journal_rel} 的 {event.get('eventId')} 驳回事件缺 failureReasonCode")
    print(f"  {'PASS' if report.section(before) else 'FAIL'}  事件日志                       ({stats['events']} 条，严格校验 {stats['strict_verdict']} 条，历史容忍 {stats['legacy_verdict']} 条)")
    return stats


def check_index(registry: Registry, root: Path, manifest: dict[str, Any], report: AdapterReport) -> dict[str, Any]:
    before = len(report.errors)
    index_rel = (manifest.get("statePlane") or {}).get("index") or (manifest.get("directories") or {}).get("stateIndex")
    if not index_rel:
        report.error("A4", "清单未声明 statePlane.index")
        return {}
    path = root / index_rel
    if not path.exists():
        report.error("A4", f"状态索引不存在：{index_rel}")
        return {}
    data = load_json(path)
    for err in registry.validate("task-state-index", data):
        report.error("A4", f"{index_rel} 不满足 task-state-index：{err}")
    tasks = data.get("tasks") or []
    archived = data.get("archivedTasks") or []
    active_ids = {t.get("taskId") for t in tasks}
    dup = [t.get("taskId") for t in tasks if t.get("taskId") in {a.get("taskId") for a in archived}]
    if dup:
        report.error("A4", f"同一 taskId 不得同时出现在 tasks 与 archivedTasks：{dup}")
    long_running = [t for t in tasks if t.get("status") in {"working", "submitted"}]
    print(f"  {'PASS' if report.section(before) else 'FAIL'}  状态索引                       (活跃 {len(tasks)}，归档 {len(archived)}，{len(active_ids)} 个 taskId)")
    if long_running:
        report.warn("A4", f"仍有 {len(long_running)} 个任务处于 working/submitted：核对是否租约已失效")
    return {"tasks": tasks, "archived": archived}


def check_sheets(
    registry: Registry,
    root: Path,
    manifest: dict[str, Any],
    report: AdapterReport,
    index_data: dict[str, Any],
) -> list[dict[str, Any]]:
    directories = manifest.get("directories") or {}
    tolerance = parse_dt((manifest.get("legacyTolerance") or {}).get("taskSheetBefore"))
    sheets: list[dict[str, Any]] = []
    skipped = 0
    alias_hits: list[str] = []
    before = len(report.errors)
    for path in iter_task_sheets(
        root,
        directories.get("taskSheets") or ".",
        directories.get("taskSheetGlob", "task-sheet*.md"),
    ):
        meta, err = load_sheet(path)
        rel = _strip_dot(str(path.relative_to(root)))
        if err:
            report.error("A5", f"{rel} {err}")
            continue
        if not meta:
            continue  # 非任务单的 Markdown（记录包正文等）
        created = parse_dt(meta.get("createdAt"))
        if tolerance and created and created < tolerance:
            skipped += 1
            continue  # 历史单据的 schema 违规同属历史债：切点前不计 error
        sheets.append(meta)
        for schema_err in registry.validate("task-sheet", meta):
            report.error("A5", f"{rel} 不满足 task-sheet：{schema_err}")
        alias_map = registry.enums.get("gateProfileAliases") or {}
        profile = meta.get("gateProfile")
        if isinstance(profile, str) and profile in alias_map:
            # 别名是迁移窗口，不是免检：这里只计数告警，判定仍由 INV-32 按映射后的档位执行。
            alias_hits.append(f"{rel}: {profile}→{alias_map[profile]}")
        scope = meta.get("scope") if isinstance(meta.get("scope"), dict) else {}
        match = scope.get("match") or "prefix"
        # INV-24 / INV-26 摘要级校验（逐条实现同 checks.invariants）
        known = set(scope.get("files") or [])
        previous_at = meta.get("createdAt")
        for seq, amendment in enumerate(scope.get("amendments") or [], 1):
            if not isinstance(amendment, dict):
                report.error("INV-24", f"{rel} 第 {seq} 条追加不是对象")
                continue
            if not str(amendment.get("reason") or "").strip():
                report.error("INV-24", f"{rel} 第 {seq} 条追加缺 reason")
            if not amendment.get("addedFiles"):
                report.error("INV-24", f"{rel} 第 {seq} 条追加没有新增条目")
            at = amendment.get("at")
            earlier, later = parse_dt(previous_at), parse_dt(at)
            if earlier and later and later < earlier:
                report.error("INV-24", f"{rel} 第 {seq} 条追加时间 {at} 早于前序时点 {previous_at}")
            if at:
                previous_at = at
            for entry in amendment.get("addedFiles") or []:
                if entry in known:
                    report.error("INV-24", f"{rel} 追加的 {entry} 已在范围内重复")
                known.add(entry)
        if match != "glob":
            wild = [p for p in known if "*" in str(p)]
            if wild:
                report.error("INV-26", f"{rel} match={match} 却含通配符条目 {wild}")
        # INV-25
        if meta.get("supersedes"):
            if meta.get("supersedeScope") is None:
                report.error("INV-25", f"{rel} 是重签发单但未声明 supersedeScope")
            elif meta.get("supersedeScope") in {"narrowed", "disjoint"} and not str(meta.get("supersedeScopeRationale") or "").strip():
                report.error("INV-25", f"{rel} 范围改为 {meta.get('supersedeScope')} 但缺 supersedeScopeRationale")

    print(f"  {'PASS' if report.section(before) else 'FAIL'}  任务单                         ({len(sheets)} 张，历史跳过 {skipped} 张)")

    # INV-28：索引声明的追加次数必须等于任务单条数
    by_id = {s.get("taskId"): s for s in sheets}
    for task in (index_data or {}).get("tasks") or []:
        if "scopeAmendmentCount" not in task:
            continue
        sheet = by_id.get(task.get("taskId"))
        if not sheet:
            continue
        actual = len((sheet.get("scope") or {}).get("amendments") or [])
        if task.get("scopeAmendmentCount") != actual:
            report.error(
                "INV-28",
                f"{task.get('taskId')} 索引 scopeAmendmentCount={task.get('scopeAmendmentCount')}，任务单实为 {actual}",
            )

    if alias_hits:
        sample = "，".join(alias_hits[:3])
        more = f" 等 {len(alias_hits)} 张" if len(alias_hits) > 3 else ""
        report.warn(
            "A5",
            f"{len(alias_hits)} 张任务单使用了历史档位别名（{sample}{more}）："
            "已按 gateProfileAliases 读时映射并计入，不计阻断；新单请直接用 fast / standard / full",
        )
    return sheets


def check_receipts(root: Path, manifest: dict[str, Any], report: AdapterReport) -> int:
    before = len(report.errors)
    directories = manifest.get("directories") or {}
    tolerance = parse_dt((manifest.get("legacyTolerance") or {}).get("receiptBefore"))
    required = ("gateResults", "scopeCheck", "contractChecks", "backlogItems", "deviationTable", "reviewVerdict")
    count = legacy = 0
    for path, data in load_receipts(root, directories):
        count += 1
        rel = _strip_dot(str(path.relative_to(root)))
        stamp = parse_dt(
            data.get("completedAt")
            or data.get("createdAt")
            or data.get("frozenAt")
            or data.get("generatedAt")
            or data.get("acceptanceAt")
        )
        if tolerance and stamp and stamp < tolerance:
            legacy += 1
            continue
        missing = [key for key in required if key not in data]
        if missing:
            report.error("A6", f"{rel} 缺回执必备组：{missing}")
        verdict = data.get("reviewVerdict")
        if verdict == "passed" and data.get("scopeCheck") not in (None, "in-scope"):
            report.error("A6", f"{rel} 判 passed 但 scopeCheck={data.get('scopeCheck')}")
    print(f"  {'PASS' if report.section(before) else 'FAIL'}  回执                           ({count} 份，历史跳过 {legacy} 份)")
    return count


def check_policies(registry: Registry, root: Path, manifest: dict[str, Any], report: AdapterReport, sheets: list[dict[str, Any]]) -> int:
    before = len(report.errors)
    tolerance = parse_dt((manifest.get("legacyTolerance") or {}).get("taskSheetBefore"))
    packs = manifest.get("policies") or []
    hits = 0
    evaluated = 0
    suppressed = 0
    for entry in packs:
        pack_path = root / str(entry.get("path") or "")
        if not pack_path.exists():
            report.error("A7", f"策略包不存在：{entry.get('path')}")
            continue
        pack = load_json(pack_path)
        for err in registry.validate("policy-pack", pack):
            report.error("A7", f"{entry.get('path')} 不满足 policy-pack：{err}")
        rules = pack.get("rules") or []
        rule_ids = {str(r.get("id")) for r in rules}
        exemptions = _active_exemptions(pack, entry, rule_ids, report)
        for rule in rules:
            matched = 0
            for sheet in sheets:
                created = parse_dt(sheet.get("createdAt"))
                if tolerance and created and created < tolerance:
                    continue
                if not policy_matches(rule, sheet):
                    continue
                evaluated += 1
                matched += 1
                problems = policy_violations(rule, sheet)
                if not problems:
                    continue
                hits += 1
                severity = rule.get("severity", "error")
                message = f"{sheet.get('taskId')} 命中 {rule.get('id')}：{rule.get('message')}（{'; '.join(problems)}）"
                exempt = exemptions.get(str(rule.get("id")))
                if exempt:
                    suppressed += 1
                    report.warn("A7", f"{message}｜已豁免至 {exempt.get('expiresAt')}（owner: {exempt.get('owner')}；理由：{exempt.get('reason')}）")
                elif severity == "error" and str(entry.get("severity") or "error") == "error":
                    report.error("A7", message)
                else:
                    report.warn("A7", message)
            if not matched:
                # 僵尸策略：声明了却从未匹配到任何任务单。规则没死，但也没在把关——这是静默失效的另一种形态。
                report.warn(
                    "A7",
                    f"{entry.get('path')} 的规则 {rule.get('id')} 从未匹配到任何任务单（僵尸策略）："
                    "要么 when 条件写错，要么它该被删掉",
                )
    print(
        f"  {'PASS' if report.section(before) else 'FAIL'}  策略断言                       "
        f"({len(packs)} 个包，{evaluated} 次求值，{hits} 次命中，{suppressed} 次被豁免抑制)"
    )
    return hits


def _active_exemptions(pack: dict[str, Any], entry: dict[str, Any], rule_ids: set[str], report: AdapterReport) -> dict[str, dict[str, Any]]:
    """策略豁免：必须有人负责、必须有到期日，过期按原级别阻断。

    「先豁免一下」是技术债最经典的入口：写一条豁免，然后没人记得它。
    所以这里只有两种豁免算数——带 owner 与 expiresAt 且尚未过期的。
    缺字段由 schema 先拦（policy-pack 1.1.0 起 required）；这里只管语义：
    引用不存在的规则、或者日期已过，都判 error——没有到期的豁免等于永久静音。
    """
    now = datetime.now(UTC)
    active: dict[str, dict[str, Any]] = {}
    for exempt in pack.get("exemptions") or []:
        rule_id = str(exempt.get("ruleId") or "")
        label = f"{entry.get('path')} 的豁免 {rule_id or '<空>'}"
        if rule_id not in rule_ids:
            report.error("A7", f"{label} 引用了包里不存在的规则——豁免一个不存在的规则只是自我安慰")
            continue
        expires = parse_dt(exempt.get("expiresAt"))
        if expires is None:
            report.error("A7", f"{label} 的 expiresAt 无法解析为时间——没有到期的豁免等于永久静音")
            continue
        if expires <= now:
            report.error("A7", f"{label} 已于 {exempt.get('expiresAt')} 过期：过期豁免按原级别阻断，请续期或销账")
            continue
        active[rule_id] = exempt
    return active


def policy_matches(rule: dict[str, Any], sheet: dict[str, Any]) -> bool:
    when = rule.get("when") or {}
    if when.get("taskType") and sheet.get("type") not in when["taskType"]:
        return False
    if when.get("contextId") and sheet.get("contextId") not in when["contextId"]:
        return False
    if when.get("riskClass") and (sheet.get("riskClass") or "R1") not in when["riskClass"]:
        return False
    if "hasSupersedes" in when:
        if bool(sheet.get("supersedes")) != bool(when["hasSupersedes"]):
            return False
    touches = when.get("scopeTouches")
    if touches:
        scope = sheet.get("scope") if isinstance(sheet.get("scope"), dict) else {}
        entries = list(scope.get("files") or [])
        for amendment in scope.get("amendments") or []:
            if isinstance(amendment, dict):
                entries.extend(amendment.get("addedFiles") or [])
        if not any(glob_match(pattern, entry) or glob_match(pattern, entry + "/x") for pattern in touches for entry in entries):
            return False
    return True


def policy_violations(rule: dict[str, Any], sheet: dict[str, Any]) -> list[str]:
    require = rule.get("require") or {}
    scope = sheet.get("scope") if isinstance(sheet.get("scope"), dict) else {}
    match = scope.get("match") or "prefix"
    entries = list(scope.get("files") or [])
    for amendment in scope.get("amendments") or []:
        if isinstance(amendment, dict):
            entries.extend(amendment.get("addedFiles") or [])
    problems: list[str] = []
    for item in require.get("scopeMustInclude") or []:
        pattern = item.get("pattern") if isinstance(item, dict) else str(item)
        if not pattern:
            continue
        if not any(scope_covers(entry, match, pattern) for entry in entries):
            problems.append(f"scope 未覆盖 {pattern}")
    gates = [str(g.get("command") or "") for g in sheet.get("gates") or [] if isinstance(g, dict)]
    for needle in require.get("gatesMustInclude") or []:
        if not any(needle in command for command in gates):
            problems.append(f"门禁缺 {needle}")
    for dotted in require.get("fieldsMustBePresent") or []:
        value = dotted_get(sheet, dotted)
        if value in (None, "", [], {}):
            problems.append(f"缺 {dotted}")
    floor = require.get("riskClassAtLeast")
    if floor:
        actual = sheet.get("riskClass") or "R1"
        if RISK_RANK.get(actual, -1) < RISK_RANK.get(floor, 0):
            problems.append(f"riskClass {actual} 低于下限 {floor}")
    return problems


# ---------------------------------------------------------------- 入口


GUARD_REGISTRY = FRAMEWORK_ROOT / "conformance/guard-registry.json"


def level_map() -> dict[str, str]:
    """A 码的强制级别（must / should / may），真相源是护栏注册表里 V15 的 levels。

    为什么级别要进注册表而不是写死在这里：级别决定「红了能不能合」——
    它是接入方要不要改代码的依据，属于契约面，不属于实现细节。
    """
    try:
        data = load_json(GUARD_REGISTRY)
    except (OSError, ValueError):
        return {}
    entry = next((g for g in data.get("guards") or [] if g.get("id") == "V15"), None)
    return dict((entry or {}).get("levels") or {})


# 机器判不了、但结论离开它就是空头支票的几件事。报告里必须显式列出，不许假装全自动。
MANUAL_CHECKS: list[dict[str, str]] = [
    {
        "id": "M1",
        "question": "远端分支保护是否真的开启，且覆盖到本次改动的目标分支？",
        "why": "A8 只能读到 workflow 文本；保护规则是否覆盖该分支、是否被临时关闭，只有平台侧能看到。",
    },
    {
        "id": "M2",
        "question": "门禁失败时是否真的阻止合并，而不是只发一条通知？",
        "why": "required check 与「跑完挂着」在文本上几乎一样，只有一次真实失败能证明。",
    },
    {
        "id": "M3",
        "question": "策略包里的阈值（风险下限、范围完整性、字段存在性）是否仍与业务口径一致？",
        "why": "策略包是接入方自己写的断言，机器只能执行它，不能判断它是不是还该这么写。",
    },
    {
        "id": "M4",
        "question": "legacyTolerance 是否仍只覆盖历史数据，没有被用来盖住新问题？",
        "why": "容忍区间是时间切片，机器只能比对时间，不能判断「这条历史债该不该已经还完」。",
    },
]


def check_role_bindings(manifest: dict[str, Any], report: AdapterReport) -> None:
    """A9：角色与实际执行方。

    「验收的人不能是干活的人」这条规则此前只在 `docs/roles.md` 里——人读得懂，机器判不了，
    于是它在每个真实接入仓都退化成了「大家应该都会遵守」。声明 roleBindings 之后它变成可判的：

      - 同一角色不得登记两个执行方（有歧义时没人能说清是谁的责任）；
      - executor 与 reviewer 是同一方时，必须显式 `separationOfDuty: waived` 并给 waiver（谁批的、为什么）。

    不声明不阻断：2.6.1 的教训是「新规则直接卡住存量」会把接入方逼成改数据。
    所以缺席只留一条 warn——它会在报告里一直显示，直到接入方真的把它填上。
    """
    before = len(report.errors)
    bindings = manifest.get("roleBindings")
    if bindings is None:
        report.warn("A9", "清单未声明 roleBindings：执行方与验收方是不是同一方，机器判不了（2.8.0 起可声明，见 adapters/README §3.6）")
        report.section(before)  # 「没声明」也要计一段：否则检查项总数会随声明与否漂移
        print("  SKIP  角色分离                       (未声明 roleBindings)")
        return

    seen: dict[str, str] = {}
    for entry in bindings:
        role = str(entry.get("role") or "")
        executor = str(entry.get("executor") or "")
        if role in seen:
            report.error("A9", f"角色 {role} 登记了两个执行方：{seen[role]} 与 {executor}——同一角色只能有一个主责方")
            continue
        seen[role] = executor

    executor_side = seen.get("executor")
    reviewer_side = seen.get("reviewer")
    if executor_side and reviewer_side and executor_side == reviewer_side:
        reviewer = next((b for b in bindings if b.get("role") == "reviewer"), {})
        waiver = reviewer.get("waiver") or {}
        waived = reviewer.get("separationOfDuty") == "waived" and bool(waiver.get("reason")) and bool(waiver.get("approvedBy"))
        report.ok(
            "A9",
            f"执行方与验收方同为 {executor_side}，但 reviewer 没有显式 separationOfDuty: waived 与 waiver"
            "（谁批的、为什么）——单人开发可以这样填，但不能默认这样",
            waived,
        )
    print(f"  {'PASS' if report.section(before) else 'FAIL'}  角色分离                       ({len(seen)} 个角色已绑定)")


def check_policy_anchors(root: Path, manifest: dict[str, Any], report: AdapterReport) -> None:
    """A10：任务单引用的规则锚点还在不在。

    锚点的失效方式很安静：规则文件没动，但被引用的那句话被改写了、删了，或者文件搬了家。
    人读「见 docs/x.md#§3」看不出问题，机器一查就知道那段文本已经不存在。

    同样是不声明不阻断：`policyAnchors` 是可选声明，缺席只留 warn。
    """
    before = len(report.errors)
    anchors = manifest.get("policyAnchors")
    if anchors is None:
        report.warn("A10", "清单未声明 policyAnchors：任务单引用的规则锚点是否仍然指向真内容，机器判不了（2.8.0 起可声明）")
        report.section(before)
        print("  SKIP  规则锚点                       (未声明 policyAnchors)")
        return

    verified = 0
    for entry in anchors:
        rel_file = str(entry.get("file") or "")
        anchor = str(entry.get("anchor") or "")
        path = root / rel_file
        if not path.is_file():
            report.error("A10", f"锚点 {anchor!r} 指向的规则文件不存在：{rel_file}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if report.ok("A10", f"{rel_file} 里找不到锚点 {anchor!r}——条款被改写或删掉了，引用随之悬空", anchor in text):
            verified += 1
    print(f"  {'PASS' if report.section(before) else 'FAIL'}  规则锚点                       ({len(anchors)} 条锚点，{verified} 条可达)")


def check_ci(root: Path, manifest: dict[str, Any], report: AdapterReport) -> None:
    """A8：门禁是否真的挂在 CI 上。

    这条对应 N3——一次性接入不等于运行时合规。接入 Agent 最容易交付的一句话是
    「已挂 CI」，而这句话在文本上看不出来真假。判据只能落到文件：
    清单里声明 workflow 路径 -> 文件存在 -> 文件里真的调用了校验命令 -> 没有吞掉失败。
    """
    before = len(report.errors)
    ci = (manifest.get("conformance") or {}).get("ci")
    if not isinstance(ci, dict) or not ci.get("workflowPath"):
        report.error(
            "A8",
            "清单未声明 conformance.ci.workflowPath：无法证明门禁常驻（一次性接入 ≠ 运行时合规）",
        )
        return
    workflow = root / str(ci["workflowPath"])
    if not workflow.is_file():
        report.error("A8", f"清单声明的 workflow 不存在：{ci['workflowPath']}")
        return
    text = workflow.read_text(encoding="utf-8", errors="replace")
    code = _yaml_code(text)
    command = str(ci.get("command") or "run_adapter")
    report.ok("A8", f"{ci['workflowPath']} 未调用 {command}：「已挂 CI」必须能被文件证明", command in code)
    # 吞失败只看**跑这条命令的那个 job**：一个 workflow 里常有别的非阻断 job
    # （拼写检查、变更记录之类），它们挂 continue-on-error 是设计，不是门禁形同虚设。
    # 全文件扫会把「别的 job 非阻断」误报成「门禁吞失败」——判据要指准对象。
    # 找不到对应 job（命令写在 workflow 之外、或结构 unusual）时退回全文件判定：保守。
    gate_block = _job_block_for(code, command)
    scope = gate_block if gate_block is not None else code
    scope_label = "跑门禁的 job" if gate_block is not None else "整个 workflow"
    swallow = "continue-on-error: true" in scope or "|| true" in scope
    report.ok(
        "A8",
        f"{ci['workflowPath']} 的{scope_label}存在吞掉失败的写法（continue-on-error / || true），门禁形同虚设",
        not swallow,
    )
    if report.section(before):
        print(f"  PASS  CI 挂载（A8）                ({ci['workflowPath']} 调用 {command})")


def _job_block_for(code: str, command: str) -> str | None:
    """找出包含该命令的 job 块（YAML 里 `jobs:` 下的两空格缩进键）。

    找不到就返回 None —— 调用方退回全文件判定（保守）。
    """
    lines = code.splitlines()
    start = None
    for index, line in enumerate(lines):
        if re.match(r"^jobs:\s*$", line):
            start = index + 1
            break
    if start is None:
        return None
    blocks: list[list[str]] = []
    current: list[str] | None = None
    for line in lines[start:]:
        if re.match(r"^  [A-Za-z0-9_.\-]+:\s*$", line):
            current = [line]
            blocks.append(current)
        elif re.match(r"^[A-Za-z0-9_.\-]+:", line):
            # 下一个顶层键（jobs 段结束）
            current = None
        elif current is not None:
            current.append(line)
    for block in blocks:
        if any(command in line for line in block):
            return "\n".join(block)
    return None


def _yaml_code(text: str) -> str:
    """去掉 YAML 注释后的正文。

    A8 此前直接在原始文本里找 `continue-on-error: true`，于是**在注释里解释这个模式**
    也会被判成吞失败——一次实测里，workflow 头顶的说明文字写了「full.yml 里有个按设计
    非阻断的步骤（continue-on-error: true）」，门禁当场把这段解释判成违规。

    注释不参与执行，写在注释里的话既不是证据也不是违规。所以判据只认正文：
    行首 `#` 与行尾 ` #...` 一律剥掉。宁可漏掉「写在注释里但其实是真违规」的情况
    ——那种情况本身不成立：注释不会执行。
    """
    lines = []
    for raw in text.splitlines():
        stripped = re.sub(r"(^|\s)#.*$", "", raw)
        lines.append(stripped)
    return "\n".join(lines)


def partition(report: AdapterReport, level: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """按级别劈成「阻断」与「建议」两类。

    level=must：只有 must 级错误阻断合并（TCK 的 --level must 语义）；
    level=all ：所有级别都阻断（发布前的严格档）。
    """
    levels = level_map()
    blocking: list[tuple[str, str]] = []
    advisory: list[tuple[str, str]] = []
    for code, message in report.errors:
        if levels.get(code, "must") == "must" or level == "all":
            blocking.append((code, message))
        else:
            advisory.append((code, message))
    return blocking, advisory


def _esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_junit(path: Path, report: AdapterReport, blocking: list[tuple[str, str]], advisory: list[tuple[str, str]], manifest_path: Path, root: Path) -> None:
    """JUnit XML：让接入仓用现成的 CI 界面显示结论，不必自建解析。"""
    levels = level_map()
    cases: list[str] = []
    total = 0
    failures = 0
    for code in sorted(levels, key=lambda c: (len(c), c)):
        total += 1
        errs = [m for c, m in blocking if c == code]
        fails = [m for c, m in advisory if c == code]
        body = ""
        if errs:
            failures += 1
            body = f'<failure message="{_esc(errs[0])}">{_esc(chr(10).join(errs))}</failure>'
        elif fails:
            body = f'<system-out>SHOULD 级问题（不阻断）：{_esc(chr(10).join(fails))}</system-out>'
        name = f"{code} [{levels[code]}]"
        cases.append(f'    <testcase classname="acf.adapter" name="{_esc(name)}">{body}</testcase>')
    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<testsuite name="acf-adapter-conformance" tests="{total}" failures="{failures}">',
        f'    <properties><property name="manifest" value="{_esc(manifest_path)}"/><property name="root" value="{_esc(root)}"/></properties>',
        *cases,
        "</testsuite>",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(xml), encoding="utf-8", newline="\n")


def write_html(path: Path, report: AdapterReport, blocking: list[tuple[str, str]], advisory: list[tuple[str, str]], manifest_path: Path, root: Path) -> None:
    """人读报告：结论在上，逐条证据在中，机器判不了的部分在最后。"""
    levels = level_map()
    status = "PASS" if not blocking else "FAIL"
    rows = []
    for code in sorted(levels, key=lambda c: (len(c), c)):
        errs = [m for c, m in blocking if c == code]
        warns = [m for c, m in advisory if c == code]
        state = "FAIL" if errs else ("WARN" if warns else "PASS")
        detail = "".join(f"<li>{_esc(m)}</li>" for m in errs + warns) or "<li>—</li>"
        rows.append(
            f"<tr class='{state.lower()}'><td>{code}</td><td>{levels[code]}</td><td>{state}</td><td><ul>{detail}</ul></td></tr>"
        )
    manual = "".join(f"<li><b>{m['id']}</b> {_esc(m['question'])}<br><small>{_esc(m['why'])}</small></li>" for m in MANUAL_CHECKS)
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>ACF 适配层合规报告</title>
<style>
body{{font:14px/1.6 -apple-system,Segoe UI,Roboto,sans-serif;margin:2rem;color:#1a1a1a}}
h1{{font-size:1.4rem;margin:0 0 .5rem}} .meta{{color:#666;font-size:.85rem}}
.badge{{display:inline-block;padding:.15rem .6rem;border-radius:4px;color:#fff;font-weight:600}}
.pass{{background:#1a7f37}} .fail{{background:#cf222e}} .warn{{background:#9a6700}}
table{{border-collapse:collapse;width:100%;margin:1rem 0}} th,td{{border:1px solid #d0d7de;padding:.5rem;text-align:left;vertical-align:top}}
th{{background:#f6f8fa}} tr.fail td{{background:#fff5f5}} tr.pass td{{background:#f6fff8}}
ul{{margin:0;padding-left:1.1rem}} small{{color:#666}}
</style></head><body>
<h1>ACF 适配层合规报告</h1>
<p><span class="badge {'pass' if status == 'PASS' else 'fail'}">{status}</span>
<span class="meta">检查项 {report.checks} ｜ 阻断 {len(blocking)} ｜ 建议 {len(advisory)}</span></p>
<p class="meta">清单：{_esc(manifest_path)}<br>仓库根：{_esc(root)}</p>
<table><thead><tr><th>错误码</th><th>级别</th><th>结论</th><th>明细</th></tr></thead><tbody>
{''.join(rows)}
</tbody></table>
<h2>需人工核验（全自动通过 ≠ 完全合规）</h2>
<ul>{manual}</ul>
</body></html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8", newline="\n")


def check_general_invariants(
    registry: Registry,
    root: Path,
    manifest: dict[str, Any],
    report: AdapterReport,
) -> int:
    """通用不变量：对接入仓数据面跑框架的全量 INV-01…32。

    为什么必须有这一段：接入仓此前普遍自带一套手写判据（自研 `validate` 脚本），
    与框架的判据**各写各的**。后果是同一批数据在两个闸门下结论相反——
    仓内按旧契约判绿，框架按当前契约判红，而两边都说自己合规。

    这段的判据**只有一份**，就是 `checks.invariants()`（框架仓内那份）。
    `checks.invariants` 是通用的：它只吃 `Facts` 结构，不依赖框架仓自己的路径，
    所以可以直接喂接入仓的数据面。接入仓自研的判据复刻因此可以被删除，
    而覆盖不会减少——这正是「判据单一来源」的技术前提。

    事实面从清单声明的目录装载：任务单 / 回执 / 状态索引 / 事件日志。
    装载不到的（例如目录名不叫 task-sheet、frontmatter 无 contractRef）
    不静默跳过——装载失败本身就是一条要报的结论。
    """
    before = len(report.errors)
    directories = manifest.get("directories") or {}
    state_plane = manifest.get("statePlane") or {}

    facts = Facts()
    loaded = 0
    tolerance = manifest.get("legacyTolerance") or {}
    sheet_before = parse_dt(tolerance.get("taskSheetBefore"))
    receipt_before = parse_dt(tolerance.get("receiptBefore"))

    # 任务单：复用 A5 的装载口径（同一套 glob 与解析），否则两阶段看到的事实面不同，
    # 就会出现「A5 说 111 张、通用不变量说 1852 张」这种自相矛盾的数字——
    # 而多出来的那些根本不是任务单，是记录包里的其他 Markdown。
    sheet_dir = str(directories.get("taskSheets") or "")
    if sheet_dir:
        pattern = str(directories.get("taskSheetGlob") or "task-sheet*.md")
        sheets = []
        for meta, _err in (
            load_sheet(path) for path in iter_task_sheets(root, sheet_dir, pattern)
        ):
            if not meta:
                continue
            # 切点之前的历史单据不进事实面：与 A5 的「历史跳过」口径一致。
            # 在装载处过滤而不是事后按错误码筛，是因为后者每加一条判据就要改一次白名单，
            # 漏改的那条会让历史债被当成新事实阻断（或反过来）。
            if sheet_before:
                created = parse_dt(meta.get("createdAt"))
                if created and created < sheet_before:
                    continue
            sheets.append(meta)
        facts.sheets.extend(sheets)
        loaded += 1

    # 回执：复用 A6 的装载口径（按必备组识别回执，而不是按扩展名猜）
    receipts = load_receipts(root, directories)
    kept_receipts = []
    for _path, data in receipts:
        if receipt_before:
            stamp = parse_dt(
                data.get("completedAt")
                or data.get("createdAt")
                or data.get("frozenAt")
                or data.get("generatedAt")
            )
            if stamp and stamp < receipt_before:
                continue
        kept_receipts.append(data)
    if receipts:
        facts.receipts.extend(kept_receipts)
        loaded += 1

    # 状态索引与事件日志：直接读清单声明的那两个文件
    index_rel = state_plane.get("index") or directories.get("stateIndex")
    if index_rel:
        path = root / str(index_rel)
        if not path.exists():
            report.error("A11", f"状态索引路径不存在：{_strip_dot(str(path.relative_to(root)))}")
        else:
            try:
                facts.indexes.append(load_json(path))
                loaded += 1
            except (OSError, ValueError) as exc:
                report.error("A11", f"状态索引装载失败：{exc}")
    journal_rel = state_plane.get("journal") or directories.get("stateJournal")
    if journal_rel:
        path = root / str(journal_rel)
        if not path.exists():
            report.error("A11", f"事件日志路径不存在：{_strip_dot(str(path.relative_to(root)))}")
        else:
            try:
                events = load_journal(path)
            except (OSError, ValueError) as exc:
                report.error("A11", f"事件日志装载失败：{exc}")
            else:
                # 分段归档：归档段与当前 journal 是**同一条逻辑日志**，不接进来就重建不出
                # 早期任务，INV-15 会把「投影器读不全」误报成「索引被手改」。
                # 段按段内首条 eventSeq 升序接在前面；段内顺序原样保留（乱序要由 INV-16 报）。
                segments: list[tuple[int, list[dict[str, Any]]]] = []
                for pattern in state_plane.get("journalSegments") or []:
                    for segment_path in sorted(root.glob(str(pattern))):
                        try:
                            segment_events = load_journal(segment_path)
                        except (OSError, ValueError) as exc:
                            report.error(
                                "A11",
                                f"归档日志段装载失败：{_strip_dot(str(segment_path.relative_to(root)))}：{exc}",
                            )
                            continue
                        first_seq = next(
                            (e["eventSeq"] for e in segment_events if isinstance(e.get("eventSeq"), int)),
                            0,
                        )
                        segments.append((first_seq, segment_events))
                for _first_seq, segment_events in sorted(segments, key=lambda item: item[0]):
                    events = segment_events + events
                facts.journals.append((_strip_dot(str(path.relative_to(root))), events))
                loaded += 1

    if not loaded:
        report.error("A11", "清单未声明任何可装载的数据面路径（任务单 / 回执 / 索引 / 事件日志）")
        print("  FAIL  通用不变量                       (无可装载的数据面)")
        return 0

    findings = checks.invariants(registry, facts)
    findings, exempted = _apply_tolerance(findings, manifest, facts)

    for code, message in findings:
        report.error(code, message)
    # 豁免不等于隐藏：被切点放过的命中照样进报告的 warnings 一栏。
    # 静默丢弃会让「存量债」在报告上消失——台账上就只剩一个绿灯，
    # 而没人知道这个绿灯是靠多少条历史债换来的。
    for code, message in exempted:
        report.warn(code, f"（历史切点豁免·不阻断）{message}")

    counts: dict[str, int] = {}
    for code, _ in findings:
        counts[code] = counts.get(code, 0) + 1
    summary = "、".join(f"{k} {v}" for k, v in sorted(counts.items())) or "无"
    exempted_note = f"；切点豁免 {len(exempted)} 条（计入 warnings）" if exempted else ""
    print(
        f"  {'PASS' if report.section(before) else 'FAIL'}  通用不变量                       "
        f"（任务单 {len(facts.sheets)} 张、回执 {len(facts.receipts)} 份、索引 {len(facts.indexes)} 份、"
        f"事件日志 {len(facts.journals)} 条；命中：{summary}{exempted_note}）"
    )
    return len(findings)


def _apply_tolerance(
    findings: list[tuple[str, str]],
    manifest: dict[str, Any],
    facts: Facts,
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """把历史存量从通用不变量的命中里分出去。

    返回 `(仍然阻断的命中, 被切点豁免的命中)`。豁免的那部分**不丢弃**——
    它们进报告的 warnings 一栏，让存量债保持可见。

    三层切点，口径各不相同：

    1. **事实类型切点**（`taskSheetBefore` / `receiptBefore`）：在**装载阶段**生效——
       切点前的任务单 / 回执根本不进事实面。与 A5 / A6 完全一致。

    2. **事件序号切点**（`verdictBefore`）：事件是 append-only 历史流，切点按
       `eventSeq` 划，无法在装载时按对象剔除，只能在命中后按事件标识回查。

    3. **判据切点**（`invariantSince`）：按 INV 编号声明「这条判据从何时起对我强制」。
       这层的存在是因为**新判据加进来时，接入方的存量数据必然被判死**——
       2.5.0 加的 INV-29（终审）/ INV-30（模型身份）/ INV-32（档位下限），
       对一个早已存在的仓来说等于「历史单据今天突然不合规」。
       统一切点表达不了这件事：同一批事实里 INV-01 早就在管，INV-32 刚加管，
       一个时间点切不开。按判据切才说得清「老事实适用老判据，新事实适用新判据」。

    没声明 `invariantSince` 时，判定口径与此前完全一致（按框架默认口径全量判定）；
    唯一的差别是：被切点豁免的命中会进报告的 warnings 一栏，不再静默消失。
    """
    tolerance = manifest.get("legacyTolerance") or {}
    verdict_before = tolerance.get("verdictBefore")
    invariant_since = tolerance.get("invariantSince") or {}

    kept: list[tuple[str, str]] = []
    exempted: list[tuple[str, str]] = []
    for code, message in findings:
        if code == "INV-27" and verdict_before is not None:
            if _event_seq_before(message, facts, int(verdict_before)):
                exempted.append((code, message))
                continue
        if code in invariant_since and _fact_before(message, facts, invariant_since[code]):
            exempted.append((code, message))
            continue
        kept.append((code, message))
    return kept, exempted


def _fact_before(message: str, facts: Facts, cutoff: str) -> bool:
    """判断一条命中所涉及的事实是否早于该判据的生效切点。

    命中消息里带任务标识（如 `AF-962`），按标识回查它的事实时间。
    查不到时间时**不豁免**——宁可多拦一条，也不把新事实误判成历史债。

    时间的来源有四处，缺一不可：

    1. 任务单的 `createdAt`；
    2. 回执自己的时间字段；
    3. 状态索引里该任务的 `createdAt`；
    4. 事件日志里该任务的 `created` 事件时间。

    第 4 条是补洞用的：**回执契约本身没有时间字段**（`receipt` 的必填项里没有任何
    时间项，这是契约现状，不是接入方的问题）。只靠 1 与 2 的话，回执类命中
    （门禁证据占位、结论未声明并行产物等）永远回查不到时间，于是永远无法豁免——
    判据级切点对回执就等于没有。
    """
    when = parse_dt(cutoff)
    if when is None:
        return False
    task_ids = set(re.findall(r"\b[A-Z]{2,}-\d+\b", message))
    if not task_ids:
        return False

    times: list[datetime] = []
    for sheet in facts.sheets:
        if str(sheet.get("taskId") or "") in task_ids:
            created = parse_dt(sheet.get("createdAt"))
            if created:
                times.append(created)
    for receipt in facts.receipts:
        if str(receipt.get("taskId") or "") in task_ids:
            stamp = parse_dt(
                receipt.get("completedAt")
                or receipt.get("createdAt")
                or receipt.get("frozenAt")
                or receipt.get("generatedAt")
            )
            if stamp:
                times.append(stamp)
    for index in facts.indexes:
        for entry in index.get("tasks") or []:
            if str(entry.get("taskId") or "") in task_ids:
                created = parse_dt(entry.get("createdAt"))
                if created:
                    times.append(created)
    for _origin, events in facts.journals:
        for event in events:
            if event.get("type") != "created":
                continue
            if str(event.get("taskId") or "") not in task_ids:
                continue
            created = parse_dt(event.get("at"))
            if created:
                times.append(created)
    if not times:
        return False
    return all(t < when for t in times)


def _event_seq_before(message: str, facts: Facts, before_seq: int) -> bool:
    """判断一条 INV-27 命中是否落在历史容忍区间内。

    命中消息里带事件标识（形如 `EV-3893`），按标识回查它的 eventSeq。
    查不到时保守放过：宁可少拦一条，也不把新事实误判成历史债。
    """
    for _origin, events in facts.journals:
        for event in events:
            event_id = str(event.get("eventId") or "")
            if event_id and event_id in message:
                seq = event.get("eventSeq")
                return isinstance(seq, int) and seq <= before_seq
    return False


def _merge_facts(target: Facts, part: Facts) -> None:
    """把一份 Facts 并进另一份（字段逐一追加，不覆盖）。"""
    target.sheets.extend(part.sheets)
    target.receipts.extend(part.receipts)
    target.indexes.extend(part.indexes)
    target.journals.extend(part.journals)
    target.escalations.extend(part.escalations)
    target.approvals.extend(part.approvals)
    target.packages.extend(part.packages)
    target.audits.extend(part.audits)
    target.protocol_views.extend(part.protocol_views)
    target.sessions.extend(part.sessions)
    target.agent_cards.extend(part.agent_cards)
    target.handovers.extend(part.handovers)
    target.model_identities.extend(part.model_identities)


def evaluate(manifest_path: Path, root: Path, since: datetime | None = None, level: str = "must") -> AdapterReport:
    registry = Registry.load()
    report = AdapterReport()
    manifest = load_json(manifest_path)
    print("ACF adapter conformance")
    print(f"清单：{manifest_path}")
    print(f"仓库：{root}")
    print(f"框架：{registry.versions.get('framework', {}).get('version')}")
    print(f"级别：{level}（must 级错误才阻断合并；--level all 全阻断）")
    print()

    check_manifest_shape(registry, manifest, report)
    if any(code == "A1" for code, _ in report.errors):
        return report  # 清单形状不对，后续无法定位事实

    check_framework_range(registry, manifest, report)
    stats = check_journal(registry, root, manifest, report, since)
    index_data = check_index(registry, root, manifest, report)
    sheets = check_sheets(registry, root, manifest, report, index_data)
    check_receipts(root, manifest, report)
    check_general_invariants(registry, root, manifest, report)
    check_policies(registry, root, manifest, report, sheets)
    check_role_bindings(manifest, report)
    check_policy_anchors(root, manifest, report)
    check_ci(root, manifest, report)

    blocking, advisory = partition(report, level)
    print()
    print(f"事件/结论：{stats['events']} 条事件，严格校验结论 {stats['strict_verdict']} 条，历史容忍 {stats['legacy_verdict']} 条")
    print(f"总计：检查项 {report.checks}，阻断 {len(blocking)}，建议 {len(advisory)}，warn {len(report.warnings)}")
    for code, message in report.warnings[:10]:
        print(f"  WARN [{code}] {message}")
    for code, message in advisory[:10]:
        print(f"  SHOULD [{code}] {message}")
    if blocking:
        for code, message in blocking[:15]:
            print(f"  ERROR [{code}] {message}")
        if len(blocking) > 15:
            print(f"  …… 其余 {len(blocking) - 15} 条 error 略")
        print("结果：FAIL（must 级事实必须合规；历史债务按清单 legacyTolerance 单独计数）")
    else:
        print("结果：PASS（清单可解析、事件结论齐备、任务单与索引自洽、策略断言无阻断项、CI 挂载可证）")
    print()
    print(f"需人工核验 {len(MANUAL_CHECKS)} 项（报告里单列，不并入自动结论）：")
    for item in MANUAL_CHECKS:
        print(f"  {item['id']} {item['question']}")
    report.blocking = blocking  # type: ignore[attr-defined]
    report.advisory = advisory  # type: ignore[attr-defined]
    return report


def _git(root: Path, *args: str) -> str | None:
    """在 root 内跑一条 git 命令，失败一律返回 None。

    失败是正常情形（导出目录、CI 浅克隆、无 git 环境），不能因此打断校验；
    但它必须体现为「出生证明缺失」，由台账侧拒绝进榜，而不是被默认值蒙混过去。
    """
    try:
        out = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip() or None


def _repo_from_remote(url: str | None) -> str | None:
    """把常见远端写法归一成 owner/name。

    支持 `https://host/owner/name(.git)`、`git@host:owner/name(.git)`、
    `ssh://git@host/owner/name(.git)`；多级路径（自建 GitLab 子组）取最后两段。
    """
    if not url:
        return None
    tail = url.rstrip("/")
    if tail.endswith(".git"):
        tail = tail[:-4]
    tail = tail.split("://", 1)[-1]
    tail = tail.split(":", 1)[-1] if "@" in tail else tail
    tail = tail.replace("\\", "/").strip("/")
    parts = [p for p in tail.split("/") if p and p not in ("scm",)]
    if len(parts) < 3:
        return None
    return f"{parts[-2]}/{parts[-1]}"


def subject_digests(root: Path, manifest_path: Path) -> list[dict[str, str]]:
    """被检对象的摘要（SLSA 的 subject）：报告说的是「这些内容」，而不只是「这个提交」。

    为什么需要它：`provenance.commit` 只证明「报告是在某个提交上生成的」，
    不证明「报告描述的就是那个提交的内容」。工作区被改过、stash 没清、构建产物漂移，
    报告依然合法——台账上看不出区别。摘要把这句话从「我说是这个提交」升级成「我证明是这个内容」。

    摘要面只覆盖**判定所依据的事实**（清单 / 事件日志 / 状态索引 / 任务单），
    不覆盖全部源码：门禁读什么，就证明什么。
    """
    import hashlib

    out: list[dict[str, str]] = []

    def add(name: str, path: Path) -> None:
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            return
        out.append({"name": name, "sha256": digest})

    add(f"manifest:{manifest_path.name}", manifest_path)
    try:
        manifest = load_json(manifest_path)
    except (OSError, ValueError):
        return out
    state_plane = manifest.get("statePlane") or {}
    directories = manifest.get("directories") or {}
    for key, name in (("journal", "state:journal"), ("index", "state:index")):
        rel = state_plane.get(key) or directories.get(f"state{key.capitalize()}")
        if rel:
            add(name, root / str(rel))
    sheet_dir = root / str(directories.get("taskSheets") or ".")
    pattern = str(directories.get("taskSheetGlob") or "task-sheet*.md")
    # 按文件名排序后逐个摘要：结果与文件系统枚举顺序无关，同一输入永远得到同一份 subject
    for path in sorted(sheet_dir.glob(pattern)):
        if path.is_file():
            add(f"task-sheet:{path.name}", path)
    return out


def provenance(root: Path, repo: str | None = None, commit: str | None = None) -> dict[str, str]:
    """报告出生证明：谁、在哪个提交、按哪个框架版本判的。

    台账靠这三项去重与定位；缺任何一项的报告会被 collect_reports 拒绝进榜——
    没有出生证明的「通过」无法区分是哪个仓、哪个版本、哪次提交，混进看板就是噪声。
    """
    repo = repo or _repo_from_remote(_git(root, "remote", "get-url", "origin"))
    commit = commit or _git(root, "rev-parse", "HEAD")
    data: dict[str, str] = {}
    if repo:
        data["repo"] = repo
    if commit and re.fullmatch(r"[0-9a-fA-F]{7,40}", commit):
        data["commit"] = commit.lower()
    try:
        versions = json.loads((FRAMEWORK_ROOT / "schemas/versions.json").read_text(encoding="utf-8"))
        framework = ((versions.get("framework") or {}).get("version") or "").strip()
        if framework:
            data["frameworkVersion"] = framework
    except (OSError, ValueError):
        pass
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ACF 适配层合规校验")
    parser.add_argument("--manifest", required=True, help="adapter-manifest 清单路径")
    parser.add_argument("--root", default=".", help="接入仓根目录（默认当前目录）")
    parser.add_argument("--since", default=None, help="只校验该时间之后的变更（ISO 8601）")
    parser.add_argument("--level", choices=("must", "all"), default="must", help="must：只让 must 级错误阻断合并（默认）；all：所有级别都阻断")
    parser.add_argument("--report-only", action="store_true", help="只出报告，不因 error 返回非零")
    parser.add_argument("--report-json", default=None, metavar="PATH", help="机读报告（CI 归档 / 回传同一形状）")
    parser.add_argument("--report-junit", default=None, metavar="PATH", help="JUnit XML（供 CI 界面直接展示）")
    parser.add_argument("--report-html", default=None, metavar="PATH", help="人读 HTML 报告")
    parser.add_argument("--repo", default=None, metavar="OWNER/NAME", help="报告归属仓（默认从 root 的 git origin 推断）")
    parser.add_argument("--commit", default=None, metavar="SHA", help="被校验的提交（默认取 root 的 git HEAD）")
    args = parser.parse_args(argv)
    since = parse_dt(args.since) if args.since else None
    manifest_path = Path(args.manifest)
    root = Path(args.root)
    report = evaluate(manifest_path, root, since, args.level)
    blocking = getattr(report, "blocking", report.errors)
    advisory = getattr(report, "advisory", [])
    exit_code = 0 if args.report_only or not blocking else 1
    if args.report_json:
        payload = {
            "tool": "acf-adapter-conformance",
            "reportVersion": "1.2.0",
            "generatedAt": datetime.now(UTC).isoformat(timespec="seconds"),
            "manifest": str(manifest_path),
            "root": str(root),
            "level": args.level,
            "provenance": {
                **provenance(root, args.repo, args.commit),
                "subject": subject_digests(root, manifest_path),
            },
            "checks": report.checks,
            "blocking": len(blocking),
            "advisory": len(advisory),
            "warnings": len(report.warnings),
            "result": "PASS" if exit_code == 0 else "FAIL",
            "exitCode": exit_code,
            "blocking_detail": [{"code": code, "message": message} for code, message in blocking],
            "advisory_detail": [{"code": code, "message": message} for code, message in advisory],
            "warnings_detail": [{"code": code, "message": message} for code, message in report.warnings],
            "manualChecks": MANUAL_CHECKS,
            "note": "全自动通过不等于完全合规：manualChecks 必须由人（或平台侧）逐条确认。",
        }
        out = Path(args.report_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"结构化报告：{out}")
    if args.report_junit:
        out = Path(args.report_junit)
        write_junit(out, report, blocking, advisory, manifest_path, root)
        print(f"JUnit 报告：{out}")
    if args.report_html:
        out = Path(args.report_html)
        write_html(out, report, blocking, advisory, manifest_path, root)
        print(f"HTML 报告：{out}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
