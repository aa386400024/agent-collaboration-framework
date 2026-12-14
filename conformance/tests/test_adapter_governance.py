"""适配层治理判定（A9 / A10 / 策略豁免 / 僵尸策略）的单元测试。

这四件事的共同点是「不做也不会立刻出错」：职责分离只写在散文里、锚点随文档改动静默悬空、
豁免登记完没人记得、规则 matching 条件写错后再也不触发。它们都不会让门禁变红，
所以必须各有一条测试钉住——否则下一次重构把它们删掉，没有人会发现。

运行：
    python -m unittest discover -s conformance/tests -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance.acf_core import Registry  # noqa: E402
from conformance.adapter import run_adapter  # noqa: E402


def _report() -> run_adapter.AdapterReport:
    return run_adapter.AdapterReport()


def _codes(report: run_adapter.AdapterReport, code: str) -> list[str]:
    return [message for c, message in report.errors if c == code]


class RoleBindingCase(unittest.TestCase):
    """A9：执行方与验收方是不是同一方。"""

    def test_undeclared_role_bindings_only_warn(self) -> None:
        report = _report()
        run_adapter.check_role_bindings({"projectId": "x"}, report)
        self.assertEqual(report.errors, [])
        self.assertTrue(any(code == "A9" for code, _ in report.warnings))

    def test_same_executor_and_reviewer_without_waiver_is_error(self) -> None:
        manifest = {
            "roleBindings": [
                {"role": "executor", "executor": "solo-dev"},
                {"role": "reviewer", "executor": "solo-dev"},
            ]
        }
        report = _report()
        run_adapter.check_role_bindings(manifest, report)
        self.assertEqual(len(_codes(report, "A9")), 1, report.errors)

    def test_waiver_must_carry_reason_and_approver(self) -> None:
        for waiver in ({}, {"reason": "单人开发"}, {"approvedBy": "大炮"}, {"reason": "", "approvedBy": "大炮"}):
            with self.subTest(waiver=waiver):
                manifest = {
                    "roleBindings": [
                        {"role": "executor", "executor": "solo-dev"},
                        {
                            "role": "reviewer",
                            "executor": "solo-dev",
                            "separationOfDuty": "waived",
                            "waiver": waiver,
                        },
                    ]
                }
                report = _report()
                run_adapter.check_role_bindings(manifest, report)
                self.assertEqual(len(_codes(report, "A9")), 1, report.errors)

    def test_full_waiver_passes(self) -> None:
        manifest = {
            "roleBindings": [
                {"role": "executor", "executor": "solo-dev"},
                {
                    "role": "reviewer",
                    "executor": "solo-dev",
                    "separationOfDuty": "waived",
                    "waiver": {"reason": "一人开发，无第二方可用", "approvedBy": "大炮"},
                },
            ]
        }
        report = _report()
        run_adapter.check_role_bindings(manifest, report)
        self.assertEqual(report.errors, [])

    def test_one_role_cannot_have_two_executors(self) -> None:
        manifest = {
            "roleBindings": [
                {"role": "executor", "executor": "a"},
                {"role": "executor", "executor": "b"},
            ]
        }
        report = _report()
        run_adapter.check_role_bindings(manifest, report)
        self.assertEqual(len(_codes(report, "A9")), 1, report.errors)


class PolicyAnchorCase(unittest.TestCase):
    """A10：锚点是否仍然指向真内容。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_undeclared_anchors_only_warn(self) -> None:
        report = _report()
        run_adapter.check_policy_anchors(self.root, {"projectId": "x"}, report)
        self.assertEqual(report.errors, [])
        self.assertTrue(any(code == "A10" for code, _ in report.warnings))

    def test_missing_file_is_error(self) -> None:
        manifest = {"policyAnchors": [{"file": "docs/none.md", "anchor": "x", "rule": "y"}]}
        report = _report()
        run_adapter.check_policy_anchors(self.root, manifest, report)
        self.assertEqual(len(_codes(report, "A10")), 1, report.errors)

    def test_rewritten_clause_is_detected(self) -> None:
        doc = self.root / "docs" / "rule.md"
        doc.parent.mkdir(parents=True)
        doc.write_text("# 规则\n\n旧条款：必须双人复核。\n", encoding="utf-8", newline="\n")
        manifest = {"policyAnchors": [{"file": "docs/rule.md", "anchor": "必须双人复核", "rule": "y"}]}
        report = _report()
        run_adapter.check_policy_anchors(self.root, manifest, report)
        self.assertEqual(report.errors, [])

        doc.write_text("# 规则\n\n新条款：单人复核即可。\n", encoding="utf-8", newline="\n")
        report = _report()
        run_adapter.check_policy_anchors(self.root, manifest, report)
        self.assertEqual(len(_codes(report, "A10")), 1, report.errors)


