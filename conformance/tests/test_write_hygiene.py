"""写文件的换行必须显式声明——这条是「结构上兜住」而不是「靠人记得」。

为什么单列一个文件
------------------
同一个失效模式在 2.7.0 和 2.7.1 各出现过一次：某脚本用 `write_text()` 写产物，漏了
`newline="\\n"`，在 Windows 上写出一份 CRLF 文件；V5 的扫描集包含「未跟踪且未被忽略」
的文件，于是**跑一次那个脚本，就让下一次闸门自举失败**。

两次都是「发现一处、修一处」。但同类写法还有第三处、第四处——补丁式修复的收敛速度
永远追不上新写的脚本。所以这里改成扫全部源码：只要 `.write_text(` 或 `open(..., "w")`
没有显式写 `newline=`，就判失败，并指出文件与行号。

为什么用 AST 而不是正则
----------------------
`write_text(` 可能跨行、参数里可能带括号，正则在这种地方很容易漏判——而漏判的后果
正是这个测试要防的东西。AST 只看调用节点与关键字参数，跨行与嵌套都不受影响。
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# 扫描面：产出物落进仓库的脚本，以及接入方会照抄的示例脚本。
SCAN_DIRS = [ROOT / "conformance", ROOT / "reviews" / "evidence"]
# 不参与判定的目录：
#   fixtures    反例集里"故意写坏的东西"，本来就不写文件
#   tests       单测的写入目标全部是 tempfile 临时目录（已逐处核对），不进仓、也不在 V5 的扫描集里
#   __pycache__ 编译产物
SKIP_PARTS = {"fixtures", "tests", "__pycache__"}


def write_calls(path: Path) -> list[int]:
    """返回该文件里「写文本但没声明 newline」的行号。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    bad: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        keywords = {kw.arg for kw in node.keywords if kw.arg}
        if name == "write_text":
            # pathlib 的 newline 只在 python 3.10+ 可用；本仓支持 >=3.11，所以没有豁免。
            if "newline" not in keywords:
                bad.append(node.lineno)
            continue
        if name != "open":
            continue
        # open() 只在文本写入模式下才涉及行尾：二进制模式（wb/ab）不转换
        mode = None
        if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
            mode = node.args[1].value
        for kw in node.keywords:
            if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                mode = kw.value.value
        if not isinstance(mode, str) or "w" not in mode or "b" in mode:
            continue
        if "newline" not in keywords:
            bad.append(node.lineno)
    return bad


class TestWriteHygiene(unittest.TestCase):
    def test_every_text_write_declares_newline(self) -> None:
        offenders: list[str] = []
        scanned = 0
        for base in SCAN_DIRS:
            if not base.exists():
                continue
            for path in sorted(base.rglob("*.py")):
                if SKIP_PARTS & set(path.parts):
                    continue
                scanned += 1
                for line in write_calls(path):
                    offenders.append(f"{path.relative_to(ROOT).as_posix()}:{line}")
        self.assertGreater(scanned, 8, f"扫描面只有 {scanned} 个文件，路径可能写错了：这个测试会假装通过")
        self.assertEqual(
            offenders,
            [],
            "这些写文件调用没声明 newline：Windows 上会产出 CRLF，"
            "而 V5 会扫到它并让下一次闸门自举失败。补 newline=\"\\n\" 即可：\n  " + "\n  ".join(offenders),
        )


if __name__ == "__main__":
    unittest.main()
