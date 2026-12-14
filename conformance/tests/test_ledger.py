"""合规台账（conformance/ledger.py + collect_reports.py）的判据回归。

这些用例锁的是台账口径里最容易被人悄悄改坏的四件事：
  1. 状态怎么算（红 / 陈旧 / 缺报 / 非法 / 未登记）；
  2. 同一仓多份报告取哪一份；
  3. 重算是否确定（V19 靠它逐字段比对，不确定就等于天天误报）；
  4. 非法报告是被拒收，而不是被当成通过或直接消失。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from conformance import ledger as L

REPO = "example-owner/example-repo"


def registry(entries: list[dict] | None = None) -> dict:
    return {
        "fileKind": "compliance-registry",
        "schemaVersion": "1.0.0",
        "defaults": {"cadenceHours": 168, "level": "must"},
        "entries": entries
        if entries is not None
        else [{"repo": REPO, "role": "示例", "cadenceHours": 168, "level": "must"}],
    }


def report(
    *,
    generated_at: str = "2026-12-14T03:00:00+00:00",
    commit: str = "a" * 40,
    result: str = "PASS",
    blocking: int = 0,
    advisory: int = 0,
    repo: str = REPO,
    level: str = "must",
) -> dict:
    return {
        "tool": "acf-adapter-conformance",
        "reportVersion": "1.2.0",
        "generatedAt": generated_at,
        "manifest": "adapter-manifest.json",
        "root": ".",
        "level": level,
        "provenance": {"repo": repo, "commit": commit, "frameworkVersion": "2.4.0"},
        "checks": 10,
        "blocking": blocking,
        "advisory": advisory,
        "warnings": 0,
        "result": result,
        "exitCode": 0 if result == "PASS" else 1,
        "blocking_detail": [] if not blocking else [{"code": "A3", "message": "示例阻断"}],
        "advisory_detail": [],
        "warnings_detail": [],
        "manualChecks": [{"id": "M1", "question": "远端分支保护是否真的开启？"}],
        "note": "全自动通过不等于完全合规。",
    }


class LedgerTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.inbox = Path(self._tmp.name) / "reports"
        self.inbox.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def drop(self, name: str, payload: dict) -> None:
        (self.inbox / name).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def build(self, now: datetime | None = None, reg: dict | None = None) -> dict:
        return L.collect(inbox=self.inbox, registry=reg or registry(), now=now)

    # ---------------------------------------------------------------- 状态口径

    def test_empty_inbox_is_missing_not_green(self):
        built = self.build(now=datetime(2026, 12, 14, tzinfo=timezone.utc))
        self.assertEqual(built["totals"]["missing"], 1)
        self.assertEqual(built["totals"]["green"], 0)
        self.assertEqual(built["asOf"], "2026-12-14T00:00:00+00:00")
        # 缺报不阻断日常闸门（否则「还没接入」会让所有人的合并变红），但周检必须失败。
        self.assertEqual(L.exit_code(built), 0)
        self.assertEqual(L.exit_code(built, strict=True), 1)

    def test_valid_pass_is_green(self):
        self.drop("r.json", report())
        built = self.build()
        self.assertEqual(built["repos"][0]["status"], "green")
        self.assertEqual(L.exit_code(built), 0)
        self.assertEqual(built["repos"][0]["lastReport"]["commit"], "a" * 40)

    def test_fail_is_red_and_blocks(self):
        self.drop("r.json", report(result="FAIL", blocking=2))
        built = self.build()
        self.assertEqual(built["repos"][0]["status"], "red")
        self.assertEqual(L.exit_code(built), 1)

    def test_stale_needs_strict_to_fail(self):
        self.drop("r.json", report(generated_at="2026-12-01T00:00:00+00:00"))
        built = self.build(now=datetime(2026, 12, 14, tzinfo=timezone.utc))
        self.assertEqual(built["repos"][0]["status"], "stale")
        self.assertEqual(L.exit_code(built), 0)
        self.assertEqual(L.exit_code(built, strict=True), 1)

    def test_unregistered_report_is_unknown_and_strict_fails(self):
        self.drop("r.json", report(repo="someone-else/other-repo"))
        built = self.build()
        statuses = {row["repo"]: row["status"] for row in built["repos"]}
        self.assertEqual(statuses["someone-else/other-repo"], "unknown")
        self.assertEqual(statuses[REPO], "missing")
        self.assertEqual(L.exit_code(built, strict=True), 1)

    # ---------------------------------------------------------------- 合法性

    def test_contradictory_report_is_rejected(self):
        """PASS 却有阻断项：合法 JSON，但不成立。"""
        self.drop("bad.json", report(result="PASS", blocking=3))
        built = self.build()
        self.assertEqual(built["reports"]["accepted"], 0)
        self.assertEqual(built["reports"]["rejected"], 1)
        self.assertIn("自相矛盾", built["rejected"][0]["errors"][0])
        self.assertEqual(built["repos"][0]["status"], "invalid")

    def test_report_without_provenance_is_rejected(self):
        payload = report()
        payload["provenance"].pop("commit")
        self.drop("noprov.json", payload)
        built = self.build()
        self.assertEqual(built["reports"]["rejected"], 1)
        self.assertTrue(any("commit" in err for err in built["rejected"][0]["errors"]))

    def test_future_clock_does_not_shift_staleness(self):
        """报告时间在未来时，龄期为负——只影响显示，不应把状态判成陈旧。"""
        future = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(timespec="seconds")
        self.drop("future.json", report(generated_at=future))
        built = self.build(now=datetime.now(timezone.utc))
        self.assertEqual(built["repos"][0]["status"], "green")
        self.assertLess(built["repos"][0]["lastReport"]["ageHours"], 0)

    # ---------------------------------------------------------------- 去重与确定性

    def test_newest_report_wins_and_supersedes(self):
        self.drop("old.json", report(generated_at="2026-12-10T00:00:00+00:00", commit="b" * 40, result="FAIL", blocking=1))
        self.drop("new.json", report(generated_at="2026-12-13T00:00:00+00:00", commit="c" * 40))
        built = self.build()
        row = built["repos"][0]
        self.assertEqual(row["status"], "green")
        self.assertEqual(row["lastReport"]["commit"], "c" * 40)
        self.assertEqual(row["reports"], 2)
        self.assertEqual(built["reports"]["superseded"], 1)

    def test_recompute_is_deterministic(self):
        self.drop("a.json", report())
        first = self.build()
        second = self.build()
        self.assertEqual(L.canonical(first), L.canonical(second))
        self.assertEqual(L.render_dashboard(first), L.render_dashboard(second))

    def test_ledger_does_not_depend_on_file_names(self):
        """归属只认 provenance.repo：文件名不参与判定。"""
        self.drop("任意名字.json", report())
        built = self.build()
        self.assertEqual(built["repos"][0]["status"], "green")
        self.assertEqual(built["repos"][0]["repo"], REPO)


class RegistryTest(unittest.TestCase):
    def test_repo_must_be_owner_slash_name(self):
        errors = L.validate_registry(
            {"fileKind": "compliance-registry", "entries": [{"repo": "not-a-repo", "role": "x", "level": "must", "cadenceHours": 1}]}
        )
        self.assertTrue(any("owner/name" in err for err in errors))

    def test_duplicate_entry_rejected(self):
        entry = {"repo": REPO, "role": "x", "level": "must", "cadenceHours": 1}
        errors = L.validate_registry({"fileKind": "compliance-registry", "entries": [entry, dict(entry)]})
        self.assertTrue(any("重复" in err for err in errors))

    def test_missing_cadence_without_default_is_rejected(self):
        errors = L.validate_registry(
            {"fileKind": "compliance-registry", "entries": [{"repo": REPO, "role": "x", "level": "must"}]}
        )
        self.assertTrue(any("cadenceHours" in err for err in errors))


class DashboardTest(unittest.TestCase):
    def test_dashboard_states_its_own_limits(self):
        built = L.collect(
            inbox=Path(tempfile.mkdtemp()),
            registry=registry(),
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
        )
        text = L.render_dashboard(built)
        self.assertIn("勿手改", text)
        self.assertIn("不证明", text)
        self.assertIn("缺报", text)

    def test_rejected_reports_are_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp)
            (inbox / "bad.json").write_text("{not json", encoding="utf-8")
            built = L.collect(inbox=inbox, registry=registry(), now=datetime(2026, 12, 14, tzinfo=timezone.utc))
            text = L.render_dashboard(built)
            self.assertIn("被拒报告", text)
            self.assertIn("bad.json", text)


if __name__ == "__main__":
    unittest.main()