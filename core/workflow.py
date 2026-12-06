"""Pure workflow selection, pricing, review, and submission rules."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import numpy as np
import pandas as pd

from core.engine import BLOCK_MASK, GuardrailSettings, evaluate_prices
from core.state import append_audit, hold_applies


def new_draft(name: str, batch_count: int, as_of: date | str) -> dict[str, Any]:
    """Create a JSON-safe blank workflow draft with defaults for its five steps."""
    reference = pd.Timestamp(as_of).date()
    effective = reference + timedelta(days=1)
    return {
        "id": f"B-{1001 + batch_count}",
        "name": name,
        "step": 1,
        "filters": {"validity": "30", "rep": "All", "account": "", "product_line": "All", "sheen": "All", "unit": "All", "flag": "Any"},
        "selected_ids": [],
        "action": None,
        "extend_to": "2027-12-31",
        "pct": 3.0,
        "effective_from": effective.isoformat(),
        "new_to": (effective + timedelta(days=364)).isoformat(),
        "prices": {},
        "review": {},
        "reviewer_comment": "",
        "step1_page": 0,
        "step3_page": 0,
        "step4_page": 0,
        "review_show_all": False,
    }


def workflow_candidates(frame: pd.DataFrame, filters: dict[str, Any]) -> pd.DataFrame:
    """Return agreements matching the draft's filters, preserving frame order."""
    mask = pd.Series(True, index=frame.index)
    validity = filters.get("validity", "Current & future")
    if validity == "Current & future":
        mask &= frame["is_live"]
    elif validity != "All":
        mask &= frame["validity_bucket"].eq(validity)
    if filters.get("rep", "All") != "All":
        mask &= frame["rep"].eq(filters["rep"])
    if filters.get("product_line", "All") != "All":
        mask &= frame["product_line"].eq(filters["product_line"])
    if filters.get("sheen", "All") != "All":
        mask &= frame["sheen"].eq(filters["sheen"])
    if filters.get("unit", "All") != "All":
        mask &= frame["unit"].eq(filters["unit"])
    account = str(filters.get("account", "")).strip().casefold()
    if account:
        mask &= frame["account"].str.casefold().str.contains(account, regex=False)
    flag = filters.get("flag", "Any")
    if flag == "Any flagged rule":
        mask &= frame["mask"].ne(0)
    elif flag == "Block":
        mask &= frame["block_flag"]
    elif flag != "Any":
        mask &= (frame["mask"].astype("uint16") & int(flag)) != 0
    return frame.loc[mask]


def preset_draft(name: str, batch_count: int, frame: pd.DataFrame, as_of: date | str, state: dict[str, Any] | None = None) -> dict[str, Any]:
    """Create a draft for either prototype preset with matching agreement IDs."""
    draft = new_draft(name, batch_count, as_of)
    if name == "EverShield 10 +3% increase":
        draft["filters"] = {"validity": "Current & future", "rep": "All", "account": "", "product_line": "EVSH", "sheen": "10", "unit": "All", "flag": "Any"}
        candidates = workflow_candidates(frame, draft["filters"])
        candidates = candidates[candidates["is_current"]]
        draft["selected_ids"] = [int(value) for value in candidates["agreement_id"]]
        draft["action"] = "price"
        draft["pct"] = 3.0
        draft["step"] = 3
        apply_bulk_increase(draft, frame, 3.0, as_of, state)
    else:
        draft["name"] = "Renew agreements expiring in 30 days"
        draft["filters"]["validity"] = "30"
        candidates = workflow_candidates(frame, draft["filters"])
        draft["selected_ids"] = [int(value) for value in candidates["agreement_id"]]
        draft["step"] = 2
    return draft


def round_price(value: float) -> float:
    """Round dollar values to cents using JavaScript Math.round-style half-up."""
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def hold_ids_for_rows(frame: pd.DataFrame, selected_ids: list[int], state: dict[str, Any], as_of: date | str) -> set[int]:
    """Return selected agreement IDs currently covered by active holds."""
    selected = frame[frame["agreement_id"].isin(selected_ids)]
    held: set[int] = set()
    for row in selected.itertuples():
        for hold in state.get("holds", []):
            if hold_applies(hold, row.account, row.material, row.product_line, as_of):
                held.add(int(row.agreement_id))
                break
    return held


