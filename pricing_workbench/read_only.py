"""Read-only Pricing Workbench views for M3.

All agreement filtering, ordering and pagination execute in PostgreSQL.
Only the requested page (or bounded analytical sample) is materialized in Streamlit.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st
from sqlalchemy import exists, func, select
from sqlalchemy.orm import aliased

from pricing_workbench.db import session_scope
from pricing_workbench.guardrails import GuardrailSettings, evaluate_price
from pricing_workbench.models import (
    Agreement, Batch, Customer, Hold, Material, Rep, SecondaryDiscount, Setting,
)

PAGE_SIZE = 50
ANALYTICS_LIMIT = 5000


def _base_query():
    successor = aliased(Agreement)
    has_successor = exists(select(successor.id).where(
        successor.customer_id == Agreement.customer_id,
        successor.material_id == Agreement.material_id,
        successor.valid_from == Agreement.valid_to + timedelta(days=1),
    )).label("has_successor")
    return (
        select(
            has_successor,
            Agreement.id.label("agreement_id"),
            Agreement.condition_no,
            Agreement.customer_id,
            Customer.name.label("customer"),
            Rep.name.label("rep"),
            Agreement.material_id,
            Material.code.label("material"),
            Material.line,
            Material.sheen,
            Material.size_suffix,
            Agreement.unit,
            Agreement.price_cents,
            Material.retail_cents,
            Material.cost_cents,
            Material.expo_price_cents,
            Customer.bracket_pct,
            Agreement.valid_from,
            Agreement.valid_to,
            Agreement.data_origin,
        )
        .join(Customer, Customer.id == Agreement.customer_id)
        .join(Material, Material.id == Agreement.material_id)
        .outerjoin(Rep, Rep.id == Customer.rep_id)
    )


def _as_frame(rows):
    frame = pd.DataFrame([dict(row) for row in rows])
    if not frame.empty:
        for col in ("price_cents", "retail_cents", "cost_cents", "expo_price_cents"):
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
        frame["price"] = frame["price_cents"] / 100
        frame["retail"] = frame["retail_cents"] / 100
        frame["cost"] = frame["cost_cents"] / 100
        frame["bracket_price"] = frame["retail"] * (1 - frame["bracket_pct"].astype(float) / 100)
        frame["days_to_expiry"] = (pd.to_datetime(frame["valid_to"]).dt.date - date.today()).apply(lambda d: d.days)
        frame["validity_bucket"] = frame.apply(lambda r: _validity_bucket(r["days_to_expiry"], r["valid_from"], r["has_successor"]), axis=1)
    return frame


def _validity_bucket(days: int, valid_from=None, has_successor=False) -> str:
    if valid_from is not None and valid_from > date.today():
        return "Future"
    if days < 0:
        return "Expired"
    if has_successor and days <= 90:
        return "Renewed"
    if days <= 30:
        return "Expiring 30d"
    if days <= 60:
        return "Expiring 60d"
    if days <= 90:
        return "Expiring 90d"
    return "Active"


def _get_settings(session):
    row = session.scalar(select(Setting).where(Setting.id == 1))
    if row is None:
        return GuardrailSettings()
    return GuardrailSettings.from_model(row)


def _active_hold_agreement_ids(session, today):
    # Holds are resolved in the database, not in the browser.
    active = select(Hold).where(Hold.status == "Active", Hold.end >= today, Hold.start <= today)
    rows = session.scalars(active).all()
    agreement_ids = set()
    for hold in rows:
        q = select(Agreement.id).join(Material, Material.id == Agreement.material_id).where(
            Agreement.customer_id == hold.customer_id
        )
        if hold.scope == "agreement" and hold.material_id is not None:
            q = q.where(Agreement.material_id == hold.material_id)
        elif hold.scope == "line" and hold.line:
            q = q.where(Material.line == hold.line)
        agreement_ids.update(session.scalars(q).all())
    return agreement_ids


def _filtered_query(session, rep=None, customer=None, line=None, sheen=None, unit=None, bucket=None):
    q = _base_query()
    if rep and rep != "All":
        q = q.where(Rep.name == rep)
    if customer and customer != "All":
        q = q.where(Customer.name == customer)
    if line and line != "All":
        q = q.where(Material.line == line)
    if sheen and sheen != "All":
        q = q.where(Material.sheen == sheen)
    if unit and unit != "All":
        q = q.where(Agreement.unit == unit)
    today = date.today()
    if bucket == "Expired":
        q = q.where(Agreement.valid_to < today)
    elif bucket == "Expiring 30d":
        q = q.where(Agreement.valid_to.between(today, today + timedelta(days=30)))
    elif bucket == "Expiring 60d":
        q = q.where(Agreement.valid_to.between(today + timedelta(days=31), today + timedelta(days=60)))
    elif bucket == "Expiring 90d":
        q = q.where(Agreement.valid_to.between(today + timedelta(days=61), today + timedelta(days=90)))
    elif bucket == "Future":
        q = q.where(Agreement.valid_from > today)
    elif bucket == "Renewed":
        successor = aliased(Agreement)
        q = q.where(Agreement.valid_to.between(today, today + timedelta(days=90)))
        q = q.where(exists(select(successor.id).where(
            successor.customer_id == Agreement.customer_id,
            successor.material_id == Agreement.material_id,
            successor.valid_from == Agreement.valid_to + timedelta(days=1),
        )))
    elif bucket == "Active":
        q = q.where(Agreement.valid_from <= today, Agreement.valid_to > today + timedelta(days=90))
    return q


def _filters(session, key):
    reps = ["All"] + list(session.scalars(select(Rep.name).order_by(Rep.name)).all())
    customers = ["All"] + list(session.scalars(select(Customer.name).order_by(Customer.name)).all())
    lines = ["All"] + list(session.scalars(select(Material.line).distinct().order_by(Material.line)).all())
    sheens = ["All"] + list(session.scalars(select(Material.sheen).distinct().order_by(Material.sheen)).all())
    units = ["All"] + list(session.scalars(select(Agreement.unit).distinct().order_by(Agreement.unit)).all())
    c1, c2, c3, c4, c5 = st.columns(5)
    rep = c1.selectbox("Sales rep", reps, key=f"{key}_rep")
    customer = c2.selectbox("Customer", customers, key=f"{key}_customer")
    line = c3.selectbox("Product line", lines, key=f"{key}_line")
    sheen = c4.selectbox("Sheen", sheens, key=f"{key}_sheen")
    unit = c5.selectbox("Unit", units, key=f"{key}_unit")
    bucket = st.selectbox("Validity bucket", ["All", "Active", "Future", "Expired", "Expiring 30d", "Expiring 60d", "Expiring 90d", "Renewed"], key=f"{key}_bucket")
    return dict(rep=rep, customer=customer, line=line, sheen=sheen, unit=unit, bucket=None if bucket == "All" else bucket)


def _money(cents):
    return "N/A" if cents is None or pd.isna(cents) else f"${float(cents) / 100:,.2f}"


def _guardrail_rows(session, source):
    settings = _get_settings(session)
    output = []
    # Discounts are fetched in one query for the bounded source set.
    keys = {(int(r.customer_id), int(r.material_id)) for r in source.itertuples()}
    discounts = {}
    if keys:
        customer_ids = {k[0] for k in keys}
        material_ids = {k[1] for k in keys}
        rows = session.scalars(select(SecondaryDiscount).where(
            SecondaryDiscount.customer_id.in_(customer_ids),
            SecondaryDiscount.material_id.in_(material_ids),
        )).all()
        for d in rows:
            discounts.setdefault((d.customer_id, d.material_id), []).append(d)
    # Peer medians are grouped by material and unit for this analytical sample.
    peer_map = source.groupby(["material_id", "unit"])["price_cents"].apply(lambda values: [int(v) for v in values if pd.notna(v) and int(v) > 0]).to_dict()
    for row in source.itertuples():
        result = evaluate_price(
            row._asdict(), int(row.price_cents), settings=settings,
            secondary_discounts=[{"pct": d.pct, "type": d.type} for d in discounts.get((row.customer_id, row.material_id), [])],
            peer_prices_cents=peer_map.get((row.material_id, row.unit), []),
        )
        if result.flags_mask:
            output.append({
                "Agreement": row.condition_no,
                "Customer": row.customer,
                "Rep": row.rep or "Unassigned",
                "Material": row.material,
                "Unit": row.unit,
                "Price": _money(row.price_cents),
                "Flags": result.flags_mask,
                "Severity": "BLOCK" if result.blocking else "WARN",
                "Reasons": "; ".join(flag["detail"] for flag in result.flags),
            })
    return pd.DataFrame(output)


def render():
    st.markdown("## Pricing Workbench")
    st.caption("Read-only commercial visibility backed by the Pricing Workbench PostgreSQL schema.")
    try:
        with session_scope() as session:
            _render_tabs(session)
    except Exception as exc:
        st.error("Pricing Workbench could not connect to its database.")
        st.caption("Configure DATABASE_URL or Streamlit secrets [database].url, then apply the Alembic migration and seed/import data.")
        with st.expander("Technical detail"):
            st.code(str(exc))


def _render_tabs(session):
    tabs = st.tabs(["Executive Overview", "Agreement Explorer", "Guardrail Flags", "Opportunity Finder", "Price Waterfall"])
    with tabs[0]:
        _overview(session)
    with tabs[1]:
        _explorer(session)
    with tabs[2]:
        _flags(session)
    with tabs[3]:
        _opportunities(session)
    with tabs[4]:
        _waterfall(session)


def _overview(session):
    st.subheader("Executive Overview")
    today = date.today()
    total = session.scalar(select(func.count()).select_from(Agreement)) or 0
    live = session.scalar(select(func.count()).select_from(Agreement).where(Agreement.valid_from <= today, Agreement.valid_to >= today)) or 0
    expired = session.scalar(select(func.count()).select_from(Agreement).where(Agreement.valid_to < today)) or 0
    exp30 = session.scalar(select(func.count()).select_from(Agreement).where(Agreement.valid_to.between(today, today + timedelta(days=30)))) or 0
    exp60 = session.scalar(select(func.count()).select_from(Agreement).where(Agreement.valid_to.between(today + timedelta(days=31), today + timedelta(days=60)))) or 0
    exp90 = session.scalar(select(func.count()).select_from(Agreement).where(Agreement.valid_to.between(today + timedelta(days=61), today + timedelta(days=90)))) or 0
    holds = session.scalar(select(func.count()).select_from(Hold).where(Hold.status == "Active", Hold.start <= today, Hold.end >= today)) or 0
    batches = session.scalar(select(func.count()).select_from(Batch).where(Batch.status == "Submitted")) or 0
    cols = st.columns(4)
    cols[0].metric("Total agreements", f"{total:,}")
    cols[1].metric("Currently live", f"{live:,}")
    cols[2].metric("Expired", f"{expired:,}")
    cols[3].metric("Active holds", f"{holds:,}")
    cols = st.columns(3)
    cols[0].metric("Expiring in 30 days", f"{exp30:,}")
    cols[1].metric("Expiring in 60 days", f"{exp60:,}")
    cols[2].metric("Expiring in 90 days", f"{exp90:,}")
    st.caption(f"Submitted batches awaiting approval: {batches:,}.")
    rep_rows = session.execute(
        select(Rep.name, func.count(Agreement.id).label("agreements"))
        .join(Customer, Customer.rep_id == Rep.id)
        .join(Agreement, Agreement.customer_id == Customer.id)
        .group_by(Rep.name).order_by(func.count(Agreement.id).desc()).limit(12)
    ).all()
    if rep_rows:
        st.subheader("Agreement coverage by sales rep")
        st.bar_chart(pd.DataFrame(rep_rows, columns=["Sales rep", "Agreements"]).set_index("Sales rep"))
    st.caption("Validity buckets are based on today's date. Live means valid_from ≤ today ≤ valid_to.")


def _explorer(session):
    st.subheader("Agreement Explorer")
    filters = _filters(session, "m3_explorer")
    page = st.number_input("Page", min_value=1, value=1, step=1, key="m3_explorer_page")
    q = _filtered_query(session, **filters)
    total = session.scalar(select(func.count()).select_from(q.order_by(None).subquery())) or 0
    rows = session.execute(q.order_by(Agreement.valid_to.asc(), Agreement.id.asc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)).mappings().all()
    st.caption(f"Showing page {page} of {max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)} · {total:,} matching agreements · {PAGE_SIZE} rows per page")
    frame = _as_frame(rows)
    if frame.empty:
        st.info("No agreements match these filters.")
        return
    display = frame[["agreement_id", "condition_no", "customer", "rep", "material", "line", "sheen", "unit", "price", "valid_from", "valid_to", "validity_bucket", "data_origin"]].copy()
    display.columns = ["ID", "Condition", "Customer", "Sales rep", "Material", "Line", "Sheen", "Unit", "Price", "Valid from", "Valid to", "Bucket", "Data origin"]
    st.dataframe(display, use_container_width=True, hide_index=True)
    st.download_button("Download current page CSV", display.to_csv(index=False).encode("utf-8"), "pricing_workbench_agreements_page.csv", "text/csv")


def _bounded_analytics_source(session):
    rows = session.execute(_base_query().order_by(Agreement.id).limit(ANALYTICS_LIMIT)).mappings().all()
    return _as_frame(rows)


def _flags(session):
    st.subheader("Guardrail Flags")
    st.caption(f"Guardrail evaluation is currently run over the first {ANALYTICS_LIMIT:,} agreements in stable ID order. Full-dataset batch evaluation is part of the workflow milestone.")
    source = _bounded_analytics_source(session)
    if source.empty:
        st.info("No agreement records are available.")
        return
    flags = _guardrail_rows(session, source)
    if flags.empty:
        st.success("No guardrail flags were found in the evaluated sample.")
        return
    c1, c2 = st.columns(2)
    c1.metric("Flagged agreements", f"{len(flags):,}")
    c2.metric("Blocking", f"{int((flags['Severity'] == 'BLOCK').sum()):,}")
    severity = st.selectbox("Severity", ["All", "BLOCK", "WARN"], key="m3_flag_severity")
    if severity != "All":
        flags = flags[flags["Severity"] == severity]
    st.dataframe(flags, use_container_width=True, hide_index=True)
    st.download_button("Download flags CSV", flags.to_csv(index=False).encode("utf-8"), "pricing_workbench_guardrail_flags.csv", "text/csv")


def _opportunities(session):
    st.subheader("Opportunity Finder")
    st.caption("Ranks agreement prices materially below the same material-and-unit peer median. Revenue upside is not estimated because transaction quantities are not part of this schema.")
    source = _bounded_analytics_source(session)
    if source.empty:
        st.info("No agreement records are available.")
        return
    medians = source.groupby(["material_id", "unit"])["price_cents"].median().rename("peer_median_cents")
    source = source.join(medians, on=["material_id", "unit"])
    source["gap_pct"] = (source["peer_median_cents"] - source["price_cents"]) / source["peer_median_cents"].replace(0, pd.NA) * 100
    with st.container():
        threshold = st.slider("Minimum gap below peer median (%)", 0, 60, 15, key="m3_opp_gap")
    opp = source[source["gap_pct"] >= threshold].copy().sort_values("gap_pct", ascending=False)
    if opp.empty:
        st.info("No opportunities meet the selected threshold.")
        return
    opp["Peer median"] = opp["peer_median_cents"].map(_money)
    opp["Current price"] = opp["price_cents"].map(_money)
    opp["Gap (%)"] = opp["gap_pct"].round(1)
    st.metric("Potential pricing opportunities", f"{len(opp):,}")
    st.dataframe(opp[["condition_no", "customer", "rep", "material", "unit", "Current price", "Peer median", "Gap (%)"]].rename(columns={"condition_no":"Agreement", "customer":"Customer", "rep":"Sales rep", "material":"Material", "unit":"Unit"}), use_container_width=True, hide_index=True)
    st.download_button("Download opportunities CSV", opp.to_csv(index=False).encode("utf-8"), "pricing_workbench_opportunities.csv", "text/csv")


def _waterfall(session):
    st.subheader("Price Waterfall")
    agreements = session.execute(
        select(Agreement.id, Agreement.condition_no, Customer.name, Material.code)
        .join(Customer, Customer.id == Agreement.customer_id)
        .join(Material, Material.id == Agreement.material_id)
        .order_by(Agreement.id.desc()).limit(2000)
    ).all()
    if not agreements:
        st.info("No agreements are available.")
        return
    labels = {f"{r[1]} · {r[2]} · {r[3]}": r[0] for r in agreements}
    selected = st.selectbox("Select agreement", list(labels))
    row = session.execute(_base_query().where(Agreement.id == labels[selected])).mappings().one()
    frame = _as_frame([row])
    item = frame.iloc[0]
    discounts = session.scalars(select(SecondaryDiscount).where(
        SecondaryDiscount.customer_id == int(item.customer_id),
        SecondaryDiscount.material_id == int(item.material_id),
    )).all()
    settings = _get_settings(session)
    result = evaluate_price(row, int(item.price_cents), settings=settings, secondary_discounts=[{"pct": d.pct, "type": d.type} for d in discounts])
    retail = int(item.retail_cents)
    bracket = int(item.bracket_price * 100)
    expo = int(item.expo_price_cents) if pd.notna(item.expo_price_cents) else None
    winning = min([int(item.price_cents), bracket] + ([expo] if expo is not None else []))
    net = int(result.net_price_cents if result.net_price_cents is not None else winning)
    st.write(f"**{item.customer}** · {item.material} · {item.unit} · {item.condition_no}")
    steps = pd.DataFrame([
        {"Stage": "Retail", "Price": retail / 100},
        {"Stage": "Customer bracket", "Price": bracket / 100},
        {"Stage": "Expo cap" if expo is not None else "Expo cap (not set)", "Price": (expo / 100) if expo is not None else None},
        {"Stage": "Agreement price", "Price": int(item.price_cents) / 100},
        {"Stage": "Winning price", "Price": winning / 100},
        {"Stage": "Net after secondary discounts", "Price": net / 100},
        {"Stage": "Product cost", "Price": int(item.cost_cents) / 100},
        {"Stage": "Net margin (%)", "Price": float(result.margin_pct) if result.margin_pct is not None else 0.0},
    ])
    st.dataframe(steps, use_container_width=True, hide_index=True)
    st.bar_chart(steps.dropna().set_index("Stage")["Price"])
    st.caption("Illustrative waterfall uses stored material cost, customer bracket and secondary discounts. It is not an invoice-level realized margin.")
