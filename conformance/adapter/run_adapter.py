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
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

FRAMEWORK_ROOT = Path(__file__).resolve().parents[2]
if str(FRAMEWORK_ROOT) not in sys.path:  # 作为脚本直跑时补路径
    sys.path.insert(0, str(FRAMEWORK_ROOT))

from conformance.acf_core import Registry, load_frontmatter, load_journal, load_json  # noqa: E402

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
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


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
        actual = len(((sheet.get("scope") or {}).get("amendments") or []))
        if task.get("scopeAmendmentCount") != actual:
            report.error(
                "INV-28",
                f"{task.get('taskId')} 索引 scopeAmendmentCount={task.get('scopeAmendmentCount')}，任务单实为 {actual}",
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
    for entry in packs:
        pack_path = root / str(entry.get("path") or "")
        if not pack_path.exists():
            report.error("A7", f"策略包不存在：{entry.get('path')}")
            continue
        pack = load_json(pack_path)
        for err in registry.validate("policy-pack", pack):
            report.error("A7", f"{entry.get('path')} 不满足 policy-pack：{err}")
        for rule in pack.get("rules") or []:
            for sheet in sheets:
                created = parse_dt(sheet.get("createdAt"))
                if tolerance and created and created < tolerance:
                    continue
                if not policy_matches(rule, sheet):
                    continue
                evaluated += 1
                problems = policy_violations(rule, sheet)
                if not problems:
                    continue
                hits += 1
                severity = rule.get("severity", "error")
                message = f"{sheet.get('taskId')} 命中 {rule.get('id')}：{rule.get('message')}（{'; '.join(problems)}）"
                if severity == "error" and str(entry.get("severity") or "error") == "error":
                    report.error("A7", message)
                else:
                    report.warn("A7", message)
    print(f"  {'PASS' if report.section(before) else 'FAIL'}  策略断言                       ({len(packs)} 个包，{evaluated} 次求值，{hits} 次命中)")
    return hits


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


def evaluate(manifest_path: Path, root: Path, since: datetime | None = None) -> AdapterReport:
    registry = Registry.load()
    report = AdapterReport()
    manifest = load_json(manifest_path)
    print("ACF adapter conformance")
    print(f"清单：{manifest_path}")
    print(f"仓库：{root}")
    print(f"框架：{registry.versions.get('framework', {}).get('version')}")
    print()

    check_manifest_shape(registry, manifest, report)
    if any(code == "A1" for code, _ in report.errors):
        return report  # 清单形状不对，后续无法定位事实

    check_framework_range(registry, manifest, report)
    stats = check_journal(registry, root, manifest, report, since)
    index_data = check_index(registry, root, manifest, report)
    sheets = check_sheets(registry, root, manifest, report, index_data)
    check_receipts(root, manifest, report)
    check_policies(registry, root, manifest, report, sheets)

    print()
    print(f"事件/结论：{stats['events']} 条事件，严格校验结论 {stats['strict_verdict']} 条，历史容忍 {stats['legacy_verdict']} 条")
    print(f"总计：检查项 {report.checks}，error {len(report.errors)}，warn {len(report.warnings)}")
    if report.warnings:
        for code, message in report.warnings[:10]:
            print(f"  WARN [{code}] {message}")
        if len(report.warnings) > 10:
            print(f"  …… 其余 {len(report.warnings) - 10} 条 warn 略")
    if report.errors:
        for code, message in report.errors[:15]:
            print(f"  ERROR [{code}] {message}")
        if len(report.errors) > 15:
            print(f"  …… 其余 {len(report.errors) - 15} 条 error 略")
        print("结果：FAIL（新事实必须合规；历史债务按清单 legacyTolerance 单独计数）")
    else:
        print("结果：PASS（清单可解析、事件结论齐备、任务单与索引自洽、策略断言无 error 命中）")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ACF 适配层合规校验")
    parser.add_argument("--manifest", required=True, help="adapter-manifest 清单路径")
    parser.add_argument("--root", default=".", help="接入仓根目录（默认当前目录）")
    parser.add_argument("--since", default=None, help="只校验该时间之后的变更（ISO 8601）")
    parser.add_argument("--report-only", action="store_true", help="只出报告，不因 error 返回非零")
    parser.add_argument("--report-json", default=None, metavar="PATH", help="把结构化结果写到该路径（支持仓外绝对路径）")
    args = parser.parse_args(argv)
    since = parse_dt(args.since) if args.since else None
    report = evaluate(Path(args.manifest), Path(args.root), since)
    exit_code = 0 if args.report_only or not report.errors else 1
    if args.report_json:
        payload = {
            "tool": "acf-adapter-conformance",
            "reportVersion": "1.0.0",
            "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "manifest": str(Path(args.manifest)),
            "root": str(Path(args.root)),
            "checks": report.checks,
            "errors": len(report.errors),
            "warnings": len(report.warnings),
            "result": "PASS" if not report.errors else "FAIL",
            "exitCode": exit_code,
            "errors_detail": [{"code": code, "message": message} for code, message in report.errors],
            "warnings_detail": [{"code": code, "message": message} for code, message in report.warnings],
        }
        out = Path(args.report_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"结构化报告：{out}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())