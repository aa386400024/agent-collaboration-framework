"""对外入口件的判据测试：V18 自洽、A 码分级、CI 挂载取证、报告格式。

这四件事的共同点是「输出看起来都对」：生成物少一行没人看得出来，报告说 PASS 但
分错级也没人看得出来。所以这里逐条钉住判据本身，而不是钉住某次运行的结果。
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance import checks, gen_docs  # noqa: E402
from conformance.acf_core import Registry  # noqa: E402
from conformance.adapter import run_adapter  # noqa: E402


class TestGeneratedDocs(unittest.TestCase):
    def test_renders_are_deterministic(self) -> None:
        """同一份真相源渲染两次必须一模一样，否则漂移校验永远失败。"""
        first = gen_docs.targets()
        second = gen_docs.targets()
        self.assertEqual({p.name: c for p, c in first.items()}, {p.name: c for p, c in second.items()})

    def test_render_does_not_depend_on_file_presence(self) -> None:
        """渲染结果不能因为生成物已存在与否而变——否则第一次生成与第二次生成对不上。"""
        before = gen_docs.render_llms_index()
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "CONFORMANCE.md"
            probe.write_text("x", encoding="utf-8")
            original = gen_docs.CONFORMANCE_OUT
            gen_docs.CONFORMANCE_OUT = probe
            try:
                after = gen_docs.render_llms_index()
            finally:
                gen_docs.CONFORMANCE_OUT = original
        self.assertEqual(before, after)

    def test_every_invariant_is_enforced_or_explicitly_downgraded(self) -> None:
        rows = gen_docs.invariant_rows()
        # 条数不写死：写死会在每次新增不变量时变成一次纯粹的改数字仪式，
        # 而真正要守的是「目录里有几条，映射表里就有几行、且逐条可判」。
        self.assertEqual(len(rows), len(gen_docs.load_invariants()))
        for row in rows:
            self.assertIn(row["status"], {"ENFORCED", "DOCUMENTED ONLY"}, f"{row['id']} 未落地且未降级")
            if row["status"] == "ENFORCED":
                self.assertTrue(row["emitters"], f"{row['id']} 标为 ENFORCED 但没有实现")
                self.assertTrue(row["counterexamples"], f"{row['id']} 标为 ENFORCED 但没有反例")

    def test_hand_edited_generated_file_is_rejected(self) -> None:
        """手改生成物必须被 V18 抓到：这是「文档说 28 条、代码里 27 条」的入口。"""
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "CONFORMANCE.md"
            probe.write_text(gen_docs.render_conformance() + "\n| INV-99 | 手写的一行 | — | — | — | ENFORCED |\n", encoding="utf-8")
            original = gen_docs.CONFORMANCE_OUT
            gen_docs.CONFORMANCE_OUT = probe
            try:
                report = checks.Report()
                checks.check_entrypoints(Registry.load(), report)
            finally:
                gen_docs.CONFORMANCE_OUT = original
        drift = [m for c, m in report.failures if c == "V18" and "渲染结果不一致" in m]
        self.assertTrue(drift, "手改生成物没有被判为漂移")

    def test_repo_本身不漂移(self) -> None:
        report = checks.Report()
        checks.check_entrypoints(Registry.load(), report)
        self.assertEqual(report.failures, [], f"入口件与真相源不一致：{report.failures}")


class TestAdapterLevels(unittest.TestCase):
    def test_levels_cover_every_subcode(self) -> None:
        levels = run_adapter.level_map()
        registry = json.loads((ROOT / "conformance/guard-registry.json").read_text(encoding="utf-8"))
        v15 = next(g for g in registry["guards"] if g["id"] == "V15")
        self.assertEqual(
            set(levels),
            set(v15["subcodes"]),
            "level_map() 的键必须与注册表 V15.subcodes 完全一致（多一个没实现的码，少一个没登记的码，都算漂移）",
        )
        self.assertTrue(set(levels.values()) <= {"must", "should", "may"})
        # A10 在字典序里排在 A2 之前：这里按数字比较，不靠字符串排序。
        numbers = sorted(int(code[1:]) for code in levels)
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)), "A 码必须从 A1 连续编号，不许跳号")

    def test_should_level_does_not_block_under_must(self) -> None:
        report = run_adapter.AdapterReport()
        report.error("A7", "策略包断言命中")
        report.error("A3", "事件缺 verdict")
        blocking, advisory = run_adapter.partition(report, "must")
        self.assertEqual([c for c, _ in blocking], ["A3"], "must 档下 should 级不该阻断合并")
        self.assertEqual([c for c, _ in advisory], ["A7"], "should 级应作为建议单列")

    def test_all_level_blocks_everything(self) -> None:
        report = run_adapter.AdapterReport()
        report.error("A7", "策略包断言命中")
        blocking, advisory = run_adapter.partition(report, "all")
        self.assertEqual([c for c, _ in blocking], ["A7"])
        self.assertEqual(advisory, [])


class TestMachineReadableTemplate(unittest.TestCase):
    """机读模板也是分发件：它少一个字段，接入方就会照着少写一个字段。"""

    def test_receipt_json_template_is_under_v9(self) -> None:
        rels = [rel for rel, _, _ in checks.TEMPLATE_TARGETS]
        self.assertIn("templates/receipt.template.json", rels, "机读回执模板不在 V9 覆盖范围")

    def test_receipt_json_template_carries_model_identity(self) -> None:
        data = json.loads((ROOT / "templates/receipt.template.json").read_text(encoding="utf-8"))
        self.assertIn("modelIdentityRef", data, "模板缺 modelIdentityRef：R2 回执照抄必被 INV-30 判违约")


class TestChangelogGate(unittest.TestCase):
    """V11 的两种改动集来源，以及「拿不到改动集」时的行为。

    这里的核心不是「能不能判」，而是「判不了的时候说什么」：恒真的护栏与没有护栏的区别，
    只在有人真的改坏了规范面时才会显形，而那一刻已经晚了。
    """

    def _empty_git(self):
        import subprocess as _sp
        from unittest import mock

        fake = mock.Mock(returncode=0, stdout="", stderr="")
        return mock.patch.object(_sp, "run", return_value=fake)

    def test_clean_tree_is_a_failure_not_a_pass(self) -> None:
        with self._empty_git():
            report = checks.Report()
            checks.check_changelog(Registry.load(), report, True, None)
        self.assertTrue(
            any(c == "V11" and "无法判定" in m for c, m in report.failures),
            f"干净工作区下 V11 仍然静默通过：{report.failures}",
        )

    def test_explicit_base_judges_normally(self) -> None:
        import subprocess as _sp
        from unittest import mock

        fake = mock.Mock(returncode=0, stdout="docs/task-contract.md\n", stderr="")
        with mock.patch.object(_sp, "run", return_value=fake):
            report = checks.Report()
            checks.check_changelog(Registry.load(), report, True, "origin/main")
        self.assertTrue(report.failures, "改了规范面又没改 CHANGELOG，带基线时必须报错")
        self.assertIn("CHANGELOG.md 未更新", report.failures[0][1])


class TestAdapterCiHook(unittest.TestCase):
    def _report(self, manifest: dict, root: Path) -> run_adapter.AdapterReport:
        report = run_adapter.AdapterReport()
        run_adapter.check_ci(root, manifest, report)
        return report

    def test_missing_ci_declaration_is_must_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = self._report({}, Path(tmp))
        self.assertEqual([c for c, _ in report.errors], ["A8"])

    def test_workflow_must_call_the_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".ci").mkdir()
            (root / ".ci/flow.yml").write_text("jobs:\n  x:\n    steps:\n      - run: python conformance/run.py\n", encoding="utf-8")
            report = self._report(
                {"conformance": {"ci": {"workflowPath": ".ci/flow.yml", "command": "run_adapter"}}},
                root,
            )
        self.assertTrue(any("未调用 run_adapter" in m for _, m in report.errors), report.errors)

    def test_swallowed_failure_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "flow.yml").write_text("steps:\n  - run: run_adapter check\n    continue-on-error: true\n", encoding="utf-8")
            report = self._report({"conformance": {"ci": {"workflowPath": "flow.yml"}}}, root)
        self.assertTrue(any("吞掉失败" in m for _, m in report.errors), report.errors)

    def test_honest_workflow_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "flow.yml").write_text("steps:\n  - run: python -m conformance.adapter.run_adapter --manifest m.json --root .\n", encoding="utf-8")
            report = self._report({"conformance": {"ci": {"workflowPath": "flow.yml", "command": "run_adapter"}}}, root)
        self.assertEqual(report.errors, [])


class TestAdapterReports(unittest.TestCase):
    def _sample(self) -> tuple[run_adapter.AdapterReport, list, list]:
        report = run_adapter.AdapterReport()
        report.error("A3", "事件缺 verdict")
        report.warn("A4", "仍有任务停留在 working")
        blocking, advisory = run_adapter.partition(report, "must")
        return report, blocking, advisory

    def test_junit_is_wellformed_and_counts_failures(self) -> None:
        report, blocking, advisory = self._sample()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.xml"
            run_adapter.write_junit(out, report, blocking, advisory, Path("m.json"), Path("."))
            tree = ET.parse(out)
        suite = tree.getroot()
        self.assertEqual(suite.tag, "testsuite")
        self.assertGreaterEqual(int(suite.get("failures", "0")), 1)

    def test_html_marks_failure(self) -> None:
        report, blocking, advisory = self._sample()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.html"
            run_adapter.write_html(out, report, blocking, advisory, Path("m.json"), Path("."))
            text = out.read_text(encoding="utf-8")
        self.assertIn("FAIL", text)
        self.assertIn("需人工核验", text)
        self.assertIn("M1", text)

    def test_manual_checks_are_declared(self) -> None:
        ids = [item["id"] for item in run_adapter.MANUAL_CHECKS]
        self.assertEqual(ids, ["M1", "M2", "M3", "M4"])
        for item in run_adapter.MANUAL_CHECKS:
            self.assertTrue(item["question"].endswith("？"))
            self.assertTrue(item["why"])

    def test_example_manifest_passes_at_must_level(self) -> None:
        """仓内示例必须 0 阻断：它是接入 Agent 抄的模板。"""
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            report = run_adapter.evaluate(
                ROOT / "examples/example-adapter-manifest.json", ROOT, None, "must"
            )
        self.assertEqual(report.errors, [], f"示例清单未通过：{report.errors}")
        payload = buf.getvalue()
        self.assertIn("需人工核验", payload)


if __name__ == "__main__":
    unittest.main()
