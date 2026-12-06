"""Streamlit renderers for the five M3 analysis pages."""

from __future__ import annotations

from html import escape
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.analytics import filter_analysis_frame, opportunity_rows, overview_metrics
from core.engine import FLAGS

BUCKET_LABELS = {
    "30": "Expiring in 30 days",
    "60": "Expiring in 31–60 days",
    "90": "Expiring in 61–90 days",
    "renewed": "Renewed (successor loaded)",
    "active": "Active (over 90 days)",
    "future": "Future dated",
    "expired": "Expired",
}


def render_overview(frame: pd.DataFrame, hold_count: int, pending: int, ready: int) -> None:
    """Render the overview KPIs and prototype-style charts."""
    stats = overview_metrics(frame)
    st.markdown(
        f"{stats['expiring_30']:,} agreements expire within 30 days; "
        f"{stats['blocked']:,} current or future agreements trigger a blocking guardrail."
    )
    metric_rows = [
        [("Current & future agreements", stats["live"]), ("Accounts", stats["accounts"]),
         ("Expiring ≤30 days", stats["expiring_30"]), ("Expiring ≤60 days", stats["expiring_60"])],
        [("Expiring ≤90 days", stats["expiring_90"]), ("Block flagged", stats["blocked"]),
         ("Warning only", stats["warnings"]), ("Seeded holds", hold_count)],
    ]
    for row in metric_rows:
        columns = st.columns(4)
        for column, (label, value) in zip(columns, row, strict=True):
            column.metric(label, f"{value:,}")
    st.caption(f"Approvals: {pending:,} submitted · {ready:,} approved and ready to post")

    left, right = st.columns(2)
    with left:
        st.subheader("Agreement expiry outlook")
        counts = stats["counts"]
        expiry = pd.DataFrame({
            "Bucket": ["Next 30 days", "31–60 days", "61–90 days", "Beyond 90 days", "Renewed", "Future dated"],
            "Agreements": [counts["30"], counts["60"], counts["90"], counts["active"], counts["renewed"], counts["future"]],
        })
        st.bar_chart(expiry, x="Bucket", y="Agreements", horizontal=True, height=310)
        st.caption("Successors starting the day after expiry are counted as renewed.")
    with right:
        st.subheader("Guardrail flags by rule")
        st.bar_chart(stats["flag_counts"], x="Flag", y="Count", horizontal=True, height=310)
        st.caption("Flags can overlap; red rules block, amber rules warn.")

    left, right = st.columns(2)
    with left:
        st.subheader("Current and future agreements by rep")
        reps = stats["rep_counts"].rename(columns={"rep": "Rep"})
        if reps.empty:
            st.info("No live agreement records to chart.")
        else:
            st.bar_chart(reps, x="Rep", y=["Blocked", "Warnings"], horizontal=True, height=320)
    with right:
        st.subheader("Materials with the most flagged agreements")
        materials = stats["material_counts"]
        if materials.empty:
            st.info("No flagged agreements in the current view.")
        else:
            st.bar_chart(materials, x="Material", y="Flagged agreements", horizontal=True, height=320)
    st.caption("Retail, bracket, cost, Expo, secondary discounts, and seeded holds are illustrative synthetic fields.")


def _filter_widgets(prefix: str, frame: pd.DataFrame, *, include_flag: bool = True) -> dict[str, str]:
    """Render compact, shared filters and return normalized filter values."""
    row1 = st.columns(4)
    rep = row1[0].selectbox("Sales rep", ["All", *sorted(frame["rep"].dropna().unique())], key=f"{prefix}_rep")
    account = row1[1].selectbox("Account", ["All", *sorted(frame["account"].dropna().unique())], key=f"{prefix}_account")
    line = row1[2].selectbox("Product line", ["All", *sorted(frame["product_line"].dropna().unique())], key=f"{prefix}_line")
    unit = row1[3].selectbox("Size", ["All", *sorted(frame["unit"].dropna().unique())], key=f"{prefix}_unit")
    row2 = st.columns(4)
    sheen_options = [value for value in sorted(frame["sheen"].dropna().unique()) if value]
    sheen = row2[0].selectbox("Sheen", ["All", *sheen_options], key=f"{prefix}_sheen")
    validity_values = ["Current & future", "All", "30", "60", "90", "renewed", "active", "future", "expired"]
    validity = row2[1].selectbox(
        "Validity", validity_values,
        format_func=lambda value: BUCKET_LABELS.get(value, value),
        key=f"{prefix}_validity",
    )
    flag_options = ["Any", "Any flagged rule", "Block", *[flag.name for flag in FLAGS]] if include_flag else ["Any"]
    flag = row2[2].selectbox("Guardrail", flag_options, key=f"{prefix}_flag")
    search = row2[3].text_input("Search account, material, or ID", key=f"{prefix}_search")
    return {"rep": rep, "account": account, "product_line": line, "unit": unit,
            "sheen": sheen, "validity": validity, "flag": flag, "search": search}


