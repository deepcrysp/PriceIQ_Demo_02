"""SAP adapter contract and deterministic local posting simulation."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
from typing import Any, Protocol

import pandas as pd

from core.state import append_audit


class SapAdapter(Protocol):
    """Interface implemented by the demo adapter and a future SAP client."""

    def post(self, batch: dict[str, Any], agreements: pd.DataFrame, state: dict[str, Any], actor: str) -> dict[str, Any]:
        """Post an approved batch and return its simulated SAP receipt."""


class MockSapAdapter:
    """Create local condition records without contacting an SAP system."""

    def post(self, batch: dict[str, Any], agreements: pd.DataFrame, state: dict[str, Any], actor: str) -> dict[str, Any]:
        if actor != "Pricing Manager":
            raise PermissionError("Only a Pricing Manager can post approved batches")
        if batch.get("status") != "Approved":
            raise ValueError("Only an approved batch can be posted")
        if any(post.get("batch_id") == batch.get("id") for post in state.get("posts", [])):
            raise ValueError("This batch has already been posted")
        action = batch.get("action")
        if action not in {"price", "extend"}:
            raise ValueError("The batch has an unsupported action")
        by_id = agreements.set_index("agreement_id", drop=False)
        end_dates: dict[int, str] = {}
        new_records: list[dict[str, Any]] = []
        used_ids = [int(value) for value in agreements["agreement_id"].tolist()]
        for post in state.get("posts", []):
            used_ids.extend(int(record["agreement_id"]) for record in post.get("new_records", []))
        next_id = max(used_ids, default=0) + 1
        effective_from = pd.Timestamp(batch["effective_from"]).date() if action == "price" else None
        new_to = pd.Timestamp(batch["new_to"]).date()
        for line in batch.get("lines", []):
            agreement_id = int(line.get("agreement_id", line.get("agreement_key")))
            if agreement_id not in by_id.index:
                raise ValueError(f"Agreement {agreement_id} is no longer available")
            old = by_id.loc[agreement_id]
            old_end = pd.Timestamp(old["valid_to"]).date()
            starts = old_end + timedelta(days=1) if action == "extend" else effective_from
            if action == "price" and old_end >= starts:
                end_dates[agreement_id] = (starts - timedelta(days=1)).isoformat()
            if new_to < starts:
                raise ValueError(f"New Valid To precedes the new record start for agreement {agreement_id}")
            record = old.to_dict()
            record.update({
                "agreement_id": next_id,
                "valid_from": starts.isoformat(),
                "valid_to": new_to.isoformat(),
                "price": round(float(line["price"]), 2),
                "source_agreement_id": agreement_id,
            })
            new_records.append(record)
            next_id += 1
        if not new_records:
            raise ValueError("The approved batch contains no lines to post")
        created_at = pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")
        receipt = {
            "batch_id": str(batch["id"]),
            "action": action,
            "created_at": created_at,
            "by": actor,
            "new_records": new_records,
            "end_dates": {str(key): value for key, value in end_dates.items()},
            "count": len(new_records),
            "ended": len(end_dates),
            "first": str(new_records[0]["agreement_id"]),
            "last": str(new_records[-1]["agreement_id"]),
        }
        state.setdefault("posts", []).append(receipt)
        batch["status"] = "Posted"
        batch["post"] = {key: value for key, value in receipt.items() if key not in {"new_records", "end_dates"}}
        batch.setdefault("history", []).append({"ts": created_at, "who": actor, "what": "Posted to SAP"})
        append_audit(state, actor, "Posted to SAP", f"{batch['id']}: {receipt['count']} new records {receipt['first']}–{receipt['last']}; {receipt['ended']} old records end-dated")
        return deepcopy(batch["post"])


def apply_posted_records(agreements: pd.DataFrame, posts: list[dict[str, Any]]) -> pd.DataFrame:
    """Overlay simulated condition records on the bundled source agreements."""
    if not posts:
        return agreements
    result = agreements.copy()
    if "source_agreement_id" not in result:
        result["source_agreement_id"] = pd.NA
    for post in posts:
        end_dates = {int(key): value for key, value in post.get("end_dates", {}).items()}
        if end_dates:
            end_series = result["agreement_id"].map(end_dates)
            result.loc[end_series.notna(), "valid_to"] = end_series[end_series.notna()]
        additions = deepcopy(post.get("new_records", []))
        if additions:
            result = pd.concat([result, pd.DataFrame(additions)], ignore_index=True)
    result["valid_from"] = pd.to_datetime(result["valid_from"], errors="raise").dt.date
    result["valid_to"] = pd.to_datetime(result["valid_to"], errors="raise").dt.date
    return result


def approve_batch(state: dict[str, Any], batch_id: str, actor: str, decision: str, comment: str = "") -> dict[str, Any]:
    """Approve, return, or reject a submitted batch with role and comment checks."""
    if actor != "Pricing Manager":
        raise PermissionError("Only a Pricing Manager can decide submitted batches")
    if decision not in {"Approved", "Returned", "Rejected"}:
        raise ValueError("Choose approve, return, or reject")
    if decision in {"Returned", "Rejected"} and not comment.strip():
        raise ValueError("A comment is required when returning or rejecting a batch")
    batch = next((item for item in state.get("batches", []) if str(item.get("id")) == str(batch_id)), None)
    if batch is None:
        raise ValueError("The requested batch was not found")
    if batch.get("status") != "Submitted":
        raise ValueError("Only submitted batches can receive an approval decision")
    timestamp = pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")
    batch["status"] = decision
    batch.setdefault("history", []).append({"ts": timestamp, "who": actor, "what": decision, "comment": comment.strip()})
    batch["approver_comment"] = comment.strip()
    append_audit(state, actor, f"Batch {decision.lower()}", f"{batch['id']}: {comment.strip()}" if comment.strip() else batch["id"])
    return batch


def post_approved_batch(state: dict[str, Any], batch_id: str, actor: str, agreements: pd.DataFrame, adapter: SapAdapter | None = None) -> dict[str, Any]:
    """Post exactly one approved batch through the selected adapter."""
    if actor != "Pricing Manager":
        raise PermissionError("Only a Pricing Manager can post approved batches")
    batch = next((item for item in state.get("batches", []) if str(item.get("id")) == str(batch_id)), None)
    if batch is None:
        raise ValueError("The requested batch was not found")
    return (adapter or MockSapAdapter()).post(batch, agreements, state, actor)
