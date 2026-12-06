"""Five-step price change and agreement extension workflow."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from core.engine import FLAGS
from core.state import append_audit, persist_state
from core.workflow import (
    apply_bulk_increase,
    evaluate_draft,
    hold_ids_for_rows,
    new_draft,
    preset_draft,
    review_counts,
    submit_draft,
    validate_action_dates,
    workflow_candidates,
)


def _save(state: dict[str, Any]) -> None:
    st.session_state["piq_state"] = state
    persist_state(state)


def _start(state: dict[str, Any], actor: str, frame: pd.DataFrame, as_of: str, preset: str | None) -> None:
    draft = (preset_draft(preset, len(state.get("batches", [])), frame, as_of, state)
             if preset else new_draft("Untitled batch", len(state.get("batches", [])), as_of))
    state["draft"] = draft
    append_audit(state, actor, "Draft started", f"{draft['id']} {draft['name']}")
    _save(state)
    st.rerun()


def _held_count(state: dict[str, Any], draft: dict[str, Any], frame: pd.DataFrame, as_of: str) -> set[int]:
    return hold_ids_for_rows(frame, [int(value) for value in draft.get("selected_ids", [])], state, as_of)


def _step_header(draft: dict[str, Any]) -> None:
    labels = ["Select agreements", "Choose action", "Set new prices", "Guardrail review", "Submit"]
    st.subheader(f"Step {draft['step']} of 5 · {labels[draft['step'] - 1]}")
    st.progress(draft["step"] / 5)


def render_workflow_page(state: dict[str, Any], role: str, frame: pd.DataFrame, as_of: str) -> None:
    """Render a resumable five-step workflow and submit approved batches to queue."""
    draft = state.get("draft")
    if not draft:
        last_id = st.session_state.pop("last_workflow_submission", None)
        if last_id:
            st.success(f"Batch {last_id} was submitted to the approval queue.")
        st.write("Start a price change or renew agreements approaching expiry.")
        columns = st.columns(3)
        with columns[0]:
            if st.button("EverShield 10 +3% increase", width="stretch"):
                _start(state, role, frame, as_of, "EverShield 10 +3% increase")
        with columns[1]:
            if st.button("Renew agreements expiring in 30 days", width="stretch"):
                _start(state, role, frame, as_of, "Renew agreements expiring in 30 days")
        with columns[2]:
            if st.button("Start a blank batch", type="primary", width="stretch"):
                _start(state, role, frame, as_of, None)
        latest = state.get("batches", [])[:5]
        if latest:
            st.subheader("Recent batches")
            st.dataframe(pd.DataFrame([{"Batch": b.get("id"), "Name": b.get("name"), "Status": b.get("status"), "Lines": len(b.get("lines", []))} for b in latest]), hide_index=True, width="stretch")
        return

    _step_header(draft)
    title_col, discard_col = st.columns([5, 1])
    with title_col:
        name = st.text_input("Batch name", value=draft.get("name", "Untitled batch"), key=f"wf_name_{draft['id']}")
        if name != draft.get("name"):
            draft["name"] = name
            _save(state)
    with discard_col:
        st.write("")
        if st.button("Discard draft", key=f"wf_discard_{draft['id']}"):
            append_audit(state, role, "Draft discarded", f"{draft['id']} {draft.get('name', '')}")
            state["draft"] = None
            _save(state)
            st.rerun()

    selected = {int(value) for value in draft.get("selected_ids", [])}
    if draft["step"] == 1:
        filters = draft["filters"]
        a, b, c, d = st.columns(4)
        with a:
            filters["rep"] = st.selectbox("Sales rep", ["All", *sorted(frame["rep"].dropna().unique())], index=( ["All", *sorted(frame["rep"].dropna().unique())].index(filters.get("rep", "All")) if filters.get("rep", "All") in ["All", *sorted(frame["rep"].dropna().unique())] else 0), key=f"wf_rep_{draft['id']}")
            filters["validity"] = st.selectbox("Validity", ["Current & future", "30", "60", "90", "renewed", "future", "expired", "All"], index=["Current & future", "30", "60", "90", "renewed", "future", "expired", "All"].index(filters.get("validity", "Current & future")), key=f"wf_valid_{draft['id']}")
        with b:
            products = ["All", *sorted(frame["product_line"].dropna().astype(str).unique())]
            sheens = ["All", *sorted(frame["sheen"].dropna().astype(str).unique())]
            filters["product_line"] = st.selectbox("Product line", products, index=products.index(filters.get("product_line", "All")) if filters.get("product_line", "All") in products else 0, key=f"wf_line_{draft['id']}")
            filters["sheen"] = st.selectbox("Sheen", sheens, index=sheens.index(filters.get("sheen", "All")) if filters.get("sheen", "All") in sheens else 0, key=f"wf_sheen_{draft['id']}")
        with c:
            units = ["All", *sorted(frame["unit"].dropna().astype(str).unique())]
            flag_options = ["Any", "Any flagged rule", "Block", *[str(flag.bit) for flag in FLAGS]]
            flag_labels = {str(flag.bit): f"{flag.bit} · {flag.name}" for flag in FLAGS}
            filters["unit"] = st.selectbox("Size", units, index=units.index(filters.get("unit", "All")) if filters.get("unit", "All") in units else 0, key=f"wf_unit_{draft['id']}")
            filters["flag"] = st.selectbox("Guardrail", flag_options, format_func=lambda value: flag_labels.get(value, value), key=f"wf_flag_{draft['id']}")
        with d:
            filters["account"] = st.text_input("Account contains", value=filters.get("account", ""), key=f"wf_account_{draft['id']}")
        candidates = workflow_candidates(frame, filters)
        page_size = 50
        max_page = max(0, (len(candidates) - 1) // page_size)
        page = st.number_input("Results page", min_value=1, max_value=max_page + 1, value=min(draft.get("step1_page", 0), max_page) + 1, key=f"wf_page1_{draft['id']}") - 1
        draft["step1_page"] = int(page)
        start = int(page) * page_size
        visible = candidates.iloc[start:start + page_size]
        st.caption(f"{len(candidates):,} matches · {len(selected):,} selected · Showing {start + 1 if len(candidates) else 0}–{min(start + page_size, len(candidates))}")
        top1, top2, _ = st.columns([1, 1, 4])
        if top1.button("Select all matches", key=f"wf_all_{draft['id']}"):
            selected.update(int(value) for value in candidates["agreement_id"])
        if top2.button("Clear selection", key=f"wf_clear_{draft['id']}"):
            selected.clear()
        display_cols = ["agreement_id", "account", "rep", "material", "unit", "price", "valid_to", "validity_bucket", "flag_names"]
        table = visible[display_cols].copy()
        table.insert(0, "Select", table["agreement_id"].astype(int).isin(selected))
        edited = st.data_editor(table, hide_index=True, width="stretch", disabled=display_cols, key=f"wf_select_{draft['id']}_{page}", column_config={"Select": st.column_config.CheckboxColumn(required=True), "agreement_id": st.column_config.NumberColumn("Agreement", format="%d"), "price": st.column_config.NumberColumn("Price", format="$%.2f")})
        for _, row in edited.iterrows():
            agreement_id = int(row["agreement_id"])
            if bool(row["Select"]): selected.add(agreement_id)
            else: selected.discard(agreement_id)
        draft["selected_ids"] = sorted(selected)
        held = _held_count(state, draft, frame, as_of)
        if held:
            st.warning(f"{len(held):,} selected agreements are on hold and will be skipped automatically.")
        _save(state)
        c1, c2 = st.columns([1, 5])
        with c1:
            if st.button("Next: choose action", type="primary", disabled=not selected, key=f"wf_next1_{draft['id']}"):
                draft["step"] = 2; _save(state); st.rerun()
        with c2:
            st.caption("Selections remain saved when you change result pages or filters.")

    elif draft["step"] == 2:
        st.write(f"**{len(selected):,} agreements selected** · {len(_held_count(state, draft, frame, as_of)):,} on hold and skipped")
        action = st.radio("Action", ["Update price", "Extend end date"], horizontal=True, index=1 if draft.get("action") == "extend" else 0, key=f"wf_action_{draft['id']}")
        draft["action"] = "extend" if action == "Extend end date" else "price"
        if draft["action"] == "extend":
            draft["extend_to"] = st.date_input("New Valid To", value=pd.Timestamp(draft.get("extend_to", "2027-12-31")).date(), key=f"wf_extend_{draft['id']}").isoformat()
        else:
            x, y = st.columns(2)
            with x: draft["effective_from"] = st.date_input("New Valid From", value=pd.Timestamp(draft["effective_from"]).date(), key=f"wf_eff_{draft['id']}").isoformat()
            with y: draft["new_to"] = st.date_input("New Valid To", value=pd.Timestamp(draft["new_to"]).date(), key=f"wf_newto_{draft['id']}").isoformat()
        try:
            validate_action_dates(draft, frame, state, as_of)
            date_error = None
        except (ValueError, TypeError) as exc:
            date_error = str(exc)
            st.error(date_error)
        back, _, nxt = st.columns([1, 4, 2])
        if back.button("Back", key=f"wf_back2_{draft['id']}"): draft["step"] = 1; _save(state); st.rerun()
        if nxt.button("Next", type="primary", disabled=bool(date_error), key=f"wf_next2_{draft['id']}"):
            draft["step"] = 4 if draft["action"] == "extend" else 3; _save(state); st.rerun()
        _save(state)

    elif draft["step"] == 3:
        held = _held_count(state, draft, frame, as_of)
        ids = [value for value in sorted(selected) if value not in held]
        st.write(f"{len(ids):,} price lines · {len(held):,} held lines skipped")
        x, y, z = st.columns([1, 1, 2])
        with x: pct = st.number_input("Bulk increase (%)", value=float(draft.get("pct", 3.0)), min_value=-99.99, max_value=1000.0, step=0.25, key=f"wf_pct_{draft['id']}")
        with y:
            if st.button("Apply to all unheld lines", key=f"wf_apply_{draft['id']}"):
                try:
                    changed = apply_bulk_increase(draft, frame, pct, as_of, state)
                    st.toast(f"Updated {changed:,} prices")
                    _save(state)
                except ValueError as exc: st.error(str(exc))
        with z: st.caption("Prices round to cents. You can edit individual lines below.")
        records = frame.set_index("agreement_id", drop=False)
        lines = pd.DataFrame([{"agreement_id": i, "account": records.loc[i, "account"], "material": records.loc[i, "material"], "old_price": float(records.loc[i, "price"]), "new_price": float(draft.get("prices", {}).get(str(i), records.loc[i, "price"]))} for i in ids])
        if len(lines) > 1000:
            st.info("The editable table shows the first 1,000 lines. Bulk changes apply to every selected unheld line.")
        edited = st.data_editor(lines.head(1000), hide_index=True, width="stretch", disabled=["agreement_id", "account", "material", "old_price"], key=f"wf_prices_{draft['id']}", column_config={"old_price": st.column_config.NumberColumn(format="$%.2f"), "new_price": st.column_config.NumberColumn("New price", min_value=0.01, format="$%.2f", step=0.01)})
        prices = draft.setdefault("prices", {})
        for _, row in edited.iterrows():
            price = round(float(row["new_price"]), 2)
            if price <= 0: st.error(f"Agreement {int(row['agreement_id'])}: new price must be greater than zero.")
            prices[str(int(row["agreement_id"]))] = price
        back, _, nxt = st.columns([1, 4, 2])
        if back.button("Back", key=f"wf_back3_{draft['id']}"): draft["step"] = 2; _save(state); st.rerun()
        if nxt.button("Review guardrails", type="primary", key=f"wf_next3_{draft['id']}"):
            draft["step"] = 4; _save(state); st.rerun()
        _save(state)

    elif draft["step"] == 4:
        rows, held = evaluate_draft(frame, state, draft, as_of)
        counts = review_counts(rows)
        columns = st.columns(5)
        for col, label in zip(columns, ["Pass", "Blocked", "Warnings", "Removed", "Held"], strict=True):
            value = {"Pass": counts["pass"], "Blocked": counts["blocked"], "Warnings": counts["warnings"], "Removed": counts["removed"], "Held": len(held)}[label]
            col.metric(label, f"{value:,}")
        if rows.empty:
            st.error("No unheld agreements remain to review.")
        else:
            visible = rows.copy()
            if not draft.get("review_show_all"):
                visible = visible[visible["mask"].ne(0) | visible["review"].map(lambda item: bool(item.get("removed")))]
            st.toggle("Show all lines", key=f"wf_showall_{draft['id']}", value=bool(draft.get("review_show_all", False)))
            draft["review_show_all"] = st.session_state[f"wf_showall_{draft['id']}"]
            st.dataframe(visible[["agreement_id", "account", "rep", "material", "old_price", "proposed_price", "margin_pct", "severity", "mask"]], hide_index=True, width="stretch")
            actionable = rows[(rows["mask"].ne(0)) & ~rows["review"].map(lambda item: bool(item.get("removed")))].copy()
            if not actionable.empty:
                labels = {int(row.agreement_id): f"{int(row.agreement_id)} · {row.severity} · {row.material}" for row in actionable.itertuples()}
                selected_review = st.multiselect("Lines to remove from this batch", list(labels), format_func=lambda value: labels[value], key=f"wf_remove_{draft['id']}")
                if st.button("Remove selected lines", disabled=not selected_review, key=f"wf_remove_btn_{draft['id']}"):
                    for agreement_id in selected_review:
                        draft.setdefault("review", {})[str(agreement_id)] = {"removed": True}
                    _save(state); st.rerun()
                warning_ids = [int(row.agreement_id) for row in actionable.itertuples() if row.severity == "Warning"]
                if warning_ids:
                    st.subheader("Accept warning lines")
                    accepted = st.multiselect("Warnings to accept", warning_ids, format_func=lambda value: labels[value], key=f"wf_accept_{draft['id']}")
                    draft["reviewer_comment"] = st.text_area("Reviewer comment (required for accepted warnings)", value=draft.get("reviewer_comment", ""), key=f"wf_comment_{draft['id']}")
                    if st.button("Accept selected warnings", disabled=not accepted or not draft["reviewer_comment"].strip(), key=f"wf_accept_btn_{draft['id']}"):
                        for agreement_id in accepted:
                            draft.setdefault("review", {})[str(agreement_id)] = {"accepted": True, "comment": draft["reviewer_comment"].strip()}
                        _save(state); st.rerun()
            st.caption("Blocking lines must be removed or repriced. Warning lines need reviewer acceptance and a comment.")
        back, _, nxt = st.columns([1, 4, 2])
        target_back = 2 if draft["action"] == "extend" else 3
        if back.button("Back", key=f"wf_back4_{draft['id']}"): draft["step"] = target_back; _save(state); st.rerun()
        can_continue = bool(rows.shape[0] and counts["blocked"] == 0 and counts["unaccepted"] == 0 and counts["pass"] + counts["warnings"] > 0)
        if nxt.button("Continue to summary", type="primary", disabled=not can_continue, key=f"wf_next4_{draft['id']}"):
            draft["step"] = 5; _save(state); st.rerun()
        _save(state)

    elif draft["step"] == 5:
        rows, held = evaluate_draft(frame, state, draft, as_of)
        counts = review_counts(rows)
        included = rows[~rows["review"].map(lambda item: bool(item.get("removed")))] if not rows.empty else rows
        st.write(f"**{draft.get('name', 'Untitled batch')}** · {draft['id']}")
        st.write(f"Action: {'Extend end date' if draft['action'] == 'extend' else 'Update price'} · {len(included):,} lines · {counts['removed']:,} removed · {len(held):,} held and skipped")
        if draft["action"] == "extend": st.write(f"New Valid To: {draft['extend_to']}")
        else: st.write(f"Effective {draft['effective_from']} through {draft['new_to']}")
        st.caption("Submitting sends this batch to the Pricing Manager approval queue; it does not post to SAP.")
        back, _, submit = st.columns([1, 3, 2])
        if back.button("Back to review", key=f"wf_back5_{draft['id']}"): draft["step"] = 4; _save(state); st.rerun()
        if submit.button("Submit for approval", type="primary", disabled=bool(counts["blocked"] or counts["unaccepted"] or included.empty), key=f"wf_submit_{draft['id']}"):
            try:
                batch = submit_draft(state, frame, draft, role, as_of)
                st.session_state["last_workflow_submission"] = batch["id"]
                _save(state)
                st.rerun()
            except ValueError as exc: st.error(str(exc))

\n