def apply_bulk_increase(
    draft: dict[str, Any], frame: pd.DataFrame, percent: float, as_of: date | str,
    state: dict[str, Any] | None = None,
) -> int:
    """Apply a percentage to every selected, unheld line and return changed count."""
    if percent <= -100:
        raise ValueError("A percentage increase must be greater than −100%")
    selected_ids = [int(value) for value in draft.get("selected_ids", [])]
    held = hold_ids_for_rows(frame, selected_ids, state or {"holds": []}, as_of)
    records = frame.set_index("agreement_id", drop=False)
    prices = draft.setdefault("prices", {})
    changed = 0
    for agreement_id in selected_ids:
        if agreement_id in held:
            continue
        original = float(records.loc[agreement_id, "price"])
        candidate = round_price(original * (1.0 + percent / 100.0))
        if candidate <= 0:
            raise ValueError("The percentage would produce a nonpositive price")
        prices[str(agreement_id)] = candidate
        draft.setdefault("review", {}).pop(str(agreement_id), None)
        changed += 1
    draft["pct"] = float(percent)
    return changed


def validate_action_dates(draft: dict[str, Any], frame: pd.DataFrame, state: dict[str, Any], as_of: date | str) -> None:
    """Check effective/validity dates against every selected, unheld agreement."""
    selected_ids = [int(value) for value in draft.get("selected_ids", [])]
    held = hold_ids_for_rows(frame, selected_ids, state, as_of)
    records = frame.set_index("agreement_id", drop=False)
    applicable = [value for value in selected_ids if value not in held]
    if not applicable:
        raise ValueError("Every selected agreement is on hold; there is nothing to submit")
    if draft.get("action") == "extend":
        new_end = pd.Timestamp(draft.get("extend_to")).date()
        too_early = [value for value in applicable if new_end <= pd.Timestamp(records.loc[value, "valid_to"]).date()]
        if too_early:
            raise ValueError("For an extension, the new Valid To date must be after every selected agreement's current end date")
    elif draft.get("action") == "price":
        start = pd.Timestamp(draft.get("effective_from")).date()
        end = pd.Timestamp(draft.get("new_to")).date()
        if end <= start:
            raise ValueError("New Valid To must be after New Valid From")
        too_early = [value for value in applicable if start <= pd.Timestamp(records.loc[value, "valid_from"]).date()]
        if too_early:
            raise ValueError("New Valid From must be after the existing Valid From for each selected agreement")
    else:
        raise ValueError("Choose Extend or Update price")


def evaluate_draft(
    frame: pd.DataFrame,
    state: dict[str, Any],
    draft: dict[str, Any],
    as_of: date | str,
) -> tuple[pd.DataFrame, set[int]]:
    """Recheck unheld, nonremoved draft lines with the current global settings."""
    selected_ids = [int(value) for value in draft.get("selected_ids", [])]
    held = hold_ids_for_rows(frame, selected_ids, state, as_of)
    id_to_index = {int(value): position for position, value in enumerate(frame["agreement_id"].tolist())}
    proposed = frame["price"].to_numpy(dtype="float64", copy=True)
    prices = draft.get("prices", {})
    review = draft.get("review", {})
    active_ids = []
    for agreement_id in selected_ids:
        if agreement_id in held:
            continue
        position = id_to_index.get(agreement_id)
        if position is None:
            continue
        if draft.get("action") == "price":
            proposed[position] = float(prices.get(str(agreement_id), frame.iloc[position]["price"]))
        active_ids.append(agreement_id)
    results = evaluate_prices(frame, proposed, state["settings"], as_of=as_of)
    by_id = frame.set_index("agreement_id", drop=False)
    rows: list[dict[str, Any]] = []
    for agreement_id in active_ids:
        position = id_to_index[agreement_id]
        source = by_id.loc[agreement_id]
        calculated = results.iloc[position]
        rows.append({
            "agreement_id": agreement_id,
            "account": source["account"],
            "rep": source["rep"],
            "material": source["material"],
            "unit": source["unit"],
            "old_price": float(source["price"]),
            "proposed_price": float(calculated["proposed_price"]),
            "net_price": float(calculated["net_price"]),
            "margin_pct": float(calculated["margin"] * 100.0),
            "mask": int(calculated["mask"]),
            "severity": str(calculated["severity"]),
            "baseline_mask": int(source["mask"]),
            "review": review.get(str(agreement_id), {}),
        })
    return pd.DataFrame(rows), held