class CiMountCase(unittest.TestCase):
    """A8：门禁挂载取证。判据只认正文，不认注释。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".github" / "workflows").mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _manifest(self, workflow: str | None = ".github/workflows/gate.yml") -> dict:
        conformance: dict = {}
        if workflow:
            conformance["ci"] = {"workflowPath": workflow}
        return {"conformance": conformance}

    def _write(self, body: str) -> None:
        (self.root / ".github" / "workflows" / "gate.yml").write_text(body, encoding="utf-8", newline="\n")

    def test_missing_declaration_is_error(self) -> None:
        report = _report()
        run_adapter.check_ci(self.root, self._manifest(None), report)
        self.assertEqual(len(_codes(report, "A8")), 1, report.errors)

    def test_gate_that_swallows_failures_is_error(self) -> None:
        self._write("jobs:\n  a:\n    steps:\n      - run: python -m conformance.adapter.run_adapter || true\n")
        report = _report()
        run_adapter.check_ci(self.root, self._manifest(), report)
        self.assertEqual(len(_codes(report, "A8")), 1, report.errors)

    def test_explaining_the_pattern_in_a_comment_is_not_a_violation(self) -> None:
        # 实测踩过：workflow 头顶的说明文字提到 continue-on-error: true，被判成吞失败。
        # 注释不执行，不该成为证据。
        self._write(
            "# 说明：同目录的 full.yml 里有一个按设计非阻断的步骤（continue-on-error: true）\n"
            "jobs:\n  a:\n    steps:\n      - run: python -m conformance.adapter.run_adapter  # 不要加 || true\n"
        )
        report = _report()
        run_adapter.check_ci(self.root, self._manifest(), report)
        self.assertEqual(_codes(report, "A8"), [], report.errors)

    def test_command_only_in_a_comment_is_not_evidence(self) -> None:
        self._write("# 以后可以跑 run_adapter\njobs:\n  a:\n    steps:\n      - run: echo hi\n")
        report = _report()
        run_adapter.check_ci(self.root, self._manifest(), report)
        self.assertEqual(len(_codes(report, "A8")), 1, report.errors)


class ExemptionCase(unittest.TestCase):
    """策略豁免：引用必须真实存在、必须到期，过期按原级别阻断。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.registry = Registry.load()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, rules: list[dict], exemptions: list[dict], sheets: list[dict]) -> run_adapter.AdapterReport:
        pack = {
            "fileKind": "policy-pack",
            "packId": "POLPACK-test",
            "version": "1.0.0",
            "rules": rules,
            "exemptions": exemptions,
        }
        packs_dir = self.root / "policies"
        packs_dir.mkdir(exist_ok=True)
        (packs_dir / "test.policy.json").write_text(json.dumps(pack, ensure_ascii=False), encoding="utf-8", newline="\n")
        manifest = {
            "policies": [{"packId": "POLPACK-test", "path": "policies/test.policy.json", "severity": "error"}]
        }
        report = _report()
        run_adapter.check_policies(self.registry, self.root, manifest, report, sheets)
        return report

    @staticmethod
    def _rule(rule_id: str = "POL-01", severity: str = "error", scope: str = "src/**") -> dict:
        return {
            "id": rule_id,
            "description": "范围必须覆盖 src",
            "severity": severity,
            "when": {"scopeTouches": [scope]},
            "require": {"scopeMustInclude": [{"pattern": "src/core/**", "reason": "核心逻辑漏评"}]},
            "message": "范围缺 src/core/**",
        }

    @staticmethod
    def _sheet() -> dict:
        return {
            "taskId": "AF-001",
            "type": "feature",
            "riskClass": "R1",
            "createdAt": datetime.now(UTC).isoformat(),
            "scope": {"files": ["src/api/handler.py"], "match": "glob"},
        }

    def test_hit_without_exemption_is_error(self) -> None:
        report = self._run([self._rule()], [], [self._sheet()])
        self.assertEqual(len(_codes(report, "A7")), 1, report.errors)

    def test_active_exemption_downgrades_to_warning(self) -> None:
        exemption = {
            "ruleId": "POL-01",
            "reason": "存量迁移中",
            "owner": "大炮",
            "expiresAt": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
        }
        report = self._run([self._rule()], [exemption], [self._sheet()])
        self.assertEqual([c for c, _ in report.errors if c == "A7"], [], report.errors)
        self.assertTrue(any(code == "A7" and "已豁免" in message for code, message in report.warnings), report.warnings)

    def test_expired_exemption_blocks_again(self) -> None:
        exemption = {
            "ruleId": "POL-01",
            "reason": "存量迁移中",
            "owner": "大炮",
            "expiresAt": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
        }
        report = self._run([self._rule()], [exemption], [self._sheet()])
        messages = _codes(report, "A7")
        self.assertTrue(any("过期" in message for message in messages), messages)

    def test_exemption_for_unknown_rule_is_error(self) -> None:
        exemption = {
            "ruleId": "POL-99",
            "reason": "手滑",
            "owner": "大炮",
            "expiresAt": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
        }
        report = self._run([self._rule()], [exemption], [self._sheet()])
        self.assertTrue(any("不存在" in message for message in _codes(report, "A7")), report.errors)

    def test_rule_that_never_matches_is_reported_as_zombie(self) -> None:
        report = self._run([self._rule(scope="nowhere/**")], [], [self._sheet()])
        self.assertEqual(report.errors, [])
        self.assertTrue(any("僵尸策略" in message for _, message in report.warnings), report.warnings)


if __name__ == "__main__":
    unittest.main()
