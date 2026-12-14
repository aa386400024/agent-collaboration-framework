"""校验器的单元测试：锁定六条"出事就静默"的判定。

集成级证据在 fixtures/（run.py 会跑），这里只钉住容易被重构悄悄改坏的判定：
  1. if/then 不能出现空真（字段缺失时条件恒真，会把所有任务误判违规）
  2. 枚举镜像路径必须可解析，且与真相源一致
  3. 投影 normalize 必须确定（同一日志 → 同一结构，任务排序稳定）
  4. 迁移表出边规则：终态 / 冻结态无出边，submitted 含验收路径，working 含租约释放
  5. 每个反例都必须在 expected.json 登记预期错误码（零触发守卫的前置条件）
  6. rebuild_index 支持仓外输出（CI 写 $RUNNER_TEMP 不能崩）

运行：
    python -m unittest discover -s conformance/tests -v
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance import checks, state_projection  # noqa: E402
from conformance.acf_core import ROOT as ACF_ROOT  # noqa: E402
from conformance.acf_core import Facts, Registry, load_journal  # noqa: E402
from conformance.adapter import run_adapter  # noqa: E402


class RegistryCase(unittest.TestCase):
    registry: Registry

    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = Registry.load()
        cls.enums = cls.registry.enums


class TestConditionalTraps(RegistryCase):
    """if/then 空真：字段缺失时不得触发 then。"""

    def _index(self, task_extra: dict) -> dict:
        task = {
            "taskId": "EX-500",
            "status": "working",
            "contextId": "demo-context",
            "type": "implementation",
            "title": "条件陷阱样例",
            "createdAt": "2026-11-16T05:00:00+08:00",
            "history": [
                {"at": "2026-11-16T05:00:00+08:00", "from": "backlog", "to": "backlog", "by": "orchestrator"},
                {"at": "2026-11-16T05:10:00+08:00", "from": "backlog", "to": "ready", "by": "orchestrator"},
                {"at": "2026-11-16T05:20:00+08:00", "from": "ready", "to": "submitted", "by": "orchestrator"},
                {"at": "2026-11-16T05:30:00+08:00", "from": "submitted", "to": "working", "by": "executor"},
            ],
        }
        task.update(task_extra)
        return {"version": "1.1.0", "tasks": [task], "archivedTasks": []}

    def test_dead_letter_field_absent_does_not_require_reason(self) -> None:
        data = self._index({})
        errs = self.registry.validate("task-state-index", data)
        self.assertEqual(errs, [], f"deadLetter 缺失时不应要求 deadLetterReason：{errs}")

    def test_dead_letter_true_requires_reason(self) -> None:
        errs = self.registry.validate("task-state-index", self._index({"deadLetter": True}))
        self.assertTrue(errs, "deadLetter 为 true 时必须要求 deadLetterReason")

    def test_input_required_absent_does_not_require_waiting_on(self) -> None:
        errs = self.registry.validate("task-state-index", self._index({}))
        self.assertEqual(errs, [], "status 不是 input-required 时不应要求 waitingOn")


class TestEnumMirrors(RegistryCase):
    def test_all_mirror_paths_resolve_and_match(self) -> None:
        rep = checks.Report()
        checks.check_enums(self.registry, rep)
        self.assertEqual(rep.failures, [], f"枚举镜像不一致：{rep.failures}")

    def test_mirror_paths_are_real(self) -> None:
        missing: list[str] = []
        for _key, targets in checks.MIRRORS:
            for contract, path in targets:
                value = checks._get(self.registry.schemas[contract], path)
                if value is None:
                    missing.append(f"{contract}:{path}")
        self.assertEqual(missing, [], f"镜像路径取不到值（路径写法错误）：{missing}")


class TestProjection(RegistryCase):
    def test_normalize_is_deterministic(self) -> None:
        events = load_journal(ROOT / "conformance/fixtures/valid/state-plane/journal.jsonl")
        once = state_projection.normalize(state_projection.project(events, "journal.jsonl"))
        twice = state_projection.normalize(state_projection.project(events, "journal.jsonl"))
        self.assertEqual(once, twice, "同一日志两次投影结果不一致")

    def test_tasks_are_sorted_after_normalize(self) -> None:
        events = load_journal(ROOT / "conformance/fixtures/valid/state-plane/journal.jsonl")
        index = state_projection.normalize(state_projection.project(events, "journal.jsonl"))
        ids = [t["taskId"] for t in index["tasks"]]
        self.assertEqual(ids, sorted(ids), f"投影后 tasks 未按 taskId 稳定排序：{ids}")


class TestNormativeAnchors(unittest.TestCase):
    """规范正文条款锚点：缺短语必须报失败，不能静默 PASS。"""

    def _run_against(self, root: Path) -> checks.Report:
        report = checks.Report()
        original = checks.ROOT
        checks.ROOT = root
        try:
            checks.check_normative_docs(None, report)  # reg 未用：本检查只读文档
        finally:
            checks.ROOT = original
        return report

    def test_missing_anchor_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "conformance").mkdir()
            (root / "docs" / "reliability.md").write_text("只有可恢复 / 不可恢复两类", encoding="utf-8")
            (root / "conformance" / "normative-anchors.json").write_text(
                json.dumps({"anchors": [{"file": "docs/reliability.md", "section": "§4.1", "anchors": ["非失败事实"]}]}, ensure_ascii=False),
                encoding="utf-8",
            )
            report = self._run_against(root)
            self.assertTrue(report.failures, "缺条款锚点却未失败：检查形同虚设")
            self.assertEqual({code for code, _ in report.failures}, {"V7"})

    def test_empty_manifest_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "conformance").mkdir()
            (root / "conformance" / "normative-anchors.json").write_text(json.dumps({"anchors": []}), encoding="utf-8")
            report = self._run_against(root)
            self.assertTrue(report.failures, "锚点清单为空应判失败（否则删清单即可绕过）")

    def test_repo_manifest_is_satisfied(self) -> None:
        report = self._run_against(ROOT)
        self.assertEqual(report.failures, [], f"仓库内条款锚点未满足：{report.failures}")


class TestTransitionTable(RegistryCase):
    def test_terminal_and_frozen_have_no_outgoing_edges(self) -> None:
        transitions = self.enums["transitions"]
        for status in list(self.enums["terminalStatuses"]) + list(self.enums.get("frozenStatuses", [])):
            self.assertEqual(transitions.get(status), [], f"{status} 必须是空出边状态")

    def test_submitted_covers_acceptance_paths(self) -> None:
        targets = self.enums["transitions"]["submitted"]
        for expected in ("completed", "rejected"):
            self.assertIn(expected, targets, f"submitted 必须能到 {expected}，否则验收主路径非法")

    def test_working_allows_lease_release(self) -> None:
        self.assertIn("ready", self.enums["transitions"]["working"], "working→ready（租约释放）缺失")


class TestV21Invariants(RegistryCase):
    def test_r2_requires_rationale(self) -> None:
        facts = Facts(sheets=[{"taskId": "EX-610", "riskClass": "R2", "riskRationale": None}])
        out = checks.invariants(self.registry, facts)
        self.assertTrue(any(code == "INV-17" for code, _ in out), f"R2 缺依据未被拦截：{out}")

    def test_supersede_must_be_bidirectional(self) -> None:
        facts = Facts(
            sheets=[
                {"taskId": "EX-611", "supersedes": ["EX-612"], "supersededBy": None},
                {"taskId": "EX-612", "supersedes": [], "supersededBy": None},
            ]
        )
        out = checks.invariants(self.registry, facts)
        self.assertTrue(any(code == "INV-18" for code, _ in out), f"单向取代未被拦截：{out}")

    def test_expired_heartbeat_is_invalid(self) -> None:
        facts = Facts(
            sessions=[
                {
                    "sessionId": "ES-EX-613",
                    "taskId": "EX-613",
                    "executor": "demo",
                    "status": "active",
                    "startedAt": "2026-11-23T09:00:00+08:00",
                    "heartbeatAt": "2026-11-23T09:30:00+08:00",
                    "leaseExpiresAt": "2026-11-23T09:20:00+08:00",
                }
            ]
        )
        out = checks.invariants(self.registry, facts)
        self.assertTrue(any(code == "INV-21" for code, _ in out), f"过期心跳未被拦截：{out}")


class TestV22ScopeAndVerdict(RegistryCase):
    """v2.2.0 新增判定：范围原地追加、重签发范围关系、匹配语义、事件结论。"""

    def test_amendment_without_added_files_is_invalid(self) -> None:
        facts = Facts(
            sheets=[
                {
                    "taskId": "EX-620",
                    "scope": {
                        "match": "prefix",
                        "files": ["docs/runbooks"],
                        "amendments": [
                            {"at": "2026-12-09T09:30:00+08:00", "by": "executor", "reason": "补发布脚本", "addedFiles": []}
                        ],
                    },
                }
            ]
        )
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertIn("INV-24", codes, "追加没有新增条目却未被拦截")

    def test_amendment_duplicating_existing_entry_is_invalid(self) -> None:
        facts = Facts(
            sheets=[
                {
                    "taskId": "EX-621",
                    "scope": {
                        "match": "prefix",
                        "files": ["docs/runbooks"],
                        "amendments": [
                            {
                                "at": "2026-12-09T09:30:00+08:00",
                                "by": "executor",
                                "reason": "重复登记",
                                "addedFiles": ["docs/runbooks"],
                            }
                        ],
                    },
                }
            ]
        )
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertIn("INV-24", codes, "追加重复既有条目却未被拦截")

    def test_reissue_without_scope_delta_is_invalid(self) -> None:
        facts = Facts(
            sheets=[
                {"taskId": "EX-622", "supersedes": ["EX-623"], "supersedeScope": None},
                {"taskId": "EX-623", "supersededBy": "EX-622"},
            ]
        )
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertIn("INV-25", codes, "重签发没声明范围关系却未被拦截")

    def test_narrowed_reissue_requires_rationale(self) -> None:
        facts = Facts(
            sheets=[
                {"taskId": "EX-624", "supersedes": ["EX-625"], "supersedeScope": "narrowed", "supersedeScopeRationale": None},
                {"taskId": "EX-625", "supersededBy": "EX-624"},
            ]
        )
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertIn("INV-25", codes, "收窄范围重签发缺依据却未被拦截")

    def test_prefix_scope_with_wildcard_is_invalid(self) -> None:
        facts = Facts(sheets=[{"taskId": "EX-626", "scope": {"match": "prefix", "files": ["src/**/*.ts"]}}])
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertIn("INV-26", codes, "prefix 语义下的通配符条目未被拦截")

    def test_glob_scope_with_wildcard_is_valid(self) -> None:
        facts = Facts(sheets=[{"taskId": "EX-627", "scope": {"match": "glob", "files": ["src/**/*.ts"]}}])
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertNotIn("INV-26", codes, "glob 语义下的通配符被误判")

    def test_verified_event_without_verdict_is_invalid(self) -> None:
        event = {
            "eventId": "EV-001",
            "eventSeq": 1,
            "taskId": "EX-628",
            "type": "verified",
            "from": "submitted",
            "to": "completed",
            "by": "reviewer",
            "at": "2026-12-09T09:00:00+08:00",
            "idempotencyKey": "EX-628:verified:1",
            "payload": {},
        }
        facts = Facts(journals=[("demo.jsonl", [event])])
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertIn("INV-27", codes, "验收事件缺 verdict 却未被拦截")

    def test_verified_event_with_verdict_is_valid(self) -> None:
        event = {
            "eventId": "EV-002",
            "eventSeq": 1,
            "taskId": "EX-629",
            "type": "verified",
            "from": "submitted",
            "to": "completed",
            "by": "reviewer",
            "at": "2026-12-09T09:00:00+08:00",
            "idempotencyKey": "EX-629:verified:1",
            "payload": {"verdict": {"result": "passed"}},
        }
        facts = Facts(journals=[("demo.jsonl", [event])])
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertNotIn("INV-27", codes, "带 verdict 的验收事件被误判")

    def test_legacy_event_before_cutover_is_exempt(self) -> None:
        event = {
            "eventId": "EV-003",
            "eventSeq": 1,
            "taskId": "EX-631",
            "type": "verified",
            "from": "submitted",
            "to": "completed",
            "by": "reviewer",
            "at": "2026-11-20T09:00:00+08:00",
            "idempotencyKey": "EX-631:verified:1",
            "payload": {},
        }
        facts = Facts(journals=[("demo.jsonl", [event])])
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertNotIn("INV-27", codes, "契约切换前的历史事件被追溯判红：历史日志必须能原样重放")

    def test_scope_amendment_count_mismatch_is_invalid(self) -> None:
        facts = Facts(
            sheets=[
                {
                    "taskId": "EX-630",
                    "scope": {
                        "files": ["docs/runbooks"],
                        "amendments": [
                            {"at": "2026-12-09T09:30:00+08:00", "by": "e", "reason": "漏列脚本", "addedFiles": ["scripts/release.sh"]}
                        ],
                    },
                }
            ],
            indexes=[
                {
                    "tasks": [{"taskId": "EX-630", "status": "working", "scopeAmendmentCount": 0}],
                    "archivedTasks": [],
                }
            ],
        )
        codes = {code for code, _ in checks.invariants(self.registry, facts)}
        self.assertIn("INV-28", codes, "追加次数投影不一致却未被拦截")


class TestAdapterRunner(unittest.TestCase):
    """V15 入口（conformance/adapter）：语义判定必须钉死，否则"覆盖"会被宽解成"通过"。"""

    def test_prefix_covers_file_inside(self) -> None:
        self.assertTrue(run_adapter.scope_covers("src/auth", "prefix", "src/auth/login.ts"))

    def test_prefix_does_not_cover_sibling(self) -> None:
        self.assertFalse(run_adapter.scope_covers("src/auth", "prefix", "src/gateway/router.ts"))

    def test_exact_does_not_cover_children(self) -> None:
        self.assertFalse(run_adapter.scope_covers("src/auth", "exact", "src/auth/login.ts"))
        self.assertTrue(run_adapter.scope_covers("src/auth/login.ts", "exact", "src/auth/login.ts"))

    def test_glob_covers_nested(self) -> None:
        self.assertTrue(run_adapter.scope_covers("src/**", "glob", "src/a/b/c.ts"))
        self.assertFalse(run_adapter.scope_covers("lib/**", "glob", "src/a.ts"))

    def test_policy_scope_assertion_catches_missing_area(self) -> None:
        rule = {
            "id": "POL-01",
            "severity": "error",
            "when": {},
            "require": {"scopeMustInclude": [{"pattern": "conformance/checks.py", "reason": "改 schema 必须改校验器"}]},
            "message": "范围要包含校验器",
        }
        sheet = {"taskId": "EX-640", "scope": {"match": "prefix", "files": ["schemas"]}}
        self.assertTrue(run_adapter.policy_matches(rule, sheet))
        self.assertTrue(run_adapter.policy_violations(rule, sheet), "范围未覆盖 conformance/checks.py 却未报违规")

    def test_policy_has_supersedes_condition(self) -> None:
        rule = {
            "id": "POL-02",
            "severity": "error",
            "when": {"hasSupersedes": True},
            "require": {"fieldsMustBePresent": ["supersedeScope"]},
            "message": "重签发必须声明改法",
        }
        self.assertFalse(run_adapter.policy_matches(rule, {"taskId": "EX-641"}))
        self.assertTrue(run_adapter.policy_matches(rule, {"taskId": "EX-641", "supersedes": ["EX-640"]}))

    def test_manifest_outside_framework_range_fails(self) -> None:
        registry = Registry.load()
        report = run_adapter.AdapterReport()
        run_adapter.check_framework_range(registry, {"frameworkVersionRange": ">=1.0.0 <2.0.0"}, report)
        self.assertTrue(report.errors, "框架版本不在清单区间内却没失败")

    def test_frontmatter_dates_load_as_iso_strings(self) -> None:
        """YAML 隐式日期必须还原成字符串：否则每张任务单都会被判 createdAt 类型错。"""
        from conformance.acf_core import load_frontmatter

        sheet = (
            "---\n"
            "taskId: EX-700\n"
            "type: implementation\n"
            "createdAt: 2026-11-25T09:45:00+08:00\n"
            "dueOn: 2026-11-30\n"
            "gates:\n"
            "  - at: 2026-11-25\n"
            "    command: pnpm lint\n"
            "---\n"
            "正文\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task-sheet.md"
            path.write_text(sheet, encoding="utf-8")
            meta, _ = load_frontmatter(path)
        self.assertEqual(meta["createdAt"], "2026-11-25T09:45:00+08:00")
        self.assertEqual(meta["dueOn"], "2026-11-30")
        self.assertEqual(meta["gates"][0]["at"], "2026-11-25")

    def test_task_sheets_skip_non_sheet_markdown(self) -> None:
        """记录包里的 delivery-record.md 不该按任务单校验（会造出无意义的红）。"""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "records" / "ctx" / "EX-701"
            base.mkdir(parents=True)
            (base / "task-sheet.md").write_text("---\ntaskId: EX-701\n---\n", encoding="utf-8")
            (base / "delivery-record.md").write_text("---\n标题\n---\n", encoding="utf-8")
            found = [p.name for p in run_adapter.iter_task_sheets(Path(tmp), "records")]
        self.assertEqual(found, ["task-sheet.md"])

    def test_section_status_ignores_earlier_errors(self) -> None:
        """分段状态只看本段新增 error：前一段红了不该把后一段也染红。"""
        report = run_adapter.AdapterReport()
        report.error("A5", "前面那段的错")
        before = len(report.errors)
        self.assertTrue(run_adapter.section_ok(report, before))
        report.error("A7", "本段的错")
        self.assertFalse(run_adapter.section_ok(report, before))

    def test_parse_dt_makes_naive_and_aware_comparable(self) -> None:
        """裸日期（naive）与带时区切点（aware）必须能比较，否则真实仓库直接抛 TypeError。"""
        naive = run_adapter.parse_dt("2026-11-15")
        aware = run_adapter.parse_dt("2026-12-09T00:00:00+08:00")
        self.assertIsNotNone(naive)
        self.assertIsNotNone(aware)
        self.assertLess(naive, aware)
        self.assertEqual(run_adapter.parse_dt("2026-12-08T16:00:00Z"), aware)

    def test_legacy_sheet_schema_errors_are_skipped_by_cut(self) -> None:
        """切点之前的任务单，schema 违规同属历史债；切点之后必须报出来。"""
        registry = Registry.load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = root / "records" / "ctx" / "EX-702"
            legacy.mkdir(parents=True)
            (legacy / "task-sheet.md").write_text("---\ntaskId: EX-702\ncreatedAt: 2026-11-15\n---\n", encoding="utf-8")
            fresh = root / "records" / "ctx" / "EX-703"
            fresh.mkdir(parents=True)
            (fresh / "task-sheet.md").write_text("---\ntaskId: EX-703\ncreatedAt: 2026-12-09T10:00:00+08:00\n---\n", encoding="utf-8")
            manifest = {
                "directories": {"taskSheets": "records"},
                "legacyTolerance": {"taskSheetBefore": "2026-12-09T00:00:00+08:00"},
            }
            report = run_adapter.AdapterReport()
            sheets = run_adapter.check_sheets(registry, root, manifest, report, {})
        self.assertEqual([s["taskId"] for s in sheets], ["EX-703"], "历史单不该进入严格校验集")
        self.assertTrue(report.errors, "切点之后的任务单缺 title 却没报错")
        self.assertTrue(all("EX-703" in msg for _, msg in report.errors), "历史单的 schema 违规被当成 error")

    def test_legacy_receipt_acceptance_at_is_recognized(self) -> None:
        """早期回执用 acceptanceAt 记时间，切点判断必须认这个字段。"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "records" / "ctx" / "EX-704"
            base.mkdir(parents=True)
            (base / "receipt-1.json").write_text(
                json.dumps({"taskId": "EX-704", "acceptanceAt": "2026-11-18T18:15:00+08:00", "gateResults": [], "reviewVerdict": "passed"}),
                encoding="utf-8",
            )
            manifest = {
                "directories": {"receipts": "records", "deliveryRecords": "completed"},
                "legacyTolerance": {"receiptBefore": "2026-12-09T00:00:00+08:00"},
            }
            report = run_adapter.AdapterReport()
            count = run_adapter.check_receipts(root, manifest, report)
        self.assertEqual(count, 1)
        self.assertEqual(report.errors, [], "历史回执缺组被当成 error")


