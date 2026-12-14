"""门禁分档：把检查阶段按风险档分层。

为什么要有这个模块
------------------
在 R2 上跑全量闸门是对的，但把 R2 的代价摊到每一次改注释上就不对了：
执行者会因为「跑一次要几分钟」而开始绕过闸门，而绕过一旦成为习惯，
闸门就从「证据」退化成「形式」。分档要解决的正是这个退化。

三条边界必须写清，否则分档会变成放水：

1. **档位只决定跑哪些阶段，不改变判定强度。** 每一档内部都是全量判定、
   失败即阻断；不存在「fast 档只报警不阻断」。
2. **档位有下限。** 风险档到门禁档的映射在 `contract-enums.json` 的
   `gateProfileFloor`，任务单显式声明的档位不得低于它（INV-32）。
3. **分档表必须完备。** 每个阶段恰好属于一档，谁也不许「没被分到任何档」
   而悄悄消失（V20）。新增检查却忘了分档，会直接让闸门失败。

真相源是 `conformance/tiers.json`（数据），本模块只做只读包装。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
TIERS = ROOT / "conformance/tiers.json"


@lru_cache(maxsize=1)
def load() -> dict[str, Any]:
    return json.loads(TIERS.read_text(encoding="utf-8"))


def profiles() -> list[str]:
    """档位词表（按从轻到重排序）。"""
    return list(load().get("profiles") or [])


def rank(profile: str) -> int:
    """档位权重；未知档名返回 -1（调用方据此判非法）。"""
    order = profiles()
    return order.index(profile) if profile in order else -1


def stage_tiers() -> dict[str, str]:
    return dict(load().get("stageTiers") or {})


def stages_for(profile: str) -> set[str]:
    """该档位下应运行的阶段集合：权重不高于该档的全部阶段。"""
    limit = rank(profile)
    if limit < 0:
        return set()
    return {stage for stage, tier in stage_tiers().items() if rank(tier) <= limit}


def runs(profile: str, stage: str) -> bool:
    return stage in stages_for(profile)


def cumulative(profile: str) -> list[str]:
    """该档位包含的档名（用于报告里写清「这一档等于哪几档之和」）。"""
    limit = rank(profile)
    order = profiles()
    return order[: limit + 1] if limit >= 0 else []
