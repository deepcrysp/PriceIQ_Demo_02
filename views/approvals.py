"""Manager approval queue and simulated SAP posting view."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from core.engine import BLOCK_MASK
from core.sap import approve_batch, post_approved_batch
from core.state import persist_state


STATUS_TONES = {"Submitted": "🟠", "Approved": "🟢", "Returned": "🟡", "Rejected": "🔴", "Posted": "✅"}


def _save(state: dict[str, Any]) -> None:
    st.session_state["piq_state"] = state
    persist_state(state)


def _price_impact(batch: dict[str, Any]) -> tuple[float, float, float]:
    old = sum(float(line.get("old_price", 0.0)) for line in batch.get("lines", []))
    new = sum(float(line.get("price", 0.0)) for line in batch.get("lines", []))
    return old, new, (new / old - 1.0) * 100.0 if old else 0.0


def _batch_lines(batch: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for line in batch.get("lines", []):
        old = float(line.get("old_price", 0.0))
        new = float(line.get("price", 0.0))
        mask = int(line.get("mask", 0))
        rows.append({
            "Agreement": line.get("agreement_id", line.get("agreement_key")),
            "Account": line.get("account", ""),
            "Material": line.get("material", ""),
            "As-is": old,
            "New": new,
            "Change": (new / old - 1.0) * 100.0 if old else 0.0,
            "Flags": "Block" if mask & BLOCK_MASK else ("Warning" if mask else "Pass"),
            "Review note": line.get("note", ""),
        })
    return pd.DataFrame(rows)


def render_approvals_page(state: dict[str, Any], role: str, agreements: pd.DataFrame) -> None:
    """Render submitted batches, enforce manager decisions, and simulate posting."""
    batches = state.get("batches", [])
    submitted = sum(batch.get("status") == "Submitted" for batch in batches)
    approved = sum(batch.get("status") == "Approved" for batch in batches)
    posted = sum(batch.get("status") == "Posted" for batch in batches)
    kpis = st.columns(3)
    kpis[0].metric("Awaiting decision", f"{submitted:,}")
    kpis[1].metric("Ready to post", f"{approved:,}")
    kpis[2].metric("Posted (simulated)", f"{posted:,}")
    if role == "Pricing Manager":
        st.caption("As Pricing Manager, review submitted batches, approve or return/reject them, then post approved work to the mock SAP adapter.")
    else:
        st.caption("Your submitted batches appear here. A Pricing Manager must approve, return, or reject them.")
    if not batches:
        st.info("No batches yet. Start one in the Price change workflow.")
        return

    status_filter = st.multiselect("Show statuses", ["Submitted", "Approved", "Returned", "Rejected", "Posted"], default=["Submitted", "Approved", "Returned", "Rejected", "Posted"], key="approval_status_filter")
    visible = [batch for batch in batches if batch.get("status") in status_filter]
    if not visible:
        st.info("No batches match these statuses.")
        return

    for batch in visible:
        status = str(batch.get("status", "Unknown"))
        old, new, pct = _price_impact(batch)
        action_label = "Extensions" if batch.get("action") == "extend" else "Price changes"
        date_label = f"Extend to {batch.get('new_to', '—')}" if batch.get("action") == "extend" else f"{batch.get('effective_from', '—')} → {batch.get('new_to', '—')}"
        title = f"{STATUS_TONES.get(status, '⚪')} {batch.get('id', '')} · {batch.get('name', 'Untitled batch')} · {status}"
        with st.expander(title, expanded=status == "Submitted"):
            metrics = st.columns(4)
            metrics[0].metric(action_label, f"{len(batch.get('lines', [])):,}")
            metrics[1].metric("Average price change", "0.0%" if batch.get("action") == "extend" else f"{pct:+.1f}%")
            warning_count = sum(bool(int(line.get("mask", 0)) and not (int(line.get("mask", 0)) & BLOCK_MASK)) for line in batch.get("lines", []))
            metrics[2].metric("Warnings accepted", f"{warning_count:,}")
            metrics[3].metric("Skipped on hold", f"{int(batch.get('held', 0)):,}")
            st.write(f"**Submitted by:** {batch.get('by', '—')} · {batch.get('created_at', '—')}")
            st.write(f"**Validity:** {date_label}")
            if batch.get("comment"):
                st.write(f"**Reviewer comment:** {batch['comment']}")
            if batch.get("approver_comment"):
                st.write(f"**Approver comment:** {batch['approver_comment']}")
            history = batch.get("history", [])
            if history:
                history_text = " · ".join(f"{item.get('what', '')} by {item.get('who', '')}" + (f" — {item.get('comment')}" if item.get("comment") else "") for item in history)
                st.caption(f"History: {history_text}")
            lines = _batch_lines(batch)
            if lines.empty:
                st.info("This batch has no line details.")
            else:
                st.dataframe(lines.head(200), hide_index=True, width="stretch")
                if len(lines) > 200:
                    st.caption(f"Showing the first 200 of {len(lines):,} lines.")
            if status == "Submitted" and role == "Pricing Manager":
                comment = st.text_input("Approver comment", placeholder="Optional for approval; required to return or reject", key=f"approval_comment_{batch['id']}")
                c1, c2, c3 = st.columns(3)
                if c1.button("Approve", type="primary", key=f"approve_{batch['id']}"):
                    try:
                        approve_batch(state, str(batch["id"]), role, "Approved", comment)
                        _save(state)
                        st.rerun()
                    except (PermissionError, ValueError) as exc:
                        st.error(str(exc))
                if c2.button("Return", key=f"return_{batch['id']}"):
                    try:
                        approve_batch(state, str(batch["id"]), role, "Returned", comment)
                        _save(state)
                        st.rerun()
                    except (PermissionError, ValueError) as exc:
                        st.error(str(exc))
                if c3.button("Reject", key=f"reject_{batch['id']}"):
                    try:
                        approve_batch(state, str(batch["id"]), role, "Rejected", comment)
                        _save(state)
                        st.rerun()
                    except (PermissionError, ValueError) as exc:
                        st.error(str(exc))
            elif status == "Submitted":
                st.info("Waiting for a Pricing Manager.")
            elif status == "Approved" and role == "Pricing Manager":
                st.caption("Posting creates new condition records in the local simulation; price updates end overlapping old records the day before.")
                if st.button("Post to SAP (simulated)", type="primary", key=f"post_{batch['id']}"):
                    try:
                        receipt = post_approved_batch(state, str(batch["id"]), role, agreements)
                        _save(state)
                        st.success(f"Posted {receipt['count']:,} new records · {receipt['ended']:,} old records end-dated · condition records {receipt['first']}–{receipt['last']}.")
                        st.rerun()
                    except (PermissionError, ValueError, KeyError) as exc:
                        st.error(str(exc))
            elif status == "Posted":
                receipt = batch.get("post", {})
                st.success(f"Posted to SAP (simulated): {receipt.get('count', 0):,} new condition records {receipt.get('first', '')}–{receipt.get('last', '')}; {receipt.get('ended', 0):,} old records end-dated at {receipt.get('created_at', '—')}.")

\n