class TestCounterexamples(RegistryCase):
    def test_every_invalid_unit_is_registered(self) -> None:
        expected = json.loads((ROOT / "conformance/expected.json").read_text(encoding="utf-8"))["fixtures"]
        from conformance.acf_core import FIXTURE_SCHEMA_BY_DIR

        fixtures = ROOT / "conformance/fixtures/invalid"
        units: list[str] = []
        for child in sorted(fixtures.iterdir()):
            if child.is_dir() and child.name in FIXTURE_SCHEMA_BY_DIR:
                # 契约族目录：每个文件是独立反例单元（与 run.py 的分组一致）
                units.extend(f"invalid/{child.name}/{item.name}" + ("/" if item.is_dir() else "") for item in sorted(child.iterdir()))
            else:
                units.append(f"invalid/{child.name}" + ("/" if child.is_dir() else ""))
        missing = [u for u in units if u not in expected]
        self.assertEqual(missing, [], f"以下反例未登记预期错误码：{missing}")

    def test_every_registration_has_codes_and_why(self) -> None:
        expected = json.loads((ROOT / "conformance/expected.json").read_text(encoding="utf-8"))["fixtures"]
        bad = [key for key, meta in expected.items() if not meta.get("codes") or not meta.get("why")]
        self.assertEqual(bad, [], f"登记项必须同时写 codes 与 why：{bad}")


