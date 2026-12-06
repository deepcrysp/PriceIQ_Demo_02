"""Streamlit views for hold administration, guardrail settings, and audit."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from core.engine import BLOCK_MASK, FLAGS, GuardrailSettings, settings_dict
from core.state import (
    create_hold,
    extend_hold,
    held_agreement_count,
    hold_is_active,
    persist_state,
    release_hold,
    update_guardrail_settings,
)


def _actor_label(role: str) -> str:
    return "Pricing Manager" if role == "Pricing Manager" else "Sales Admin"


def _scope_label(hold: dict[str, Any]) -> str:
    if hold.get("scope") == "agreement":
        return str(hold.get("material", ""))
    if hold.get("scope") == "line":
        return f"Product line {hold.get('product_line', '')}"
    return "Whole customer"


def render_holds_page(state: dict[str, Any], role: str, frame: pd.DataFrame, as_of: str) -> None:
    """Create, review, extend, and release scoped holds."""
    reference = date.fromisoformat(as_of)
    records = state.get("holds", [])
    active = [hold for hold in records if hold_is_active(hold, reference)]
    ending = sum(0 <= (date.fromisoformat(hold["end"]) - reference).days <= 14 for hold in active)
    today = date.today().isoformat()
    logged_today = sum(not hold.get("seeded") and str(hold.get("created_at", ""))[:10] == today for hold in records)
    covered = held_agreement_count(state, frame, reference)

    st.markdown(
        "Log account, product line, or agreement holds from Sales Rep and District Manager requests. "
        "Active holds are visible here and can be checked against agreements."
    )
    columns = st.columns(4)
    columns[0].metric("Active holds", f"{len(active):,}")
    columns[1].metric("Current/future agreements covered", f"{covered:,}")
    columns[2].metric("Ending within 14 days", f"{ending:,}")
    columns[3].metric("Logged today", f"{logged_today:,}")

    st.subheader("Log a hold request")
    live = frame[frame["is_live"]]
    accounts = sorted(live["account"].unique())
    if not accounts:
        st.info("No current or future agreements are available for a hold.")
        return
    first = st.columns(3)
    account = first[0].selectbox("Account", accounts, key="hold_new_account")
    scope_label = first[1].selectbox("Applies to", ["One agreement", "Product line", "Whole customer"], key="hold_new_scope")
    requester_type = first[2].selectbox("Requested by", ["Sales Rep", "District Manager"], key="hold_new_requester_type")
    account_rows = live[live["account"] == account]
    scope = {"One agreement": "agreement", "Product line": "line", "Whole customer": "customer"}[scope_label]
    material = ""
    product_line = ""
    scope_column = st.columns(3)
    if scope == "agreement":
        materials = sorted(account_rows["material"].unique())
        material = scope_column[0].selectbox("Material", materials, key="hold_new_material") if materials else ""
        applies_count = int(account_rows["material"].eq(material).sum()) if material else 0
    elif scope == "line":
        lines = sorted(account_rows["product_line"].unique())
        product_line = scope_column[0].selectbox("Product line", lines, key="hold_new_line") if lines else ""
        applies_count = int(account_rows["product_line"].eq(product_line).sum()) if product_line else 0
    else:
        applies_count = len(account_rows)
    requester_name_default = "District 33 Manager" if requester_type == "District Manager" else str(account_rows.iloc[0]["rep"])
    requester_name = scope_column[1].text_input("Requester name", value=requester_name_default, key="hold_new_requester_name")
    reason = scope_column[2].text_input("Reason", key="hold_new_reason", placeholder="Why is pricing on hold?")
    second = st.columns(2)
    email_ref = second[0].text_input("Email reference", key="hold_new_email_ref", placeholder="Subject or date")
    default_end = max(reference + timedelta(days=120), date(2027, 3, 31))
    end = second[1].date_input("Hold until", value=default_end, min_value=reference, key="hold_new_end")
    st.caption(f"This scope covers {applies_count:,} current or future agreement line(s) for {account}.")
    if st.button("Place hold", type="primary", key="hold_new_submit"):
        try:
            hold = create_hold(
                state, role, scope=scope, account=account, requester_type=requester_type,
                requester_name=requester_name, reason=reason, email_ref=email_ref,
                start=reference, end=end, material=material, product_line=product_line, as_of=reference,
            )
            persist_state(state)
            st.success(f"{hold['id']} placed.")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))

    st.divider()
    st.subheader("Hold register")
    controls = st.columns([1, 2])
    status_filter = controls[0].selectbox("Status", ["Active", "Released", "Expired", "All"], key="hold_status_filter")
    query = controls[1].text_input("Search account, material, requester, or reason", key="hold_search")
    rows: list[dict[str, Any]] = []
    q = query.strip().casefold()
    for hold in records:
        effective_status = "Expired" if hold.get("status") == "Active" and date.fromisoformat(hold["end"]) < reference else hold.get("status", "Active")
        haystack = " ".join(str(hold.get(key, "")) for key in ("id", "account", "material", "product_line", "requester_name", "reason", "email_ref")).casefold()
        if status_filter != "All" and effective_status != status_filter:
            continue
        if q and q not in haystack:
            continue
        rows.append({
            "Hold": hold.get("id", ""), "Account": hold.get("account", ""), "Applies to": _scope_label(hold),
            "Requested by": f"{hold.get('requester_type', '')} ({hold.get('requester_name', '')})",
            "Reason": hold.get("reason", ""), "Email ref.": hold.get("email_ref", "") or "—",
            "Start": hold.get("start", ""), "Until": hold.get("end", ""),
            "Logged by": hold.get("created_by", ""), "Status": effective_status,
            "Seeded": "Yes" if hold.get("seeded") else "No",
        })
    rows.sort(key=lambda item: item["Hold"], reverse=True)
    if rows:
        page_key = "holds_page"
        page_size = 50
        page_count = max(1, (len(rows) + page_size - 1) // page_size)
        page = min(int(st.session_state.get(page_key, 0)), page_count - 1)
        st.session_state[page_key] = page
        st.dataframe(pd.DataFrame(rows[page * page_size:(page + 1) * page_size]), width="stretch", hide_index=True, height=420)
        p1, pmid, p2 = st.columns([1, 3, 1])
        if p1.button("Previous", key="holds_prev", disabled=page == 0):
            st.session_state[page_key] = page - 1
            st.rerun()
        pmid.caption(f"Rows {page * page_size + 1:,}–{min((page + 1) * page_size, len(rows)):,} of {len(rows):,}")
        if p2.button("Next", key="holds_next", disabled=page + 1 >= page_count):
            st.session_state[page_key] = page + 1
            st.rerun()
    else:
        st.info("No holds match these filters.")

    manageable = [hold for hold in records if hold_is_active(hold, reference)]
    if manageable:
        selected_id = st.selectbox(
            "Active hold to manage", [hold["id"] for hold in manageable],
            format_func=lambda hold_id: next(f"{h['id']} · {h['account']} · {_scope_label(h)}" for h in manageable if h["id"] == hold_id),
            key="hold_manage_id",
        )
        selected = next(hold for hold in manageable if hold["id"] == selected_id)
        management = st.columns([2, 1, 1])
        change_reason = management[0].text_input("Reason for release or extension", key="hold_manage_reason")
        new_end = management[1].date_input(
            "New end date", value=date.fromisoformat(selected["end"]) + timedelta(days=7),
            min_value=date.fromisoformat(selected["end"]) + timedelta(days=1), key="hold_manage_end",
        )
        if management[2].button("Extend", key="hold_extend"):
            try:
                extend_hold(state, selected_id, role, new_end, change_reason, reference)
                persist_state(state)
                st.success(f"{selected_id} extended.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        can_release = role == "Pricing Manager"
        if not can_release:
            st.caption("Only a Pricing Manager can release a hold.")
        if st.button("Release selected hold", key="hold_release", disabled=not can_release):
            try:
                release_hold(state, selected_id, role, change_reason, reference)
                persist_state(state)
                st.success(f"{selected_id} released.")
                st.rerun()
            except (ValueError, PermissionError) as exc:
                st.error(str(exc))


def render_settings_page(state: dict[str, Any], role: str, frame: pd.DataFrame) -> None:
    """Render and audit the shared guardrail thresholds and policy toggles."""
    manager = role == "Pricing Manager"
    current = GuardrailSettings(**state["settings"])
    live = frame[frame["is_live"]]
    masks = live["mask"].to_numpy(dtype="uint16")
    blocked = int(((masks & BLOCK_MASK) != 0).sum())
    warning_only = int(((masks & BLOCK_MASK) == 0).sum() - (masks == 0).sum())
    a, b = st.columns(2)
    a.metric("Agreements with a Block flag", f"{blocked:,}")
    b.metric("Warning only", f"{warning_only:,}")
    if not manager:
        st.info("Read-only for Sales Admin. Switch the demo role to Pricing Manager to edit thresholds.")

    with st.form("guardrail_settings_form"):
        st.subheader("Margin and discount limits")
        left, right = st.columns(2)
        min_margin = left.number_input("Minimum margin (%)", min_value=0.0, max_value=99.9, step=0.5, value=float(current.minMargin), disabled=not manager)
        max_disc = right.number_input("Maximum agreement discount off retail (%)", min_value=0.0, max_value=100.0, step=1.0, value=float(current.maxDisc), disabled=not manager)
        max_stack = left.number_input("Maximum combined discount off retail (%)", min_value=0.0, max_value=100.0, step=1.0, value=float(current.maxStack), disabled=not manager)
        peer_var = right.number_input("Peer median variance warning (%)", min_value=0.0, max_value=100.0, step=1.0, value=float(current.peerVar), disabled=not manager)
        opp_gap = left.number_input("Opportunity gap threshold (%)", min_value=0.0, max_value=100.0, step=1.0, value=float(current.oppGap), disabled=not manager)

        st.subheader("Price comparison and stacking policy")
        col_a, col_b = st.columns(2)
        check_retail = col_a.checkbox("Flag agreements above retail", value=current.checkRetail, disabled=not manager)
        check_bracket = col_b.checkbox("Flag agreements above customer bracket", value=current.checkBracket, disabled=not manager)
        allow_zpra = col_a.checkbox("Allow ZPRA on top of an agreement", value=current.allowZPRA, disabled=not manager)
        allow_zprp = col_b.checkbox("Allow ZPRP on top of an agreement", value=current.allowZPRP, disabled=not manager)
        st.subheader("5GL to 1GL ratio band")
        ratio_a, ratio_b = st.columns(2)
        ratio_lo = ratio_a.number_input("Lower bound", min_value=0.0, max_value=20.0, step=0.1, value=float(current.ratioLo), disabled=not manager)
        ratio_hi = ratio_b.number_input("Upper bound", min_value=0.1, max_value=30.0, step=0.1, value=float(current.ratioHi), disabled=not manager)
        submitted = st.form_submit_button("Save guardrails", type="primary", disabled=not manager)

    if submitted and manager:
        values = {
            "minMargin": min_margin, "maxDisc": max_disc, "maxStack": max_stack,
            "peerVar": peer_var, "ratioLo": ratio_lo, "ratioHi": ratio_hi,
            "allowZPRA": allow_zpra, "allowZPRP": allow_zprp,
            "checkRetail": check_retail, "checkBracket": check_bracket, "oppGap": opp_gap,
        }
        try:
            updated = settings_dict(GuardrailSettings(**values))
        except ValueError as exc:
            st.error(str(exc))
        else:
            changes = update_guardrail_settings(state, role, updated)
            if changes:
                persist_state(state)
                st.success("Guardrails saved and audited. Analysis pages recalculate with the new thresholds.")
                st.rerun()
            else:
                st.info("No guardrail values changed.")

    if st.button("Restore default guardrails", disabled=not manager, key="restore_default_guardrails") and manager:
        defaults = settings_dict()
        changes = update_guardrail_settings(state, role, defaults, action="Guardrails reset")
        if changes:
            persist_state(state)
            st.rerun()
        else:
            st.info("Guardrails are already at their defaults.")
    st.caption("One settings set applies to every analysis page and future workflow review.")


def render_audit_page(state: dict[str, Any]) -> None:
    """Show the append-only audit log with filters and CSV export."""
    st.markdown("Every settings or hold change, state import/reset, and role switch is appended here.")
    events = pd.DataFrame(state.get("audit", []), columns=["ts", "who", "action", "detail"])
    if events.empty:
        st.info("No audited changes yet.")
        return
    controls = st.columns(3)
    role = controls[0].selectbox("Role", ["All", *sorted(events["who"].dropna().unique())], key="audit_role_filter")
    action = controls[1].selectbox("Action", ["All", *sorted(events["action"].dropna().unique())], key="audit_action_filter")
    query = controls[2].text_input("Search audit details", key="audit_search")
    filtered = events.copy()
    if role != "All":
        filtered = filtered[filtered["who"] == role]
    if action != "All":
        filtered = filtered[filtered["action"] == action]
    if query.strip():
        needle = query.strip().casefold()
        matched = filtered[["ts", "who", "action", "detail"]].astype(str).agg(" ".join, axis=1).str.casefold().str.contains(needle, regex=False)
        filtered = filtered[matched]
    filtered = filtered.sort_values("ts", ascending=False, kind="stable")
    st.download_button(
        "Download filtered audit as CSV", filtered.to_csv(index=False).encode("utf-8-sig"),
        file_name="priceiq-audit.csv", mime="text/csv", key="audit_csv_download",
    )
    st.write(f"**{len(filtered):,}** audit event(s)")
    page_size = 100
    page_key = "audit_page"
    page_count = max(1, (len(filtered) + page_size - 1) // page_size)
    page = min(int(st.session_state.get(page_key, 0)), page_count - 1)
    st.session_state[page_key] = page
    st.dataframe(filtered.iloc[page * page_size:(page + 1) * page_size], width="stretch", hide_index=True, height=520)
    left, center, right = st.columns([1, 3, 1])
    if left.button("Previous", key="audit_prev", disabled=page == 0):
        st.session_state[page_key] = page - 1
        st.rerun()
    center.caption(f"Rows {page * page_size + 1:,}–{min((page + 1) * page_size, len(filtered)):,} of {len(filtered):,}")
    if right.button("Next", key="audit_next", disabled=page + 1 >= page_count):
        st.session_state[page_key] = page + 1
        st.rerun()
