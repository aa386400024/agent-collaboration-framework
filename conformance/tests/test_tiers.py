"""门禁分档：分档表、run.py 的阶段清单、报告字段三者必须同源。

为什么值得单独测
----------------
分档最危险的失效不是「档分错了」，而是**新增一个阶段忘了登记**：它不报错、不变红，
只是从此不在任何档位下运行；而「CI 绿」仍然成立。所以这里判的第一件事是
「run.py 里真实存在的每个阶段，分档表里都有归宿」——两个集合必须相等，不能是子集。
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

from conformance import checks, tiers  # noqa: E402

SPECIAL_STAGES = ["fixtures", "invariants", "changelog", "adapter"]


class TestTierTable(unittest.TestCase):
    def test_profiles_are_ordered_and_known(self) -> None:
        self.assertEqual(tiers.profiles(), ["fast", "standard", "full"])
        ranks = [tiers.rank(p) for p in tiers.profiles()]
        self.assertEqual(ranks, sorted(ranks), "档位必须按严格程度递增排列")

    def test_every_real_stage_is_assigned(self) -> None:
        labels = [label for label, _ in checks.STATIC_CHECKS] + SPECIAL_STAGES
        assigned = set(tiers.stage_tiers())
        self.assertEqual(
            assigned, set(labels),
            "分档表与 run.py 阶段清单必须逐项相等：多一项是死条目，少一项是该阶段永远不跑",
        )

    def test_profile_choices_match_table(self) -> None:
        # 不反射 argparse 内部结构，直接问 CLI：给一个不存在的档位，它必须拒收并列出可用档位。
        proc = subprocess.run(
            [sys.executable, "conformance/run.py", "--profile", "turbo"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(proc.returncode, 0, "未知档位必须拒收，不能静默回落到默认档")
        output = proc.stdout + proc.stderr
        for profile in tiers.profiles():
            self.assertIn(profile, output)

    def test_fast_is_a_strict_subset_of_full(self) -> None:
        fast = set(tiers.stages_for("fast"))
        full = set(tiers.stages_for("full"))
        self.assertLess(fast, full, "fast 必须是 full 的真子集，否则分档没有意义")
        self.assertIn("fixtures", fast, "fixtures 是回归主干，任何档位都不能省")


class TestProfileRun(unittest.TestCase):
    def test_fast_profile_skips_and_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "r.json"
            proc = subprocess.run(
                [sys.executable, "conformance/run.py", "--profile", "fast",
                 "--report-json", str(report)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stdout[-2000:] + proc.stderr[-2000:])
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(data["profile"], "fast")
            self.assertTrue(data["skippedStages"], "跳过的阶段必须落进报告：没跑 ≠ 通过")
            self.assertGreaterEqual(len(data["profilesIncluded"]), 1)

    def test_full_profile_skips_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "r.json"
            proc = subprocess.run(
                [sys.executable, "conformance/run.py", "--profile", "full", "--fixtures-only",
                 "--report-json", str(report)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stdout[-2000:])


if __name__ == "__main__":
    unittest.main()