class TestGuardSelfChecks(RegistryCase):
    """V16 / V17 / V11 与适配层样例：这几条判据本身就是护栏，改坏后没人会立刻发现，必须钉死。"""

    def test_neutrality_catches_project_toolchain_and_layout(self) -> None:
        rules = checks._load_neutrality()
        with tempfile.TemporaryDirectory() as tmp:
            dirty = Path(tmp) / "sample.json"
            dirty.write_text('{"dirs": {"taskSheets": "docs/worklog"}, "gate": "pnpm lint:fast"}', encoding="utf-8")
            hits = checks.neutrality_scan(dirty, rules)
            clean = Path(tmp) / "clean.json"
            clean.write_text('{"dirs": {"taskSheets": "worklog"}, "gate": "python conformance/run.py"}', encoding="utf-8")
            clean_hits = checks.neutrality_scan(clean, rules)
        self.assertTrue(hits, "项目目录布局与包管理器命令都没被拦下")
        self.assertEqual(clean_hits, [], f"中性取值被误判：{clean_hits}")

    def test_neutrality_rules_all_compile(self) -> None:
        rules = checks._load_neutrality()
        self.assertTrue(rules["rules"], "中性占位规则集为空")
        self.assertTrue(rules.get("roots"), "中性占位扫描根为空")

    def test_guard_registry_matches_doc_tables(self) -> None:
        """注册表、实现、文档表格三处编号必须同一口径——这正是 P1-5 那类漂移的根因。"""
        ids = checks._registry_guard_ids()
        self.assertEqual(ids, [f"V{i}" for i in range(1, len(ids) + 1)], "护栏编号必须连续")
        for doc in checks.GUARD_DOCS:
            text = (ROOT / doc).read_text(encoding="utf-8")
            rows = checks.re.findall(r"^\|\s*(V[0-9]+)\s*\|", text, flags=checks.re.M)
            self.assertEqual(rows, ids, f"{doc} 的编号表与 guard-registry.json 不一致")
        report = checks.Report()
        checks.check_guard_registry(self.registry, report)
        self.assertEqual(report.failures, [], f"护栏编号自洽检查未通过：{report.failures[:3]}")

    def test_changelog_is_reverse_chronological(self) -> None:
        report = checks.Report()
        checks.check_changelog_order(self.registry, report)
        self.assertEqual(report.failures, [], f"CHANGELOG 条目顺序错乱：{report.failures}")

    def test_adapter_demo_runs_clean_from_repo_root(self) -> None:
        """examples/example-adapter-manifest.json 必须在仓内直接跑通——它是接入方的第一条命令。"""
        import contextlib
        import io

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            report = run_adapter.evaluate(ROOT / "examples/example-adapter-manifest.json", ROOT)
        self.assertEqual(report.errors, [], f"示例清单跑出 error：{report.errors[:3]}")
        self.assertEqual(report.warnings, [], f"示例清单跑出 warn：{report.warnings[:3]}")
        self.assertGreaterEqual(report.checks, 7, "示例清单的检查项少于七段（有段被静默跳过）")

    def test_provenance_subject_pins_the_content(self) -> None:
        """报告必须证明「这些内容」，而不只是「这个提交」。

        commit 只说明报告是在哪个提交上生成的；工作区被改过、产物漂移时，同一提交能出两份结论。
        subject 摘要是这个洞的补丁，所以它必须：① 一定出现；② 同一输入两次一致；③ 内容一改就变。
        """
        import tempfile as _tempfile

        manifest = _tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        manifest.write(Path(ROOT / "examples/example-adapter-manifest.json").read_text(encoding="utf-8"))
        manifest.close()
        path = Path(manifest.name)
        try:
            first = run_adapter.subject_digests(ROOT, path)
            second = run_adapter.subject_digests(ROOT, path)
            self.assertEqual(first, second, "同一输入两次摘要不一致：报告不可复现")
            names = [item["name"] for item in first]
            self.assertIn("state:journal", names, "事件日志没进摘要面：判定依据中最关键的一项漏了")
            self.assertTrue(any(name.startswith("task-sheet:") for name in names), "任务单没进摘要面")

            path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            third = run_adapter.subject_digests(ROOT, path)
            before = next(i["sha256"] for i in first if i["name"].startswith("manifest:"))
            after = next(i["sha256"] for i in third if i["name"].startswith("manifest:"))
            self.assertNotEqual(before, after, "内容改了摘要没变：摘要没有真的算在内容上")
        finally:
            path.unlink(missing_ok=True)

    def test_report_json_has_contract_shape(self) -> None:
        """--report-json 是 CI 与接入方共用的机器面，字段缺一个就等于没有。"""
        from conformance import run as run_cli

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.json"
            with contextlib_silence():
                code = run_cli.main(["--report-json", str(out), "--fixtures-only"])
            payload = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 0, "只跑 fixtures 时不应失败")
        for key in ("tool", "frameworkVersion", "checks", "failures", "result", "exitCode", "fixtures", "guards"):
            self.assertIn(key, payload, f"报告缺字段 {key}")
        self.assertEqual(payload["exitCode"], code, "报告里的退出码与真实退出码不一致")
        self.assertEqual(payload["fixtures"]["passed"], payload["fixtures"]["total"], "示例仓 fixtures 未全绿")


