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
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance import checks, state_projection  # noqa: E402
from conformance.acf_core import ROOT as ACF_ROOT, Facts, Registry, load_journal  # noqa: E402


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
        for key, targets in checks.MIRRORS:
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