def review_counts(rows: pd.DataFrame) -> dict[str, int]:
    """Summarize blockers, warnings, accepted warnings, and removed lines."""
    if rows.empty:
        return {"pass": 0, "blocked": 0, "warnings": 0, "unaccepted": 0, "removed": 0}
    removed = rows["review"].map(lambda item: bool(item.get("removed")))
    block = (rows["mask"].astype("uint16") & BLOCK_MASK) != 0
    warning = rows["mask"].ne(0) & ~block
    accepted = rows["review"].map(lambda item: bool(item.get("accepted")))
    return {
        "pass": int((rows["mask"].eq(0) & ~removed).sum()),
        "blocked": int((block & ~removed).sum()),
        "warnings": int((warning & ~removed).sum()),
        "unaccepted": int((warning & ~accepted & ~removed).sum()),
        "removed": int(removed.sum()),
    }


def submit_draft(
    state: dict[str, Any], frame: pd.DataFrame, draft: dict[str, Any],
    actor: str, as_of: date | str,
) -> dict[str, Any]:
    """Submit a clean guardrail-reviewed batch and clear its draft."""
    validate_action_dates(draft, frame, state, as_of)
    rows, held = evaluate_draft(frame, state, draft, as_of)
    counts = review_counts(rows)
    if counts["blocked"]:
        raise ValueError("Remove or reprice every blocked line before submission")
    if counts["unaccepted"]:
        raise ValueError("Accept every warning with a reviewer comment before submission")
    missing_comment = rows.apply(
        lambda row: bool(row["mask"] and not (int(row["mask"]) & BLOCK_MASK)
                         and not row["review"].get("removed")
                         and row["review"].get("accepted")
                         and not (row["review"].get("comment") or draft.get("reviewer_comment", "")).strip()),
        axis=1,
    )
    if missing_comment.any():
        raise ValueError("Every accepted warning needs a reviewer comment")
    included = rows[~rows["review"].map(lambda item: bool(item.get("removed")))].copy()
    if included.empty:
        raise ValueError("No unheld agreement lines remain for submission")
    lines = []
    for row in included.itertuples(index=False):
        note = str(row.review.get("comment") or draft.get("reviewer_comment", ""))
        lines.append({
            "agreement_id": int(row.agreement_id),
            "agreement_key": int(row.agreement_id),
            "account": str(row.account),
            "rep": str(row.rep),
            "material": str(row.material),
            "unit": str(row.unit),
            "old_price": float(row.old_price),
            "price": float(row.proposed_price),
            "mask": int(row.mask),
            "note": note,
        })
    created_at = pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds")
    batch = {
        "id": str(draft["id"]),
        "name": str(draft.get("name", "Untitled batch")).strip() or "Untitled batch",
        "action": str(draft["action"]),
        "status": "Submitted",
        "created_at": created_at,
        "by": actor,
        "effective_from": None if draft["action"] == "extend" else str(draft["effective_from"]),
        "new_to": str(draft["extend_to"] if draft["action"] == "extend" else draft["new_to"]),
        "lines": lines,
        "removed": counts["removed"],
        "held": len(held),
        "comment": str(draft.get("reviewer_comment", "")).strip(),
        "history": [{"ts": created_at, "who": actor, "what": "Submitted"}],
    }
    state.setdefault("batches", []).insert(0, batch)
    state["draft"] = None
    append_audit(state, actor, "Batch submitted", f"{batch['id']} {batch['name']}: {len(lines)} lines ({batch['removed']} removed, {batch['held']} on hold)")
    return batch