class TestV25HumanReviewAndModelIdentity(RegistryCase):
    """v2.5.0 新增判定：终审是人签的、模型身份能解析、分歧先裁决、门禁档不得低于风险档。

    fixtures 覆盖的是「整份坏样本被拦住」；这里覆盖 fixtures 不容易表达的对照：
    **同一条事实，只改一个字段，判定就应当翻转**。没有这种对照，反例通过也可能只是
    被别的原因拦下的。
    """

    def _codes(self, facts: Facts) -> set[str]:
        return {code for code, _ in checks.invariants(self.registry, facts)}

    @staticmethod
    def _r2(extra: dict | None = None) -> dict:
        sheet = {"taskId": "EX-700", "riskClass": "R2"}
        sheet.update(extra or {})
        return sheet

    @staticmethod
    def _final(**overrides) -> dict:
        approval = {
            "approvalId": "AP-700",
            "taskId": "EX-700",
            "node": "final-review",
            "approverKind": "human",
            "approvedBy": "owner",
            "decision": "approved",
        }
        approval.update(overrides)
        return approval

    @staticmethod
    def _done(**overrides) -> dict:
        receipt = {
            "receiptId": "RC-700",
            "taskId": "EX-700",
            "finalStatus": "completed",
            "modelIdentityRef": "MI-m3-1",
        }
        receipt.update(overrides)
        return receipt

    # INV-29 -----------------------------------------------------------------
    def test_r2_completed_without_final_review_fails(self) -> None:
        codes = self._codes(Facts(sheets=[self._r2()], receipts=[self._done()]))
        self.assertIn("INV-29", codes, "R2 无终审就 completed 未被拦截")

    def test_final_review_by_agent_fails(self) -> None:
        codes = self._codes(
            Facts(sheets=[self._r2()], receipts=[self._done()], approvals=[self._final(approverKind="agent")])
        )
        self.assertIn("INV-29", codes, "Agent 代签终审未被拦截")

    def test_self_signed_final_review_fails(self) -> None:
        """签发人同时是验收结论的出具方：结论与签名同源，等于没签。"""
        journal = [{"type": "verified", "taskId": "EX-700", "by": "owner"}]
        codes = self._codes(
            Facts(
                sheets=[self._r2()],
                receipts=[self._done()],
                approvals=[self._final()],
                journals=[("EX-700", journal)],
            )
        )
        self.assertIn("INV-29", codes, "由验收出具方自签的终审未被拦截")

    def test_conditional_approval_needs_expiry(self) -> None:
        codes = self._codes(
            Facts(
                sheets=[self._r2()],
                receipts=[self._done()],
                approvals=[self._final(decision="approved-with-conditions")],
            )
        )
        self.assertIn("INV-29", codes, "附条件通过缺 validUntil 未被拦截")

    def test_clean_human_review_passes(self) -> None:
        codes = self._codes(
            Facts(
                sheets=[self._r2()],
                receipts=[self._done()],
                approvals=[self._final()],
                model_identities=[{"identityId": "MI-m3-1"}],
            )
        )
        self.assertFalse(codes & {"INV-29", "INV-30"}, f"干净的 R2 交付被判违规：{sorted(codes)}")

    # INV-30 -----------------------------------------------------------------
    def test_r2_completed_without_model_identity_fails(self) -> None:
        codes = self._codes(Facts(sheets=[self._r2()], receipts=[self._done(modelIdentityRef=None)]))
        self.assertIn("INV-30", codes, "R2 回执缺 modelIdentityRef 未被拦截")

    def test_dangling_model_identity_ref_fails(self) -> None:
        codes = self._codes(Facts(sheets=[self._r2()], receipts=[self._done()], model_identities=[]))
        self.assertIn("INV-30", codes, "悬空的模型身份引用未被拦截")

    # INV-31 -----------------------------------------------------------------
    def test_open_dispute_blocks_completion(self) -> None:
        handover = {"reviewId": "RV-700", "taskId": "EX-700", "disputes": [{"issue": "范围不符"}]}
        codes = self._codes(
            Facts(
                sheets=[self._r2()],
                receipts=[self._done()],
                approvals=[self._final()],
                handovers=[handover],
                model_identities=[{"identityId": "MI-m3-1"}],
            )
        )
        self.assertIn("INV-31", codes, "存在未消解分歧却已 completed 未被拦截")

    def test_resolved_dispute_allows_completion(self) -> None:
        handover = {
            "reviewId": "RV-700",
            "taskId": "EX-700",
            "disputes": [{"issue": "范围不符"}],
            "resolution": {"decision": "接受对方口径，范围按实际追加", "by": "owner"},
        }
        codes = self._codes(
            Facts(
                sheets=[self._r2()],
                receipts=[self._done()],
                approvals=[self._final()],
                handovers=[handover],
                model_identities=[{"identityId": "MI-m3-1"}],
            )
        )
        self.assertNotIn("INV-31", codes, "已裁决的分歧仍被判为阻断")

    # INV-32 -----------------------------------------------------------------
    def test_gate_profile_below_floor_fails(self) -> None:
        codes = self._codes(Facts(sheets=[self._r2({"gateProfile": "fast"})]))
        self.assertIn("INV-32", codes, "R2 声明 fast 档未被拦截")

    def test_unknown_gate_profile_fails(self) -> None:
        codes = self._codes(Facts(sheets=[self._r2({"gateProfile": "turbo"})]))
        self.assertIn("INV-32", codes, "词表外的档名未被拦截")

    def test_zero_risk_may_use_fast(self) -> None:
        codes = self._codes(Facts(sheets=[{"taskId": "EX-701", "riskClass": "R0", "gateProfile": "fast"}]))
        self.assertNotIn("INV-32", codes, "R0 用 fast 档被误判违规")

    # 2.6.1 迁移窗口：历史别名读时映射 ---------------------------------------
    def test_alias_accepted_for_zero_risk(self) -> None:
        """2.5.0 之前写的 light 属于历史别名：映射成 fast，R0 下限就是 fast，应通过。"""
        codes = self._codes(Facts(sheets=[{"taskId": "EX-702", "riskClass": "R0", "gateProfile": "light"}]))
        self.assertNotIn("INV-32", codes, "历史别名 light 被当成词表外取值，迁移窗口失效")

    def test_alias_still_bound_by_floor(self) -> None:
        """别名不是免检：同一个 light 映射成 fast 后仍低于 R2 的 full 下限，必须被拦。"""
        codes = self._codes(Facts(sheets=[self._r2({"gateProfile": "light"})]))
        self.assertIn("INV-32", codes, "R2 用别名 light 绕过了风险档下限")

    def test_strict_alias_maps_to_full(self) -> None:
        """strict 映射成 full，刚好等于 R2 下限，应通过——映射方向搞反就会误判。"""
        codes = self._codes(Facts(sheets=[self._r2({"gateProfile": "strict"})]))
        self.assertNotIn("INV-32", codes, "strict 未按 full 映射")

    def test_alias_schema_enum_mirrors_enums(self) -> None:
        """别名的真相源在 enums，schema 只镜像；两边不一致时这条会先红。"""
        aliases = set((self.enums.get("gateProfileAliases") or {}).keys())
        self.assertEqual(aliases, {"light", "strict"})
        mirrored = set(self.registry.schemas["task-sheet"]["$defs"]["gateProfile"]["enum"]) - {None}
        self.assertTrue(aliases <= mirrored, "task-sheet 的 gateProfile 词表未镜像别名")
        self.assertTrue(set(self.enums.get("gateProfiles") or []) <= mirrored)