def _table_view(rows: pd.DataFrame, key: str, *, opportunity: bool = False) -> int | None:
    """Show a styled, selectable page of rows and return the selected source index."""
    page_key = f"{key}_page"
    signature = tuple((name, str(value)) for name, value in st.session_state.get(f"{key}_filter_signature", ()))
    current_signature = tuple((name, str(value)) for name, value in st.session_state.get(f"{key}_filter_current", {}).items())
    if current_signature != signature:
        st.session_state[page_key] = 0
        st.session_state[f"{key}_filter_signature"] = current_signature
    page_size = 50
    page_count = max(1, (len(rows) + page_size - 1) // page_size)
    page = min(int(st.session_state.get(page_key, 0)), page_count - 1)
    st.session_state[page_key] = page
    visible = rows.iloc[page * page_size:(page + 1) * page_size].copy()
    if visible.empty:
        st.info("No agreements match these filters.")
        return None

    if opportunity:
        columns = {
            "account": "Account", "rep": "Rep", "material": "Material", "unit": "Size",
            "price": "Current price", "peer_median": "Peer median", "bracket_price": "Bracket",
            "gap_to_peer_pct": "Gap to peer (%)", "gap_to_bracket_pct": "Gap to bracket (%)",
            "suggested_price": "Suggested price", "upside_per_line": "Upside / line",
            "flag_names": "Guardrails",
        }
    else:
        columns = {
            "agreement_id": "Agreement ID", "account": "Account", "rep": "Rep", "material": "Material",
            "product_line": "Product line", "sheen": "Sheen", "unit": "Size", "validity_bucket": "Validity",
            "valid_from": "Valid from", "valid_to": "Valid to", "price": "Agreement price",
            "bracket_price": "Bracket", "retail_price": "Retail", "net_price": "Net at register",
            "margin_pct": "Margin (%)", "flag_names": "Guardrails",
        }
    shown = visible.rename(columns=columns).copy()
    wanted = list(columns.values())
    shown = shown[wanted]
    if opportunity:
        for column in ("Gap to peer (%)", "Gap to bracket (%)"):
            shown[column] = shown[column].round(1)
        shown["Upside / line"] = shown["Upside / line"].round(2)
    else:
        shown["Validity"] = shown["Validity"].map(lambda value: BUCKET_LABELS.get(value, value))
        shown["Margin (%)"] = shown["Margin (%)"].round(1)
    styled = shown.style.map(
        lambda value: "background-color:#fde7e5;color:#b3261e" if "Below margin" in str(value) or "Stacked" in str(value)
        else ("background-color:#fff3dc;color:#a86a00" if value != "Pass" else "background-color:#e6f4ec;color:#1f7a4d"),
        subset=["Guardrails"],
    )
    config: dict[str, Any] = {
        "Agreement ID": st.column_config.NumberColumn("Agreement ID", format="%d"),
    }
    for column in ("Agreement price", "Bracket", "Retail", "Net at register", "Current price", "Peer median", "Suggested price", "Upside / line"):
        if column in shown.columns:
            config[column] = st.column_config.NumberColumn(column, format="$%.2f")
    event = st.dataframe(
        styled, width="stretch", hide_index=True, height=440,
        key=f"{key}_table_{page}", on_select="rerun", selection_mode="single-row",
        column_config=config,
    )
    selected = getattr(getattr(event, "selection", None), "rows", [])
    selected_source = int(visible.index[selected[0]]) if selected else None
    left, middle, right = st.columns([1, 3, 1])
    if left.button("Previous", key=f"{key}_prev", disabled=page == 0):
        st.session_state[page_key] = page - 1
        st.rerun()
    middle.caption(f"Rows {page * page_size + 1:,}–{min((page + 1) * page_size, len(rows)):,} of {len(rows):,}")
    if right.button("Next", key=f"{key}_next", disabled=(page + 1) >= page_count):
        st.session_state[page_key] = page + 1
        st.rerun()
    return selected_source


def _open_waterfall(row_index: int | None, frame: pd.DataFrame, label: str) -> None:
    if row_index is None:
        st.caption("Select a row in the table to open its price waterfall.")
        return
    if st.button(label, key=f"open_waterfall_{label}"):
        st.session_state["selected_agreement_id"] = int(frame.loc[row_index, "agreement_id"])
        st.session_state["waterfall_account"] = str(frame.loc[row_index, "account"])
        st.session_state["waterfall_agreement"] = int(frame.loc[row_index, "agreement_id"])
        st.session_state["navigation"] = "Price waterfall"
        st.rerun()


def render_explorer(frame: pd.DataFrame) -> None:
    """Render searchable, paginated agreement explorer with row selection."""
    st.caption("Browse the masked District 33 agreement records and their current register prices.")
    filters = _filter_widgets("explorer", frame)
    rows = filter_analysis_frame(frame, **filters)
    st.session_state["explorer_filter_current"] = filters
    st.write(f"**{len(rows):,}** matching agreements")
    selected = _table_view(rows, "explorer")
    _open_waterfall(selected, frame, "Open selected agreement in Price Waterfall")


def render_flags(frame: pd.DataFrame) -> None:
    """Render live flag totals and a filtered, paginated flagged agreement table."""
    live = frame[frame["is_live"]]
    masks = live["mask"].to_numpy(dtype="uint16")
    summary = pd.DataFrame([
        {"Rule": flag.name, "Severity": flag.severity.title(), "Flagged agreements": int((masks & flag.bit != 0).sum())}
        for flag in FLAGS
    ]).sort_values(["Severity", "Flagged agreements"], ascending=[True, False])
    st.bar_chart(summary, x="Rule", y="Flagged agreements", horizontal=True, height=360)
    st.dataframe(summary, hide_index=True, width="stretch")
    filters = _filter_widgets("flags", frame)
    if filters["flag"] == "Any":
        filters["flag"] = "Any flagged rule"
    rows = filter_analysis_frame(frame, **filters)
    st.session_state["flags_filter_current"] = filters
    st.write(f"**{len(rows):,}** matching flagged agreements")
    selected = _table_view(rows, "flags")
    _open_waterfall(selected, frame, "Open selected agreement in Price Waterfall")


def render_opportunities(frame: pd.DataFrame, opp_gap: float) -> None:
    """Render current pricing opportunities ranked by available per-line uplift."""
    st.markdown(
        f"Current agreements at least **{opp_gap:g}%** below a peer median or customer bracket. "
        "Suggested prices are capped at the lower of those two reference prices."
    )
    rows = opportunity_rows(frame, opp_gap)
    rep_column, unit_column = st.columns(2)
    rep = rep_column.selectbox("Sales rep", ["All", *sorted(frame["rep"].dropna().unique())], key="opportunities_rep")
    unit = unit_column.selectbox("Size", ["All", *sorted(frame["unit"].dropna().unique())], key="opportunities_unit")
    if rep != "All":
        rows = rows[rows["rep"] == rep]
    if unit != "All":
        rows = rows[rows["unit"] == unit]
    st.session_state["opportunities_filter_current"] = {"rep": rep, "unit": unit}
    if rows.empty:
        st.info("No current agreements meet the opportunity threshold.")
        return
    average_gap = rows[["gap_to_peer_pct", "gap_to_bracket_pct"]].max(axis=1).mean()
    a, b, c = st.columns(3)
    a.metric("Qualified agreement lines", f"{len(rows):,}")
    b.metric("Average gap to reference", f"{average_gap:.1f}%")
    c.metric("Potential increase per line", f"${rows['upside_per_line'].sum():,.2f}")
    st.caption("Quantities and sales volumes are not present in the supplied data, so this is per-line price uplift, not revenue.")
    chart_rows = rows.head(15).copy()
    chart_rows["Opportunity"] = chart_rows["account"] + " · " + chart_rows["material"]
    st.bar_chart(chart_rows, x="Opportunity", y="upside_per_line", horizontal=True, height=420)
    selected = _table_view(rows, "opportunities", opportunity=True)
    _open_waterfall(selected, frame, "Open selected opportunity in Price Waterfall")


def render_waterfall(frame: pd.DataFrame, min_margin: float, max_stack: float, allow_zpra: bool, allow_zprp: bool) -> None:
    """Choose an account agreement and display its price formation waterfall."""
    live = frame[frame["is_live"]]
    if live.empty:
        st.info("There are no current or future agreements to inspect.")
        return
    account_options = sorted(live["account"].unique())
    selected_id = st.session_state.get("selected_agreement_id")
    selected_record = live[live["agreement_id"] == selected_id]
    default_account = selected_record.iloc[0]["account"] if not selected_record.empty else account_options[0]
    if "waterfall_account" not in st.session_state:
        st.session_state["waterfall_account"] = default_account
    account = st.selectbox("Account", account_options, key="waterfall_account")
    account_rows = live[live["account"] == account]
    ids = account_rows["agreement_id"].astype(int).tolist()
    labels = {
        int(row.agreement_id): f"{row.material} · {row.unit} · {row.valid_from}–{row.valid_to} · #{int(row.agreement_id)}"
        for row in account_rows.itertuples()
    }
    preferred_id = int(selected_id) if selected_id in ids else ids[0]
    if st.session_state.get("waterfall_agreement") not in ids:
        st.session_state["waterfall_agreement"] = preferred_id
    agreement_id = st.selectbox("Agreement", ids, format_func=lambda value: labels[value], key="waterfall_agreement")
    row = account_rows[account_rows["agreement_id"] == agreement_id].iloc[0]
    retail = float(row["retail_price"])
    bracket = float(row["bracket_price"])
    agreement = float(row["price"])
    expo = None if pd.isna(row["expo_price"]) or float(row["expo_price"]) == 0 else float(row["expo_price"])
    win = float(row["winning_price"])
    net = float(row["net_price"])
    cost = float(row["cost"])
    margin_dollars = net - cost
    margin_floor = float(row["margin_floor"])
    secondary_pct = 0.0 if pd.isna(row["secondary_discount_pct"]) else float(row["secondary_discount_pct"])
    secondary_type = "No secondary discount" if pd.isna(row["secondary_discount_type"]) else str(row["secondary_discount_type"])
    win_source = str(row["winning_source"])

    c = st.columns(6)
    c[0].metric("Retail", f"${retail:,.2f}")
    c[1].metric("Bracket", f"${bracket:,.2f}")
    c[2].metric("Agreement", f"${agreement:,.2f}")
    c[3].metric("Expo", "—" if expo is None else f"${expo:,.2f}")
    c[4].metric("Net at register", f"${net:,.2f}")
    c[5].metric("Margin", f"{row['margin'] * 100:.1f}%")
    c = st.columns(3)
    c[0].metric("Product cost", f"${cost:,.2f}")
    c[1].metric("Margin floor", f"${margin_floor:,.2f}")
    c[2].metric("Gross margin per unit", f"${margin_dollars:,.2f}")

    middle = f"Lowest wins ({win_source})"
    expo_reference = bracket if expo is None else expo
    measures = ["absolute", "relative", "relative", "relative", "relative", "relative", "total"]
    values = [retail, bracket - retail, (0.0 if expo is None else expo - bracket), win - expo_reference, net - win, -cost, 0]
    labels_x = [
        "Retail", "Bracket price", "Expo candidate" if expo is not None else "Expo unavailable",
        f"Selected register price ({win_source})", f"{secondary_type} ({secondary_pct:g}%)",
        "Less product cost", "Gross margin $",
    ]
    fig = go.Figure(go.Waterfall(
        name="Price formation", orientation="v", measure=measures, x=labels_x, y=values,
        text=[f"${retail:,.2f}", f"${bracket:,.2f}", "—" if expo is None else f"${expo:,.2f}",
              f"${win:,.2f}", f"${net:,.2f}", f"−${cost:,.2f}", f"${margin_dollars:,.2f}"],
        textposition="outside", connector={"line": {"color": "#9aa1a7"}},
        increasing={"marker": {"color": "#F58220"}},
        decreasing={"marker": {"color": "#53595E"}},
        totals={"marker": {"color": "#E7681F"}},
        hovertemplate="%{x}<br>Running value: $%{y:,.2f}<extra></extra>",
    ))
    fig.update_layout(
        height=470, margin={"l": 20, "r": 20, "t": 50, "b": 100},
        yaxis_title="Dollars per unit", showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig, width="stretch")
    st.caption(
        f"Agreement, bracket, and Expo compete as candidate register prices; the lowest wins. "
        f"Then {secondary_type.lower()} reduces the price. Required net price floor = cost ÷ (1 − {min_margin:g}%) = ${margin_floor:,.2f}. "
        "Retail, bracket, Expo, cost, and discounts are synthetic illustrative fields."
    )
    st.markdown(
        f"**Stacking policy:** ZPRA {('allowed' if allow_zpra else 'not allowed')} · "
        f"ZPRP {('allowed' if allow_zprp else 'not allowed')} · maximum combined discount {max_stack:g}%"
    )
    flags = [flag for flag in FLAGS if int(row["mask"]) & flag.bit]
    if flags:
        st.markdown("**Guardrails:** " + " · ".join(f"{flag.severity.title()}: {escape(flag.name)}" for flag in flags))
    else:
        st.success("No guardrail flags for this agreement price.")
