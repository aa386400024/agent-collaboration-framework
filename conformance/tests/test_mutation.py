"""变异测试：故意让判定失效，看反例集能不能抓到。

为什么单写一个文件
------------------
反例集的常规用法是「跑一遍，全绿」。但全绿有两种可能：
  (a) 闸门真的拦住了每个坏样本；
  (b) 闸门某处被改坏/写空，坏样本根本没被判定。
两者在输出上长得一模一样——都是 PASS。所以这里换一种问法：
**把某条判定挖掉之后，反例集还是全绿吗？** 如果还是全绿，说明这条判定对反例集没有贡献，
它就没有测试覆盖，等于没写。

这不是覆盖率工具：它不告诉你行覆盖率，只回答「少了这条判定，有没有人发现」。
锚点取自 `expected.json` 的登记，所以新增反例后自动进入射程，不用改这个文件。
"""

from __future__ import annotations

import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance import checks  # noqa: E402
from conformance import run as runner  # noqa: E402
from conformance.acf_core import Registry, load_json  # noqa: E402

EXPECTED = ROOT / "conformance/expected.json"


def run_fixtures() -> list[str]:
    """跑一遍 fixtures，返回失败单元列表（空表示全绿）。"""
    registry = Registry.load()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        _count, _report, problems = runner._run_fixtures(registry, verbose=False)
    return problems


def codes_expected(invariant_id: str) -> list[str]:
    """哪些反例登记了这条不变量：变异必须让这些单元全部失败。"""
    fixtures = load_json(EXPECTED).get("fixtures", {})
    return sorted(key for key, entry in fixtures.items() if invariant_id in (entry.get("codes") or []))


class TestMutation(unittest.TestCase):
    def test_baseline_is_green(self) -> None:
        """前置条件：未变异时必须全绿，否则后面的结论无意义。"""
        self.assertEqual(run_fixtures(), [], "基线不绿，变异测试的对照不成立")

    def test_crippling_schema_validation_is_caught(self) -> None:
        """把 schema 校验变成永远通过，契约类反例必须集体失守。"""
        original = Registry.validate

        def always_pass(self, name, instance):  # type: ignore[no-untyped-def]
            return []

        with mock.patch.object(Registry, "validate", always_pass):
            problems = run_fixtures()
        self.assertNotEqual(problems, [], "schema 校验被挖掉后反例仍全绿：契约类反例没有真正钉住校验逻辑")
        # 恢复后再跑一次，确认变异是可逆的环境问题，而不是把 repo 弄脏了
        self.assertEqual(original, Registry.validate)
        self.assertEqual(run_fixtures(), [])

    def test_removing_one_invariant_is_caught(self) -> None:
        """逐条挖掉不变量求值：登记了该条的反例必须随之失守。"""
        for invariant_id in ("INV-01", "INV-12", "INV-22", "INV-27"):
            targets = codes_expected(invariant_id)
            self.assertTrue(targets, f"{invariant_id} 没有登记任何反例，无法做变异")
            original = checks.invariants

            # 默认参数把循环变量绑进闭包：否则 patch 生效期间 invariant_id 已推进到下一轮，
            # 「挖掉哪一条」与「断言哪一条」会错位——测试仍然绿，但测的不是同一件事。
            def drop(reg, facts, _skip=invariant_id, _original=original):
                return [(code, message) for code, message in _original(reg, facts) if code != _skip]

            with mock.patch.object(checks, "invariants", drop):
                problems = run_fixtures()
            missing = set(targets) - set(problems)
            self.assertFalse(
                missing,
                f"挖掉 {invariant_id} 后这些反例仍然「通过」：{sorted(missing)}——说明它们不是被该条拦下的",
            )
        self.assertEqual(run_fixtures(), [])

    def test_disabling_neutrality_scan_is_caught(self) -> None:
        """V16 的反例必须真的由中性占位判定触发，而不是被别的检查顺手拦下。"""
        with mock.patch.object(checks, "neutrality_scan", lambda path, rules: []):
            problems = run_fixtures()
        self.assertTrue(
            any("neutrality" in key for key in problems),
            f"中性占位判定被关掉后，其反例仍通过（或由别的检查兜住）：{problems}",
        )
        self.assertEqual(run_fixtures(), [])

    def test_unknown_code_in_counterexample_is_caught(self) -> None:
        """登记一条不存在的预期错误码，闸门必须判「未产生预期错误码」。"""
        fixtures = load_json(EXPECTED).get("fixtures", {})
        key = sorted(k for k in fixtures if k.startswith("invalid/"))[0]
        patched = {**fixtures, key: {**fixtures[key], "codes": list(fixtures[key]["codes"]) + ["V99"]}}
        with mock.patch.object(checks, "Report", checks.Report):
            # 直接改内存里的登记表：绕过文件，只验判定路径
            real_load = runner.load_json
            with mock.patch.object(runner, "load_json", lambda p: patched if Path(p) == EXPECTED else real_load(p)):
                problems = run_fixtures()
        self.assertIn(key, problems, "预期错误码未产生时应当判失败")


if __name__ == "__main__":
    unittest.main()