class TestV26SoloReview(RegistryCase):
    """v2.6.0：一人开发的自签路径。

    这一组测的是「降级有没有被声明、补偿控制有没有被真的检查」——不是「自签能不能过」。
    每条都只改一个字段，让判定翻转；否则反例通过可能只是被别的原因拦下的。
    """

    def _codes(self, facts: Facts) -> set[str]:
        return {code for code, _ in checks.invariants(self.registry, facts)}

    @staticmethod
    def _facts(approved_at: str, attestation, mode="self", signer="solo-owner",
               verdict_at="2026-12-13T09:00:00+08:00", risk="R2"):
        sheet = {"taskId": "EX-800", "riskClass": risk}
        receipt = {"taskId": "EX-800", "finalStatus": "completed", "modelIdentityRef": "MI-1"}
        approval = {
            "approvalId": "APR-8001",
            "taskId": "EX-800",
            "node": "final-review",
            "approverKind": "human",
            "decision": "approved",
            "approvedBy": signer,
            "approvedAt": approved_at,
        }
        if mode is not None:
            approval["reviewIndependence"] = mode
        if attestation is not None:
            approval["soloAttestation"] = attestation
        journal = [
            {"type": "verified", "taskId": "EX-800", "by": "solo-owner", "at": verdict_at},
        ]
        return Facts(
            sheets=[sheet],
            receipts=[receipt],
            approvals=[approval],
            journals=[("EX-800", journal)],
            model_identities=[{"identityId": "MI-1"}],
        )

    OK_ATTESTATION = {
        "coolingOffHours": 24,
        "rerunAfterApproval": True,
        "rollbackPlanRef": "docs/runbooks/rollback.md",
    }

    def test_declared_self_with_full_controls_passes(self) -> None:
        codes = self._codes(self._facts("2026-12-14T12:00:00+08:00", self.OK_ATTESTATION))
        self.assertNotIn("INV-29", codes, "补偿控制齐备的自签被误判违规")

    def test_self_signed_without_declaration_fails(self) -> None:
        codes = self._codes(self._facts("2026-12-14T12:00:00+08:00", None, mode=None))
        self.assertIn("INV-29", codes, "自签却不声明独立性未被拦截（把自签写成独立复核）")

    def test_declared_self_without_attestation_fails(self) -> None:
        codes = self._codes(self._facts("2026-12-14T12:00:00+08:00", None))
        self.assertIn("INV-29", codes, "声明 self 但缺 soloAttestation 未被拦截")

    def test_cooling_below_floor_fails(self) -> None:
        att = dict(self.OK_ATTESTATION, coolingOffHours=2)
        codes = self._codes(self._facts("2026-12-14T12:00:00+08:00", att))
        self.assertIn("INV-29", codes, "R2 自签冷却期低于 24h 下限未被拦截")

    def test_declared_cooling_not_actually_waited_fails(self) -> None:
        """声明 24h、实际只隔 2h：这才是自签最容易被糊弄过去的点。"""
        codes = self._codes(
            self._facts(
                "2026-12-14T11:00:00+08:00",
                self.OK_ATTESTATION,
                verdict_at="2026-12-14T09:00:00+08:00",
            )
        )
        self.assertIn("INV-29", codes, "声明冷却期长于实际间隔未被拦截")

    def test_missing_rerun_fails(self) -> None:
        att = dict(self.OK_ATTESTATION, rerunAfterApproval=False)
        codes = self._codes(self._facts("2026-12-14T12:00:00+08:00", att))
        self.assertIn("INV-29", codes, "自签未做签后重跑未被拦截")

    def test_r2_missing_rollback_fails(self) -> None:
        att = dict(self.OK_ATTESTATION, rollbackPlanRef=None)
        codes = self._codes(self._facts("2026-12-14T12:00:00+08:00", att))
        self.assertIn("INV-29", codes, "R2 自签缺回滚方案未被拦截")

    def test_independent_signer_needs_no_attestation(self) -> None:
        """真独立复核不该被自签那套要求拖住。"""
        codes = self._codes(
            self._facts("2026-12-14T12:00:00+08:00", None, mode="independent", signer="human-lead")
        )
        self.assertNotIn("INV-29", codes, "独立签发被按自签要求判违规")

    def test_unknown_independence_mode_fails(self) -> None:
        codes = self._codes(
            self._facts("2026-12-14T12:00:00+08:00", self.OK_ATTESTATION, mode="solo")
        )
        self.assertIn("INV-29", codes, "词表外的 reviewIndependence 未被拦截")


