"""事件日志 → 状态索引投影。

唯一实现：`conformance/rebuild_index.py`（写文件）与 `conformance/run.py`（内存重建比对）
都调用本模块，保证"重建"只有一套语义。

**规范投影语义（接入方的索引重建必须与本模块一致）**

投影面 = `projection` 块 + `tasks` + `archivedTasks`。索引里除此之外的字段属于
「说明性扩展」，不参与 INV-15 的逐字节比较（它们不是状态，判据也不管）。

投影规则：

1. **事件是唯一写面**。索引的任何字段都只能来自事件；事件里没记的东西，索引里就不该有。
2. **`payload.task` 是任务快照**：接入方的创建事件普遍带一份「落库那一刻的任务单字段」。
   索引要能「删掉重建」，就得把它原样投影出来，否则重建结果与索引必然不等。
   快照里的 `status` / `history` 不采信——状态由事件序列决定。
3. **工件指针以事件为准**：任一事件带 `payload.artifacts` 就更新索引里的工件指针；
   归档事件带的指针是最终指针（任务单可能已迁到归档路径），归档条目按契约白名单取三键。
4. **`created` 也算一次状态写入**，因此进 `history`（`from` 与 `to` 可以相同）。
   归档事件不带状态变更，不进 `history`。
5. **版本号随契约走**：`version` 由 `SCHEMA_REF` 派生，杜绝两处各写一个版本号。
"""

from __future__ import annotations

import copy
from typing import Any

SCHEMA_REF = "urn:agent-collaboration-framework:schema:task-state-index:1.3.0"
INDEX_VERSION = SCHEMA_REF.rsplit(":", 1)[-1]

#: 索引工件指针白名单（与 schemas/task-state-index.schema.json 的 artifactPointers 一致）。
ARTIFACT_POINTER_KEYS = ("taskSheet", "deliveryRecord", "reply")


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
            _merge_snapshot(rec, payload)
            for key in ("contextId", "type", "title", "baselineRef"):
                if payload.get(key) is not None:
                    rec[key] = payload[key]
            if payload.get("dependsOn"):
                rec["dependsOn"] = list(payload["dependsOn"])
            if payload.get("artifacts"):
                rec["artifacts"] = copy.deepcopy(payload["artifacts"])
            rec["taskId"] = tid
            rec["status"] = event["to"]
            rec["history"] = []
            rec["createdAt"] = at
            records[tid] = rec
            order.append(tid)
        else:
            rec = records.get(tid)
            if rec is None:
                raise ProjectionError(f"{tid} 的 {etype} 事件早于 created")
            if etype == "archived":
                # 归档是只读动作：事件带最终工件指针时以事件为准（任务单可能已迁到归档路径）。
                if payload.get("artifacts"):
                    rec["artifacts"] = copy.deepcopy(payload["artifacts"])
                archived.append(
                    {
                        "taskId": tid,
                        "status": rec["status"],
                        "artifacts": _artifact_pointers(rec.get("artifacts")),
                    }
                )
                records.pop(tid)
                order.remove(tid)
                continue
            rec["status"] = event["to"]
            _merge_snapshot(rec, payload)
            rec["taskId"] = tid
            rec["status"] = event["to"]
            if payload.get("artifacts"):
                rec["artifacts"] = copy.deepcopy(payload["artifacts"])
            if payload.get("verdict"):
                rec["verdict"] = copy.deepcopy(payload["verdict"])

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


def _merge_snapshot(rec: dict[str, Any], payload: dict[str, Any]) -> None:
    """合并事件里记录的任务快照（`payload.task`）。

    为什么必须有：接入方的创建事件普遍带一份「落库那一刻的任务单字段」（范围、门禁、
    风险档等）。索引要能「删掉重建」，这份快照就得原样投影出来——否则重建结果与索引
    必然不等，判据就会把「投影器不完整」误报成「索引被手改」。

    状态字段（`status` / `history`）不采信快照：它们由事件序列决定。
    """
    snapshot = payload.get("task")
    if not isinstance(snapshot, dict):
        return
    for key, value in copy.deepcopy(snapshot).items():
        if key in ("status", "history"):
            continue
        rec[key] = value


def _artifact_pointers(artifacts: Any) -> dict[str, Any]:
    """取工件指针白名单（归档条目的 `artifacts` 不允许出现额外键）。"""
    if not isinstance(artifacts, dict):
        return {}
    return {key: copy.deepcopy(artifacts[key]) for key in ARTIFACT_POINTER_KEYS if key in artifacts}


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


def projection_face(index: dict[str, Any]) -> dict[str, Any]:
    """取索引的**投影面**：`projection` 块 + `tasks` + `archivedTasks`。

    索引里其余字段（说明性扩展、归档说明侧车等）不是状态面，判据不管它们；
    INV-15 的「逐字节一致」说的是投影面，不含这些扩展。
    """
    out = copy.deepcopy(index)
    return {
        "projection": out.get("projection"),
        "tasks": out.get("tasks"),
        "archivedTasks": out.get("archivedTasks"),
    }
