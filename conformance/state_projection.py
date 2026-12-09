"""事件日志 → 状态索引投影。

唯一实现：`conformance/rebuild_index.py`（写文件）与 `conformance/run.py`（内存重建比对）
都调用本模块，保证"重建"只有一套语义。
"""

from __future__ import annotations

import copy
from typing import Any

SCHEMA_REF = "urn:agent-collaboration-framework:schema:task-state-index:1.3.0"
INDEX_VERSION = "1.2.0"


class ProjectionError(ValueError):
    """事件日志无法投影（缺 created、序号重复、事件指向未知任务等）。"""


def project(events: list[dict[str, Any]], journal_pointer: str) -> dict[str, Any]:
    """把事件序列投影成索引。纯函数：同样输入永远得到同样输出。

    rebuiltAt 统一置 null，由调用方决定是否写实际时间（保证重建可逐字节复现）。
    """
    seen_keys: set[str] = set()
    seen_seq: set[int] = set()
    records: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    archived: list[dict[str, Any]] = []

    for event in sorted(events, key=lambda e: e["eventSeq"]):
        seq = event["eventSeq"]
        if seq in seen_seq:
            raise ProjectionError(f"eventSeq 重复：{seq}")
        seen_seq.add(seq)

        idem = event.get("idempotencyKey")
        if idem in seen_keys:
            continue
        seen_keys.add(idem)

        tid = event["taskId"]
        etype = event["type"]
        at = event["at"]
        by = event["by"]
        reason = event.get("reason")
        payload = event.get("payload") or {}

        if etype == "created":
            if tid in records:
                raise ProjectionError(f"{tid} 重复 created")
            rec: dict[str, Any] = {
                "taskId": tid,
                "status": event["to"],
                "history": [],
            }
            for key in ("contextId", "type", "title", "baselineRef"):
                if payload.get(key) is not None:
                    rec[key] = payload[key]
            if payload.get("dependsOn"):
                rec["dependsOn"] = list(payload["dependsOn"])
            if payload.get("artifacts"):
                rec["artifacts"] = copy.deepcopy(payload["artifacts"])
            rec["createdAt"] = at
            records[tid] = rec
            order.append(tid)
        else:
            rec = records.get(tid)
            if rec is None:
                raise ProjectionError(f"{tid} 的 {etype} 事件早于 created")
            if etype == "archived":
                archived.append(
                    {
                        "taskId": tid,
                        "status": rec["status"],
                        "artifacts": copy.deepcopy(rec.get("artifacts", {})),
                    }
                )
                records.pop(tid)
                order.remove(tid)
                continue
            rec["status"] = event["to"]

        if etype == "claimed":
            if payload.get("agent") is not None:
                rec["agent"] = payload["agent"]
            rec["claimedAt"] = payload.get("claimedAt") or at
        elif etype == "released":
            rec.pop("agent", None)
            rec.pop("claimedAt", None)
        elif etype == "interrupted":
            if payload.get("waitingOn") is not None:
                rec["waitingOn"] = payload["waitingOn"]
            if payload.get("triggerReason") is not None:
                rec["triggerReason"] = payload["triggerReason"]
        elif etype == "resumed":
            rec.pop("waitingOn", None)
            rec.pop("triggerReason", None)
        elif etype == "verified":
            rec["verdict"] = payload.get("verdict") or {"result": "passed"}
        elif etype == "rejected":
            rec["verdict"] = payload.get("verdict") or {"result": "rejected"}
        elif etype == "failed":
            if payload.get("verdict"):
                rec["verdict"] = payload["verdict"]
        elif etype == "dead-lettered":
            rec["deadLetter"] = True
            rec["deadLetterReason"] = payload.get("deadLetterReason") or reason

        rec["history"].append(
            _history_entry(at=at, src=event["from"], dst=event["to"], by=by, reason=reason)
        )

    tasks = [records[tid] for tid in order]
    last_seq = max(seen_seq) if seen_seq else 0
    return {
        "version": INDEX_VERSION,
        "schemaRef": SCHEMA_REF,
        "projection": {
            "journalPointer": journal_pointer,
            "lastEventSeq": last_seq,
            "rebuiltAt": None,
        },
        "tasks": tasks,
        "archivedTasks": archived,
    }


def _history_entry(*, at: str, src: str, dst: str, by: str, reason: Any) -> dict[str, Any]:
    entry = {"at": at, "from": src, "to": dst, "by": by}
    if reason is not None:
        entry["reason"] = reason
    return entry


def normalize(index: dict[str, Any]) -> dict[str, Any]:
    """抹掉 rebuiltAt 后返回副本，用于"逐字节等价"比较。"""
    out = copy.deepcopy(index)
    if isinstance(out.get("projection"), dict):
        out["projection"]["rebuiltAt"] = None
    return out