class TestCounterexampleAttribution(RegistryCase):
    """反例归因：把不变量求值摘掉后，每个反例登记的不变量码都必须消失。

    这是"反例驱动验证"的最后一环。反例只证明"有东西被拦下了"，不证明"是这条规则拦下的"。
    若某个反例在摘掉不变量的情况下仍然报出同一个 INV 码，说明它登记的预期与实际触发原因
    不是一回事——那种反例看着绿，其实早就失效了。
    """

    def test_invariant_codes_disappear_without_invariants(self) -> None:
        from conformance.acf_core import facts_from_dir

        expected = json.loads((ROOT / "conformance/expected.json").read_text(encoding="utf-8"))["fixtures"]
        fixtures = ROOT / "conformance/fixtures"
        weak: list[str] = []
        checked = 0
        for key, meta in sorted(expected.items()):
            want_inv = {code for code in meta.get("codes", []) if code.startswith("INV-")}
            if not want_inv:
                continue
            root = fixtures / key.rstrip("/")
            if not root.exists():
                continue
            facts = facts_from_dir(root, self.registry)
            produced = {code for code, _ in checks.invariants(self.registry, facts)}
            checked += 1
            if not (want_inv & produced):
                weak.append(f"{key} 期望 {sorted(want_inv)}，实际产出 {sorted(produced)}")
        self.assertGreater(checked, 20, f"参与归因的反例太少（{checked}），清单口径可能已漂移")
        self.assertEqual(weak, [], f"以下反例的不变量码不是由 invariants() 产出的：{weak}")


