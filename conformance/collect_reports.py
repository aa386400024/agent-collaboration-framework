"""跨项目合规台账入口：收报告 → 校验 → 重算看板。

用法：
    # 日常：把各接入仓 CI 回传的报告丢进 compliance/reports/，然后
    python conformance/collect_reports.py
    # 周检（缺报、陈旧也算失败）
    python conformance/collect_reports.py --strict
    # 指定收件箱与输出（测试与演练用）
    python conformance/collect_reports.py --inbox /tmp/reports --ledger /tmp/ledger.json --dashboard /tmp/D.md

退出码：0 台账可用；1 有「红」（`--strict` 下还包括陈旧 / 缺报 / 非法 / 未登记）。

不收网络、不拉 GitHub：报告由接入仓 CI 推到本仓收件箱，或由人手工搬运。
这样「谁在什么时候说了什么」始终有文件留痕，而不是取决于此刻的 API 返回值。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

FRAMEWORK_ROOT = Path(__file__).resolve().parents[1]
if str(FRAMEWORK_ROOT) not in sys.path:  # 作为脚本直跑时补路径
    sys.path.insert(0, str(FRAMEWORK_ROOT))

from conformance import ledger as L  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ACF 跨项目合规台账")
    parser.add_argument("--inbox", default=str(L.INBOX_PATH), help="报告收件箱（默认 compliance/reports）")
    parser.add_argument("--registry", default=str(L.REGISTRY_PATH), help="接入仓清单（默认 compliance/registry.json）")
    parser.add_argument("--ledger", default=str(L.LEDGER_PATH), help="台账输出路径（默认 compliance/ledger.json）")
    parser.add_argument("--dashboard", default=str(L.DASHBOARD_PATH), help="看板输出路径（默认 compliance/DASHBOARD.md）")
    parser.add_argument("--now", default=None, help="台账时刻（ISO 8601，默认取报告里最晚的 generatedAt）")
    parser.add_argument("--max-age-hours", type=int, default=None, help="全局超龄阈值（默认取清单 defaults）")
    parser.add_argument("--strict", action="store_true", help="陈旧 / 缺报 / 非法 / 未登记 也算失败")
    parser.add_argument("--check", action="store_true", help="只比对不写盘：仓内台账与看板必须等于重算结果")
    parser.add_argument("--print", dest="print_summary", action="store_true", help="把看板打到 stdout")
    args = parser.parse_args(argv)

    registry = L.load_registry(Path(args.registry))
    now = None
    if args.now:
        now = datetime.fromisoformat(args.now.replace("Z", "+00:00"))
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
    built = L.collect(inbox=Path(args.inbox), registry=registry, now=now, max_age_hours=args.max_age_hours)

    if args.check:
        stale: list[str] = []
        for path, expected in ((Path(args.ledger), L.dumps(built)), (Path(args.dashboard), L.render_dashboard(built))):
            if not path.is_file():
                stale.append(f"{path.name} 缺失")
                continue
            if path.read_text(encoding="utf-8") != expected:
                stale.append(f"{path.name} 与收件箱重算结果不一致")
        for message in stale:
            print(f"  DRIFT {message}", file=sys.stderr)
        if stale:
            print("请在本机跑 python conformance/collect_reports.py 重新生成并提交", file=sys.stderr)
            return 1
        print(f"台账与看板均与收件箱一致（{len(built['repos'])} 个接入仓，asOf {built['asOf']}）")
        return 0

    ledger_path, dashboard_path = L.write_outputs(built, Path(args.ledger), Path(args.dashboard))
    totals = built["totals"]
    summary = " / ".join(f"{L.STATUS_LABEL[s]} {totals.get(s, 0)}" for s in L.STATUS_ORDER)
    print(f"接入仓 {len(built['repos'])} 个：{summary}")
    print(f"报告：收 {built['reports']['accepted']} / 拒 {built['reports']['rejected']} / 被取代 {built['reports']['superseded']}")
    for row in built["repos"]:
        if row["status"] != "green":
            note = "；".join(row.get("issues") or [])
            print(f"  {L.STATUS_LABEL[row['status']]} {row['repo']}：{note}")
    print(f"台账：{ledger_path}")
    print(f"看板：{dashboard_path}")
    if args.print_summary:
        print()
        print(L.render_dashboard(built))
    code = L.exit_code(built, strict=args.strict)
    if code:
        scope = "（--strict：陈旧 / 缺报 / 非法 / 未登记均计失败）" if args.strict else "（默认只拦红；周检请加 --strict）"
        print(f"结果：FAIL{scope}")
    else:
        print("结果：PASS")
    return code


if __name__ == "__main__":
    raise SystemExit(main())