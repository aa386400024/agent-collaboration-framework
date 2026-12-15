"""V22「接入指引同源」的仓库级证据：故意改坏指引，断言闸门随之变红。

为什么是单测而不是 fixtures
----------------------------
对象级护栏（V1–V9、V14、V16）可以用 `conformance/fixtures/invalid/` 造一份坏契约；
仓库级护栏的输入是**整仓**，没有「一份坏契约」可造。这里的做法是：把两份指引文件
复制到临时目录，故意改坏一处，断言检查随之报红；再断言没改坏时是干净的。

改的是哪几处，是挑过的：槽位缺一个、手册与清单的步骤 id 对不上、手册里冒出一个
没人声明的占位符、指引提到一个不存在的仓内路径、两仓互指的地址被改掉、兼容区间
把当前框架版本排除在外、验收口径被删空——每一处都是「照着做的人会卡住」的真实故障模式。
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance import checks  # noqa: E402
from conformance.acf_core import Registry  # noqa: E402


def _rewrite(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise AssertionError(f"改坏用的锚点不存在，改动会落空：{old!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


class TestOnboardingGuide(unittest.TestCase):
    """每条用例只断言一件事：改坏这一处，V22 必须报红。"""

    def _run(self, mutate_doc=None, mutate_plan=None) -> list[str]:
        """在临时目录里跑一遍 V22，返回失败消息列表。"""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            doc = base / "agent-onboarding.md"
            plan_path = base / "agent-onboarding.json"
            readme = base / "README.md"
            shutil.copyfile(checks.ONBOARDING_DOC, doc)
            shutil.copyfile(checks.ONBOARDING_JSON, plan_path)
            shutil.copyfile(checks.ONBOARDING_README, readme)

            if mutate_doc is not None:
                mutate_doc(doc)
            if mutate_plan is not None:
                plan = json.loads(plan_path.read_text(encoding="utf-8"))
                mutate_plan(plan)
                plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            report = checks.Report()
            with (
                mock.patch.object(checks, "ONBOARDING_DOC", doc),
                mock.patch.object(checks, "ONBOARDING_JSON", plan_path),
                mock.patch.object(checks, "ONBOARDING_README", readme),
            ):
                checks.check_onboarding(Registry.load(), report)
            return [message for code, message in report.failures if code == "V22"]

    def test_baseline_is_clean(self) -> None:
        """基线：仓内两份指引必须自洽，否则后面的对照不成立。"""
        failures = self._run()
        self.assertEqual(failures, [], "接入指引基线不干净：手册与机读清单对不上")

    def test_missing_slot_is_caught(self) -> None:
        """清单里少声明一个槽位：手册照抄命令时会替不掉那个占位符。"""
        failures = self._run(mutate_plan=lambda plan: plan["slots"].pop())
        self.assertTrue(failures, "少声明一个槽位时 V22 没有报红")
        self.assertIn("槽位", " ".join(failures))

    def test_unknown_placeholder_is_caught(self) -> None:
        """手册里冒出一个没人声明的占位符：接入方无从知道该填什么。"""
        failures = self._run(mutate_doc=lambda doc: _rewrite(doc, "## 0. 三分钟定位", "占位：<没声明的槽位>\n\n## 0. 三分钟定位"))
        self.assertTrue(failures, "手册出现未声明占位符时 V22 没有报红")
        self.assertIn("未声明的占位符", " ".join(failures))

    def test_step_id_mismatch_is_caught(self) -> None:
        """手册改了步骤标题而清单没改：两处说的不是同一件事。"""
        failures = self._run(mutate_doc=lambda doc: _rewrite(doc, "### A1 · 取渲染器仓", "### A9 · 取渲染器仓"))
        self.assertTrue(failures, "步骤 id 对不上时 V22 没有报红")
        self.assertIn("手册步骤与机读清单不一致", " ".join(failures))

    def test_nonexistent_repo_path_is_caught(self) -> None:
        """指引提到一个不存在的仓内路径：照着做的人会在这里卡住。"""
        failures = self._run(mutate_doc=lambda doc: _rewrite(doc, "## 0. 三分钟定位", "见 `docs/does-not-exist.md`。\n\n## 0. 三分钟定位"))
        self.assertTrue(failures, "指引提到不存在的路径时 V22 没有报红")
        self.assertIn("仓内路径不存在", " ".join(failures))

    def test_broken_cross_reference_is_caught(self) -> None:
        """两仓互指的地址被改掉：README 与机读清单的交叉引用就断了。"""
        def mutate(plan: dict) -> None:
            for repo in plan["repos"]:
                if repo["role"] == "renderer":
                    repo["url"] = "https://example.invalid/other-kit"

        failures = self._run(mutate_plan=mutate)
        self.assertTrue(failures, "交叉引用断裂时 V22 没有报红")
        self.assertIn("两仓互指的约定断了", " ".join(failures))

    def test_version_range_must_contain_current_version(self) -> None:
        """兼容区间把当前框架版本排除在外：这份指引对自己所在的版本就是假的。"""
        failures = self._run(mutate_plan=lambda plan: plan.update(frameworkVersionRange=">=9.0.0 <10.0.0"))
        self.assertTrue(failures, "兼容区间不含当前版本时 V22 没有报红")
        self.assertIn("不含当前框架版本", " ".join(failures))

    def test_acceptance_criteria_required(self) -> None:
        """验收口径被删空：接入方会把「自查表全打勾」当凭证。"""
        failures = self._run(mutate_plan=lambda plan: plan.update(acceptance={"credential": "x"}))
        self.assertTrue(failures, "验收口径缺失时 V22 没有报红")
        self.assertIn("acceptance", " ".join(failures))

    # ---------------------------------------------------------------- 自包含性

    def test_manifest_template_must_match_truth(self) -> None:
        """手册内嵌的骨架与机读副本不一致：同一份东西写了两个版本，照抄的人不知道听谁的。"""
        failures = self._run(mutate_doc=lambda doc: _rewrite(doc, '"projectId": "<项目标识>"', '"projectId": "<另一个标识>"'))
        self.assertTrue(failures, "手册骨架与机读副本不一致时 V22 没有报红")
        self.assertIn("清单骨架与机读副本的 manifestTemplate 不一致", " ".join(failures))

    def test_manifest_template_must_pass_schema(self) -> None:
        """内嵌骨架必须真的满足清单契约：照抄的接入方不该拿到一份过不了 schema 的样例。"""
        failures = self._run(mutate_doc=lambda doc: _rewrite(doc, '"schemaVersion": "1.4.0"', '"schemaVersion": "1.4"'))
        self.assertTrue(failures, "内嵌骨架不合契约时 V22 没有报红")
        self.assertIn("不满足 adapter-manifest 契约", " ".join(failures))

    def test_contract_versions_must_match_truth_source(self) -> None:
        """手册声明的契约版本必须等于真相源：写错版本等于让接入方按错的标准自证。"""
        def mutate(plan: dict) -> None:
            plan["contractRequirements"][0]["version"] = "0.0.1"

        failures = self._run(mutate_plan=mutate)
        self.assertTrue(failures, "契约版本与真相源不符时 V22 没有报红")
        self.assertIn("手册声明的契约 adapter-manifest 版本", " ".join(failures))


if __name__ == "__main__":
    unittest.main()