class TestDocNumberGuard(unittest.TestCase):
    """V21 判据本身：写错数要报、把句子删掉也要报。

    第二条比第一条重要。只查「数值对不上」的护栏，把整句删掉就能让它永久变绿——
    删断言同样是一种漂移（读者从此看不到这个数，也就没人再核对）。
    """

    def _run(self, docs: dict[str, str], enums: dict) -> checks.Report:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "schemas").mkdir()
            (root / "schemas/contract-enums.json").write_text(json.dumps(enums), encoding="utf-8")
            for name, text in docs.items():
                (root / name).write_text(text, encoding="utf-8")
            saved_root, saved_claims = checks.ROOT, checks.DOC_NUMBER_CLAIMS
            checks.ROOT = root
            checks.DOC_NUMBER_CLAIMS = [
                checks.DocNumberClaim(
                    "GLOSSARY.md", re.compile(r"(\d+) 个必须人批的时刻"), "approval_nodes", "schemas/contract-enums.json", "审批节点个数"
                ),
                checks.DocNumberClaim(
                    "GLOSSARY.md",
                    re.compile(r"有 (\d+) 类护栏（V1–V(\d+)）", re.M),
                    "approval_nodes",
                    "schemas/contract-enums.json",
                    "护栏条数与末位编号",
                    "approval_nodes",
                ),
            ]
            try:
                report = checks.Report()
                checks.check_doc_numbers(None, report)
            finally:
                checks.ROOT, checks.DOC_NUMBER_CLAIMS = saved_root, saved_claims
            return report

    ENUMS = {"approvalNodes": ["a", "b", "c"]}

    def test_wrong_number_fails(self) -> None:
        report = self._run({"GLOSSARY.md": "共 2 个必须人批的时刻。\n"}, self.ENUMS)
        self.assertTrue(report.failures, "数字写错却通过：V21 形同虚设")
        self.assertEqual({code for code, _ in report.failures}, {"V21"})
        self.assertIn("真相源是 3", report.failures[0][1])

    def test_correct_number_passes(self) -> None:
        report = self._run({"GLOSSARY.md": "共 3 个必须人批的时刻。\n有 3 类护栏（V1–V3）\n"}, self.ENUMS)
        self.assertEqual(report.failures, [], f"正确数字被判失败：{report.failures}")

    def test_deleted_sentence_fails(self) -> None:
        report = self._run({"GLOSSARY.md": "审批节点见 schemas/contract-enums.json。\n"}, self.ENUMS)
        self.assertTrue(report.failures, "断言被删掉却通过：删句子即可绕过护栏")
        self.assertIn("找不到", report.failures[0][1])

    def test_every_capture_group_is_checked(self) -> None:
        # 两个数字、其中一个错：必须报错（只比第一个数字会漏掉「V1–V20」这种区间末号）
        report = self._run({"GLOSSARY.md": "有 3 类护栏（V1–V2）\n"}, self.ENUMS)
        self.assertTrue(report.failures, "区间末号写错却通过：只校验了第一个捕获组")

    def test_repo_claims_are_satisfied(self) -> None:
        report = checks.Report()
        checks.check_doc_numbers(None, report)
        self.assertEqual(report.failures, [], f"仓内文档条数口径不一致：{report.failures}")


def contextlib_silence():
    """把被测 CLI 的打印吞掉，只留断言失败时的可读性。"""
    import contextlib
    import io

    return contextlib.redirect_stdout(io.StringIO())


class TestRebuildCli(unittest.TestCase):
    def test_rebuild_outside_repo(self) -> None:
        journal = "conformance/fixtures/valid/state-plane/journal.jsonl"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "index.json"
            proc = subprocess.run(
                [sys.executable, "conformance/rebuild_index.py", "--journal", journal, "--out", str(out)],
                cwd=ACF_ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, f"仓外输出失败：{proc.stderr.strip()}")
            self.assertTrue(out.exists(), "仓外输出未生成")
            self.assertIn("已重建", proc.stdout)


if __name__ == "__main__":
    unittest.main()
