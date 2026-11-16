"""从事件日志重建状态索引投影。

用法：
    python conformance/rebuild_index.py --journal state/journal.jsonl --out state/index.json
    python conformance/rebuild_index.py --journal ... --out ... --stamp   # 写入 rebuiltAt

幂等：不加 --stamp 时重建结果逐字节一致（rebuiltAt 恒为 null）。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from conformance import state_projection
    from conformance.acf_core import ROOT, load_journal, rel
else:  # pragma: no cover
    from . import state_projection
    from .acf_core import ROOT, load_journal, rel


def _show(path: Path) -> str:
    """仓库内显示相对路径，仓库外（如 CI 的 $RUNNER_TEMP）显示绝对路径。

    不能直接用 rel()：它对仓库外路径抛 ValueError，会让"重建成功但打印崩"的
    失败出现在 CI 里，掩盖真正的结果。
    """
    try:
        return rel(path)
    except ValueError:
        return path.resolve().as_posix()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="重建状态索引")
    parser.add_argument("--journal", required=True, help="事件日志路径（相对仓库根或绝对路径）")
    parser.add_argument("--out", required=True, help="输出索引路径")
    parser.add_argument("--stamp", action="store_true", help="把 rebuiltAt 写为当前时间（默认留 null 保证可复现）")
    args = parser.parse_args(argv)

    journal = Path(args.journal)
    if not journal.is_absolute():
        journal = ROOT / journal
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out

    events = load_journal(journal)
    try:
        index = state_projection.project(events, _show(journal))
    except state_projection.ProjectionError as exc:
        print(f"投影失败：{exc}", file=sys.stderr)
        return 2
    if args.stamp:
        index["projection"]["rebuiltAt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(index, ensure_ascii=False, indent=2) + "\n"
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"已重建 {_show(out)}：任务 {len(index['tasks'])}、归档 {len(index['archivedTasks'])}、末条事件 {index['projection']['lastEventSeq']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
