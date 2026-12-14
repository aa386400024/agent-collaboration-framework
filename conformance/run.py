"""ACF 契约校验入口（唯一闸门）。

用法：
    python conformance/run.py                            # 全量校验，失败退出码 1
    python conformance/run.py --changelog-gate           # 追加「改动是否更新 CHANGELOG」（读工作区）
    python conformance/run.py --changelog-base origin/main  # CI：与基线比对改动集
    python conformance/run.py --verbose                  # 打印每条失败消息
    python conformance/run.py --report-json out.json     # 结构化结果（CI 归档 / 趋势对比 / 回传）

CI 与本地使用同一条命令：本地不通过就不许提交。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from conformance import checks
    from conformance.acf_core import (
        FIXTURE_SCHEMA_BY_DIR,
        ROOT,
        SCHEMA_FILES,
        Facts,
        Registry,
        facts_from_dir,
        load_frontmatter,
        load_journal,
        load_json,
        rel,
    )
else:  # pragma: no cover - 作为包导入时
    from . import checks
    from .acf_core import (
        FIXTURE_SCHEMA_BY_DIR,
        ROOT,
        SCHEMA_FILES,
        Facts,
        Registry,
        facts_from_dir,
        load_frontmatter,
        load_journal,
        load_json,
        rel,
    )

FIXTURES = ROOT / "conformance/fixtures"
EXPECTED = ROOT / "conformance/expected.json"
CONTRACT_DIRS = FIXTURE_SCHEMA_BY_DIR


def _fmt(ok: bool) -> str:
    return "PASS" if ok else "FAIL"


def _print_block(title: str, report: checks.Report, verbose: bool) -> None:
    status = _fmt(not report.failures)
    print(f"  {status}  {title:<28} ({report.checks} 项)")
    if report.failures:
        for code, message in report.failures if verbose else report.failures[:5]:
            print(f"        [{code}] {message}")
        if not verbose and len(report.failures) > 5:
            print(f"        …… 其余 {len(report.failures) - 5} 条加 --verbose 查看")


def _contract_for(path: Path, registry: Registry) -> str | None:
    suffix = path.suffix.lower()
    parent = path.parent.name
    if suffix == ".jsonl":
        return "state-event"
    if parent in CONTRACT_DIRS:
        return CONTRACT_DIRS[parent]
    try:
        if suffix == ".json":
            data = load_json(path)
            for key in ("contractRef", "schemaRef"):
                value = data.get(key)
                if isinstance(value, str):
                    name = registry.contract_of_ref(value)
                    if name:
                        return name
        if suffix == ".md":
            meta, _ = load_frontmatter(path)
            name = registry.contract_of_ref((meta or {}).get("contractRef"))
            if name:
                return name
    except Exception:
        return None
    return None


def _validate_file(path: Path, registry: Registry, report: checks.Report) -> None:
    contract = _contract_for(path, registry)
    suffix = path.suffix.lower()
    if contract is None:
        report.fail("V8", f"{rel(path)} 无法判定契约类型（fixtures 目录或 contractRef 均不可解析）")
        return
    code = checks.SCHEMA_CODES.get(contract, checks.DEFAULT_SCHEMA_CODE)
    if suffix == ".jsonl":
        try:
            events = load_journal(path)
        except ValueError as exc:
            report.fail(code, str(exc))
            return
        for i, event in enumerate(events, 1):
            for err in registry.validate("state-event", event):
                report.fail(code, f"{rel(path)} 第 {i} 行不满足 state-event：{err}")
        return
    if suffix == ".md":
        meta, _ = load_frontmatter(path)
        if not meta:
            report.fail(code, f"{rel(path)} 缺 frontmatter（单载体原则下元数据必在 frontmatter）")
            return
        instance = meta
    elif suffix == ".json":
        instance = load_json(path)
    else:
        report.fail(code, f"{rel(path)} 后缀不受支持")
        return
    for err in registry.validate(contract, instance):
        report.fail(code, f"{rel(path)} 不满足 {contract}：{err}")


def _run_fixtures(registry: Registry, verbose: bool) -> tuple[int, checks.Report, list[str]]:
    report = checks.Report()
    expected: dict[str, dict] = {}
    if EXPECTED.exists():
        expected = load_json(EXPECTED).get("fixtures", {})
    try:
        neutrality_rules = checks._load_neutrality()
    except (OSError, ValueError):
        neutrality_rules = {"rules": []}
    roots: list[Path] = []
    for base in (FIXTURES / "valid", FIXTURES / "invalid"):
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if child.is_dir() and child.name in CONTRACT_DIRS:
                roots.extend(sorted(child.iterdir()))
            else:
                roots.append(child)
    passed = 0
    problems: list[str] = []
    for root in sorted(roots):
        key = root.relative_to(FIXTURES).as_posix() + ("/" if root.is_dir() else "")
        files = [root] if root.is_file() else [p for p in sorted(root.rglob("*")) if p.is_file()]
        local = checks.Report()
        for path in files:
            _validate_file(path, registry, local)
        facts = facts_from_dir(root, registry)
        for code, message in checks.invariants(registry, facts):
            local.fail(code, message)
        # 反例目录也走中性占位判定：坏样本可以脏，但"脏"必须是它登记的那一个维度
        for path in files:
            for rule_id, message in checks.neutrality_scan(path, neutrality_rules):
                local.fail("V16", f"{rel(path)} {message}")

        is_invalid = "invalid" in root.parts
        exp = expected.get(key)
        details: list[tuple[str, str]] = []
        if is_invalid:
            if exp is None:
                details.append(("V8", f"反例 {key} 未在 conformance/expected.json 登记预期错误码"))
            produced = {code for code, _ in local.failures}
            want = set((exp or {}).get("codes", []))
            if exp is not None and not produced:
                details.append(("V8", f"反例 {key} 没有触发任何检查——反例失效"))
            for code in sorted(want - produced):
                details.append(("V8", f"反例 {key} 未产生预期错误码 {code}"))
            for code, message in local.failures:
                if code == "V0":
                    details.append((code, f"反例 {key} 检查器异常：{message}"))
        else:
            details.extend(local.failures)

        if details:
            report.failures.extend(details)
            problems.append(key)
        else:
            passed += 1
        report.checks += local.checks

    print(f"  fixtures：{passed}/{len(roots)} 通过")
    if problems and verbose:
        for key in problems:
            print(f"        失败：{key}")
    return len(roots), report, problems


def _invariant_coverage() -> tuple[int, int]:
    """不变量目录 vs 代码注册表：按 id 一一对应。"""
    import re

    text = (ROOT / "schemas/invariants.yaml").read_text(encoding="utf-8")
    ids = re.findall(r"^  - id: (INV-\d+)", text, flags=re.M)
    code = (ROOT / "conformance/checks.py").read_text(encoding="utf-8")
    emitted = set(re.findall(r'\("(INV-\d+)"', code))
    return len(set(ids)), len(set(ids) & emitted)


def _build_report(
    registry: Registry,
    stages: list[dict],
    total: checks.Report,
    fixture_total: int,
    fixture_report: checks.Report,
    fixture_failed: list[str],
    declared_invariants: int,
    covered_invariants: int,
    exit_code: int,
    changelog_base: str | None,
    changelog_gate: bool,
) -> dict:
    """结构化结果：CI 归档、趋势对比与接入方回传同一份形状。

    文本输出是给人读的，这一份是给机器读的：两边字段必须来自同一次运行，
    否则"报告说绿、退出码是红"这种分歧迟早会发生。
    """
    versions = registry.versions
    return {
        "tool": "acf-conformance",
        "reportVersion": "1.0.0",
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "frameworkVersion": (versions.get("framework") or {}).get("version"),
        "enumsVersion": (versions.get("enums") or {}).get("version"),
        "contracts": len(SCHEMA_FILES),
        "checks": total.checks,
        "failures": len(total.failures),
        "result": "PASS" if exit_code == 0 else "FAIL",
        "exitCode": exit_code,
        "changelogGate": {"enabled": changelog_gate, "base": changelog_base},
        "stages": stages,
        "fixtures": {
            "total": fixture_total,
            "passed": fixture_total - len(fixture_failed),
            "failed": fixture_failed,
            "checks": fixture_report.checks,
        },
        "invariants": {"declared": declared_invariants, "covered": covered_invariants},
        "guards": {k: total.code_counts[k] for k in sorted(total.code_counts, key=lambda c: (len(c), c))},
        "failures_detail": [{"code": code, "message": message} for code, message in total.failures],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ACF 契约校验")
    parser.add_argument("--verbose", action="store_true", help="打印全部失败消息")
    parser.add_argument("--changelog-gate", action="store_true", help="启用 CHANGELOG 同步闸门（本地/CI 均可用）")
    parser.add_argument("--changelog-base", default=None, metavar="REF", help="CI 用：与该基线比对改动集（如 origin/main），避免干净 checkout 下恒真")
    parser.add_argument("--fixtures-only", action="store_true", help="只跑 fixtures")
    parser.add_argument("--report-json", default=None, metavar="PATH", help="把结构化结果写到该路径（支持仓外绝对路径）")
    args = parser.parse_args(argv)

    print("ACF conformance")
    print(f"仓库：{ROOT}")
    registry = Registry.load()
    versions = registry.versions
    print(f"框架版本：{versions.get('framework', {}).get('version')} | 契约 {len(SCHEMA_FILES)} 份 | 枚举真相源 schemaVersion {registry.enums.get('schemaVersion')}")
    print()

    total = checks.Report()
    stages: list[dict] = []
    if not args.fixtures_only:
        print("[1] 静态检查")
        for label, fn in checks.STATIC_CHECKS:
            local = checks.Report()
            try:
                fn(registry, local)
            except Exception as exc:  # 检查器自身异常必须显式失败，不静默跳过
                local.fail("V0", f"检查器异常：{type(exc).__name__}: {exc}")
            _print_block(label, local, args.verbose)
            total.absorb(local)
            stages.append({"id": label, "checks": local.checks, "failures": len(local.failures)})

        local = checks.Report()
        checks.check_changelog(registry, local, args.changelog_gate or bool(args.changelog_base), args.changelog_base)
        _print_block("CHANGELOG 同步（闸门开关）", local, args.verbose)
        total.absorb(local)
        stages.append({"id": "CHANGELOG 同步（闸门开关）", "checks": local.checks, "failures": len(local.failures), "enabled": args.changelog_gate or bool(args.changelog_base)})

    print("[2] fixtures（正例必须全绿 / 反例必须触发预期错误码）")
    count, fixture_report, fixture_failed = _run_fixtures(registry, args.verbose)
    total.absorb(fixture_report)

    declared, covered = _invariant_coverage()
    print("[3] 不变量落地覆盖")
    print(f"  {_fmt(declared == covered and declared >= 16)}  invariants.yaml 与 checks.py 按 id 对应：{covered}/{declared}")
    if declared != covered or declared < 16:
        total.fail("V8", f"不变量目录与实现不一致：目录 {declared} 条，实现覆盖 {covered} 条")

    print()
    failures = len(total.failures)
    print(f"总计：检查项 {total.checks}，失败 {failures}")
    exit_code = 0
    if failures:
        for code, message in total.failures if args.verbose else total.failures[:8]:
            print(f"  [{code}] {message}")
        if not args.verbose and failures > 8:
            print(f"  …… 其余 {failures - 8} 条加 --verbose 查看")
        exit_code = 1
    else:
        print("结果：PASS（契约面自洽、样例合规、正例全绿、反例全部被拦截）")

    if args.report_json:
        payload = _build_report(
            registry,
            stages,
            total,
            count,
            fixture_report,
            fixture_failed,
            declared,
            covered,
            exit_code,
            args.changelog_base,
            args.changelog_gate,
        )
        out = Path(args.report_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"结构化报告：{out}")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
