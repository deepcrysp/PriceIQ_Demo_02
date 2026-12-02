import hashlib
import numpy as np
import pandas as pd
import streamlit as st

DEFAULT_RULES = {
    "minimum_margin_pct": 50.0,
    "maximum_discount_pct": 20.0,
    "stacking_discount_cap_pct": 25.0,
    "peer_variance_pct": 50.0,
    "size_ratio_min": 4.0,
    "size_ratio_max": 5.5,
    "warn_above_retail": True,
    "warn_above_bracket": True,
    "allow_zpra": True,
    "allow_zprp": False,
    "secondary_discount_pct": 3.0,
}

def init_state():
    if "priceiq_guardrails" not in st.session_state:
        st.session_state.priceiq_guardrails = DEFAULT_RULES.copy()
    if "priceiq_guardrail_audit" not in st.session_state:
        st.session_state.priceiq_guardrail_audit = []
    if "priceiq_workflow" not in st.session_state:
        st.session_state.priceiq_workflow = {}
    if "priceiq_workflow_audit" not in st.session_state:
        st.session_state.priceiq_workflow_audit = []

def apply_rep_region_lookup(source):
    """Optionally enrich agreement rows using Patricia's PE/EmplNo to ZSVU extract."""
    df = source.copy()
    lookup_path = __import__("pathlib").Path(__file__).resolve().parent / "data" / "rep_region_lookup.csv"
    if not lookup_path.exists() or "sales_rep" not in df.columns:
        return df
    try:
        lookup = pd.read_csv(lookup_path, dtype=str)
        lookup.columns = [str(c).strip().lower().replace(".", "").replace(" ", "_") for c in lookup.columns]
        rep_col = next((c for c in ["employee_no", "emplno", "employeeno", "pe"] if c in lookup.columns), None)
        if not rep_col or not {"region", "district"}.issubset(lookup.columns):
            return df
        lookup = lookup[[rep_col, "region", "district"]].drop_duplicates()
        lookup = lookup.rename(columns={rep_col: "sales_rep", "region": "lookup_region", "district": "lookup_district"})
        df["sales_rep"] = df["sales_rep"].astype(str).str.strip()
        lookup["sales_rep"] = lookup["sales_rep"].astype(str).str.strip()
        df = df.merge(lookup, on="sales_rep", how="left")
        if "region" not in df:
            df["region"] = "Unknown"
        if "district" not in df:
            df["district"] = "Unknown"
        df["region"] = np.where(df["lookup_region"].notna(), df["lookup_region"], df["region"])
        df["district"] = np.where(df["lookup_district"].notna(), df["lookup_district"], df["district"])
        return df.drop(columns=["lookup_region", "lookup_district"])
    except Exception as exc:
        st.sidebar.warning(f"Rep / region lookup file could not be applied: {exc}")
        return df

def _stable_factor(value, low=0.92, high=1.08):
    digest = hashlib.md5(str(value).encode("utf-8")).hexdigest()
    fraction = int(digest[:8], 16) / 0xFFFFFFFF
    return low + (high - low) * fraction

def add_demo_commercial_fields(source):
    """Add clearly-labelled mock retail/bracket/Expo/cost fields for demo only."""
    df = source.copy()
    if df.empty:
        return df
    group_cols = [c for c in ["material", "unit"] if c in df.columns]
    baseline = (
        df.groupby(group_cols)["agreement_value"].transform("median")
        if group_cols and "agreement_value" in df.columns
        else pd.to_numeric(df.get("agreement_value"), errors="coerce")
    )
    baseline = pd.to_numeric(baseline, errors="coerce").fillna(0).clip(lower=0.01)
    factors = df["material"].astype(str).map(_stable_factor)
    df["mock_retail"] = baseline * factors * 1.28
    df["mock_bracket"] = df["mock_retail"] * 0.84
    df["mock_expo"] = df["mock_retail"] * 0.90
    df["mock_product_cost"] = baseline * factors * 0.48
    df["mock_secondary_discount_pct"] = 3.0
    df["mock_data_label"] = "MOCK - not sourced from SAP"
    return df

def evaluate_guardrails(source, rules=None):
    rules = rules or st.session_state.get("priceiq_guardrails", DEFAULT_RULES)
    df = add_demo_commercial_fields(source)
    if df.empty:
        return df
    price = pd.to_numeric(df.get("agreement_value"), errors="coerce").fillna(0)
    retail = df["mock_retail"].replace(0, np.nan)
    cost = df["mock_product_cost"]
    margin = np.where(price > 0, (price - cost) / price * 100, -100)
    discount = np.where(retail > 0, (retail - price) / retail * 100, 0)
    bracket_gap = np.where(df["mock_bracket"] > 0, (price / df["mock_bracket"] - 1) * 100, 0)
    peer_key = [c for c in ["material", "unit", "region"] if c in df.columns]
    peer_median = df.groupby(peer_key)["agreement_value"].transform("median") if peer_key else pd.Series(price.median(), index=df.index)
    peer_var = np.where(peer_median > 0, (price / peer_median - 1).abs() * 100, 0)

    statuses, reasons = [], []
    secondary_rate = (
        float(rules["secondary_discount_pct"]) / 100
        if rules.get("allow_zpra") or rules.get("allow_zprp") else 0.0
    )
    stacked_base = np.minimum.reduce([
        df["mock_bracket"].to_numpy(dtype=float),
        price.to_numpy(dtype=float),
        df["mock_expo"].to_numpy(dtype=float),
    ])
    stacked_net = stacked_base * (1 - secondary_rate)
    stacked_discount = np.where(retail.to_numpy() > 0, (1 - stacked_net / retail.to_numpy()) * 100, 0)
    stacked_margin = np.where(stacked_net > 0, (stacked_net - cost.to_numpy()) / stacked_net * 100, -100)

    # 5GL / 1GL price-size consistency check by customer and material.
    size_ratio = pd.Series(np.nan, index=df.index, dtype=float)
    if {"unit", "customer", "material"}.issubset(df.columns):
        for (_, _), grp in df.groupby(["customer", "material"], dropna=False):
            one = grp[grp["unit"].astype(str).str.upper().isin(["1GL", "1 GAL", "1GAL"])]["agreement_value"].median()
            five = grp[grp["unit"].astype(str).str.upper().isin(["5GL", "5 GAL", "5GAL"])]["agreement_value"].median()
            if pd.notna(one) and one > 0 and pd.notna(five):
                size_ratio.loc[grp.index] = five / one

    for i in range(len(df)):
        flags = []
        blocked = False
        if margin[i] < float(rules["minimum_margin_pct"]):
            flags.append(f"Below margin floor ({margin[i]:.1f}% < {rules['minimum_margin_pct']:.1f}%)")
            blocked = True
        if discount[i] > float(rules["maximum_discount_pct"]):
            flags.append(f"Discount exceeds limit ({discount[i]:.1f}%)")
        if rules.get("warn_above_retail", True) and price.iloc[i] > df["mock_retail"].iloc[i]:
            flags.append("Agreement price above retail; POS review")
        if rules.get("warn_above_bracket", True) and price.iloc[i] > df["mock_bracket"].iloc[i]:
            flags.append("Above customer bracket price")
        if peer_var[i] > float(rules["peer_variance_pct"]):
            flags.append(f"Peer variance exceeds {rules['peer_variance_pct']:.0f}% within region")
        if stacked_margin[i] < float(rules["minimum_margin_pct"]):
            flags.append(f"Stacked net price below margin floor ({stacked_margin[i]:.1f}%)")
            blocked = True
        if stacked_discount[i] > float(rules["stacking_discount_cap_pct"]):
            flags.append(f"Stacked discount exceeds combined cap ({stacked_discount[i]:.1f}%)")
            blocked = True
        if pd.notna(size_ratio.iloc[i]) and not (
            float(rules["size_ratio_min"]) <= size_ratio.iloc[i] <= float(rules["size_ratio_max"])
        ):
            flags.append(f"5GL / 1GL size ratio outside {rules['size_ratio_min']:.1f}–{rules['size_ratio_max']:.1f}x")
        statuses.append("Block" if blocked else ("Warning" if flags else "Pass"))
        reasons.append("; ".join(flags) if flags else "Within configured demo guardrails")
    df["guardrail_status"] = statuses
    df["guardrail_reason"] = reasons
    df["mock_margin_pct"] = np.round(margin, 1)
    df["mock_discount_pct"] = np.round(discount, 1)
    df["mock_peer_variance_pct"] = np.round(peer_var, 1)
    df["mock_peer_median"] = peer_median
    df["mock_bracket_gap_pct"] = np.round(bracket_gap, 1)
    df["mock_stacked_net_price"] = np.round(stacked_net, 2)
    df["mock_stacked_margin_pct"] = np.round(stacked_margin, 1)
    df["mock_stacked_discount_pct"] = np.round(stacked_discount, 1)
    df["mock_size_ratio"] = size_ratio.round(2)
    return df

def render_guardrail_settings(source=None):
    init_state()
    st.title("Global Guardrail Settings")
    st.caption("One shared rule set for anomaly review, opportunity recommendations, agreement status and bulk workflow checks.")
    role = st.selectbox("Demo role", ["Pricing Manager", "Sales Admin user"], key="guardrail_demo_role")
    editable = role == "Pricing Manager"
    if not editable:
        st.info("Read-only view. In production, role access must be enforced by enterprise identity and authorization.")
    current = st.session_state.priceiq_guardrails.copy()
    with st.form("guardrail_settings_form"):
        c1, c2 = st.columns(2)
        with c1:
            minimum = st.slider("Minimum margin floor (%)", 0, 90, int(current["minimum_margin_pct"]), disabled=not editable)
            max_discount = st.slider("Maximum discount from retail (%)", 0, 80, int(current["maximum_discount_pct"]), disabled=not editable)
            peer = st.slider("Peer variance threshold (%)", 5, 150, int(current["peer_variance_pct"]), disabled=not editable)
            stack_cap = st.slider("Maximum combined stacked discount (%)", 0, 80, int(current["stacking_discount_cap_pct"]), disabled=not editable)
        with c2:
            above_retail = st.checkbox("Warn when agreement is above retail", value=bool(current["warn_above_retail"]), disabled=not editable)
            above_bracket = st.checkbox("Warn when agreement is above bracket", value=bool(current["warn_above_bracket"]), disabled=not editable)
            size_min = st.number_input("5GL / 1GL minimum ratio", 1.0, 10.0, float(current["size_ratio_min"]), 0.1, disabled=not editable)
            size_max = st.number_input("5GL / 1GL maximum ratio", 1.0, 12.0, float(current["size_ratio_max"]), 0.1, disabled=not editable)
            allow_zpra = st.checkbox("Allow ZPRA secondary discount", value=bool(current["allow_zpra"]), disabled=not editable)
            allow_zprp = st.checkbox("Allow ZPRP secondary discount", value=bool(current["allow_zprp"]), disabled=not editable)
            secondary = st.slider("Mock secondary discount (%)", 0, 20, int(current["secondary_discount_pct"]), disabled=not editable)
        save = st.form_submit_button("Save global rules", disabled=not editable, type="primary")
    if save:
        updated = {
            "minimum_margin_pct": float(minimum), "maximum_discount_pct": float(max_discount),
            "peer_variance_pct": float(peer), "stacking_discount_cap_pct": float(stack_cap),
            "size_ratio_min": float(size_min), "size_ratio_max": float(size_max),
            "warn_above_retail": bool(above_retail), "warn_above_bracket": bool(above_bracket),
            "allow_zpra": bool(allow_zpra), "allow_zprp": bool(allow_zprp),
            "secondary_discount_pct": float(secondary),
        }
        old = st.session_state.priceiq_guardrails.copy()
        st.session_state.priceiq_guardrails = updated
        st.session_state.priceiq_guardrail_audit.append({
            "Changed By": role, "When (local session)": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Old Rules": str(old), "New Rules": str(updated)
        })
        st.success("Global guardrails saved. Revisit other pages to see refreshed flags.")
        st.rerun()
    st.subheader("Current policy")
    st.json(st.session_state.priceiq_guardrails)
    if source is not None and not source.empty:
        live_check = evaluate_guardrails(source)
        c1, c2, c3 = st.columns(3)
        c1.metric("Pass", f"{(live_check['guardrail_status'] == 'Pass').sum():,}")
        c2.metric("Warning", f"{(live_check['guardrail_status'] == 'Warning').sum():,}")
        c3.metric("Block", f"{(live_check['guardrail_status'] == 'Block').sum():,}")
        st.caption("These counts are recalculated from the current session's selected region/district data using the same shared rules.")
    st.subheader("Stacking policy walkthrough")
    retail = st.number_input("Illustrative retail price", min_value=1.0, value=100.0, key="stack_retail")
    bracket = retail * 0.84
    agreement = retail * 0.82
    expo = retail * 0.90
    lowest = min(bracket, agreement, expo)
    secondary_value = lowest * (1 - (st.session_state.priceiq_guardrails["secondary_discount_pct"] / 100))
    combined_discount = (1 - secondary_value / retail) * 100
    margin_assumption = (secondary_value - retail * 0.48) / secondary_value * 100
    st.dataframe(pd.DataFrame([
        ["Retail (mock ZRPM)", retail], ["Customer bracket (mock ZCPG)", bracket],
        ["Agreement", agreement], ["Expo (mock)", expo], ["Lowest wins", lowest],
        ["Allowed secondary discount (mock ZPRA/ZPRP)", lowest-secondary_value],
        ["Net price", secondary_value], ["Illustrative margin (mock cost)", margin_assumption],
        ["Combined discount from retail (%)", combined_discount],
    ], columns=["Stacking stage", "Value"]), hide_index=True, use_container_width=True)
    if combined_discount > st.session_state.priceiq_guardrails["stacking_discount_cap_pct"] or margin_assumption < st.session_state.priceiq_guardrails["minimum_margin_pct"]:
        st.error("Stacking scenario is blocked by the configured global rules.")
    else:
        st.success("Stacking scenario passes the configured demo rules.")
    st.caption("Retail, bracket, Expo, cost and secondary-discount values in this walkthrough are mock assumptions, not SAP values.")
    st.subheader("Guardrail change audit")
    audit = st.session_state.priceiq_guardrail_audit
    if audit:
        st.dataframe(pd.DataFrame(audit), hide_index=True, use_container_width=True)
    else:
        st.info("No setting changes recorded in this session.")

def render_price_change_workflow(source):
    init_state()
    st.title("Price Change Workflow")
    st.caption("Six-step demo workflow from expiry or price-change insight through approval and simulated SAP posting. No SAP connection or live posting is performed.")
    data = source.copy()
    data = data.reset_index(drop=True)
    if "_row_id" not in data:
        data["_row_id"] = np.arange(len(data))
    data = data.drop_duplicates(subset=["_row_id"], keep="first")
    demo = add_demo_commercial_fields(data)
    if "sales_rep" not in demo.columns:
        demo["sales_rep"] = "Rep not supplied"
    demo["days_to_expiry"] = (pd.to_datetime(demo["valid_to"], errors="coerce") - pd.Timestamp.now().normalize()).dt.days
    w = st.session_state.priceiq_workflow
    step_labels = [
        "1. Identify agreements", "2. Choose action", "3. Bulk price increase",
        "4. Guardrail & anomaly check", "5. Approval", "6. Post to SAP (mock)"
    ]
    step = st.radio("Workflow step", step_labels, horizontal=True, key="priceiq_workflow_step")
    st.caption("District 33 is highlighted where present. Rep and region fields use the provided extract when available; missing values remain explicitly unknown.")
    region_opts = sorted(demo["region"].fillna("Unknown").astype(str).unique())
    district_opts = sorted(demo["district"].fillna("Unknown").astype(str).unique())
    rep_opts = sorted(demo["sales_rep"].fillna("Unknown").astype(str).unique())
    c1,c2,c3 = st.columns(3)
    with c1: regions = st.multiselect("Region", region_opts, default=region_opts, key="wf_regions")
    with c2: districts = st.multiselect("District", district_opts, default=[x for x in district_opts if x == "33"] or district_opts, key="wf_districts")
    with c3: reps = st.multiselect("Assigned rep", rep_opts, default=rep_opts, key="wf_reps")
    scoped = demo[demo["region"].fillna("Unknown").astype(str).isin(regions) & demo["district"].fillna("Unknown").astype(str).isin(districts) & demo["sales_rep"].fillna("Unknown").astype(str).isin(reps)].copy()

    if step == step_labels[0]:
        bucket_options = ["Next 30 days", "31–60 days", "61–90 days", "All expiring"]
        initial_bucket = st.session_state.pop("wf_initial_bucket", "Next 30 days")
        bucket = st.selectbox("Expiry bucket", bucket_options, index=bucket_options.index(initial_bucket) if initial_bucket in bucket_options else 0, key="wf_expiry_bucket")
        if bucket == "Next 30 days": scoped = scoped[scoped["days_to_expiry"].between(0,30)]
        elif bucket == "31–60 days": scoped = scoped[scoped["days_to_expiry"].between(31,60)]
        elif bucket == "61–90 days": scoped = scoped[scoped["days_to_expiry"].between(61,90)]
        else: scoped = scoped[scoped["days_to_expiry"].between(0,90)]
        customers = sorted(scoped["customer"].astype(str).unique())
        materials = sorted(scoped["material"].astype(str).unique())
        c1,c2 = st.columns(2)
        with c1: cust = st.multiselect("Customer", customers, key="wf_customer")
        with c2: mats = st.multiselect("Material / SKU", materials, key="wf_material")
        if cust: scoped = scoped[scoped["customer"].astype(str).isin(cust)]
        if mats: scoped = scoped[scoped["material"].astype(str).isin(mats)]
        st.write(f"{len(scoped):,} matching agreements")
        selectable = scoped[["_row_id","agreement_id","customer","material","unit","agreement_value","valid_from","valid_to","region","district","sales_rep"]].copy()
        selectable.insert(0,"Select",False)
        edited = st.data_editor(selectable, hide_index=True, use_container_width=True, disabled=[c for c in selectable.columns if c != "Select"], key="wf_select_expiring")
        if st.button("Save selected agreements", type="primary"):
            w["selected_ids"] = edited.loc[edited["Select"], "_row_id"].astype(int).tolist()
            w["source_mode"] = "expiry"
            st.success(f"Selected {len(w['selected_ids'])} agreement(s).")
    elif step == step_labels[1]:
        ids = w.get("selected_ids", [])
        selected = demo[demo["_row_id"].isin(ids)].copy()
        st.write(f"Selected agreements: {len(selected)}")
        if selected.empty:
            st.warning("Select agreements in Step 1 first.")
        else:
            action = st.radio("Choose action", ["Extend", "Update price"], horizontal=True)
            if action == "Extend":
                new_date = st.date_input("New Valid To date", value=(pd.Timestamp.now()+pd.Timedelta(days=365)).date())
                if st.button("Apply extension to selected agreements"):
                    w["action"] = "Extend"
                    w["new_valid_to"] = str(new_date)
                    st.success(f"Preview: {len(selected)} agreements will be extended to {new_date}. No SAP data has been changed.")
            else:
                edit = selected[["_row_id","customer","material","agreement_value","valid_from","valid_to"]].rename(columns={"agreement_value":"as_is_price"})
                edit["new_price"] = edit["as_is_price"]
                changed = st.data_editor(edit, hide_index=True, use_container_width=True, disabled=["_row_id","customer","material","as_is_price","valid_from","valid_to"], key="wf_step2_prices")
                if st.button("Save price update preview"):
                    w["price_grid"] = changed.to_dict("records")
                    w["action"] = "Update price"
                    st.success("Price update preview saved for Step 4 checks.")
    elif step == step_labels[2]:
        st.subheader("Bulk price increase")
        sku_list = sorted(scoped["material"].astype(str).unique())
        chosen = st.multiselect("Select SKUs / material references", sku_list, default=sku_list[:min(3,len(sku_list))])
        pct = st.number_input("Increase (%)", min_value=-50.0, max_value=100.0, value=3.0, step=0.5)
        effective = st.date_input("Effective date", value=(pd.Timestamp.now()+pd.Timedelta(days=14)).date())
        st.caption("Demo hold list: a small deterministic sample of records is held to illustrate exclusions. Replace with approved Sales Rep / DSM hold feed.")
        selected = scoped[scoped["material"].astype(str).isin(chosen)].copy()
        if not selected.empty:
            holds_path = __import__("pathlib").Path(__file__).resolve().parent / "data" / "demo_holds.csv"
            if holds_path.exists():
                holds = pd.read_csv(holds_path, dtype=str).fillna("")
                if {"material", "hold_requested_by"}.issubset(holds.columns):
                    selected = selected.merge(
                        holds[["material", "hold_requested_by"] + (["customer"] if "customer" in holds.columns else [])].drop_duplicates(),
                        on=["material", "customer"] if "customer" in holds.columns else ["material"],
                        how="left",
                    )
                else:
                    selected["hold_requested_by"] = ""
            else:
                selected["hold_requested_by"] = np.where(selected.index % 17 == 0, "DSM - demo hold", "")
            selected["hold_requested_by"] = selected["hold_requested_by"].fillna("")
            selected["new_price"] = (selected["agreement_value"] * (1+pct/100)).round(2)
            selected["effective_date"] = str(effective)
            selected["workflow_status"] = np.where(selected["hold_requested_by"].ne(""), "Excluded - Hold", "Included")
            selected["hold_note"] = np.where(selected["hold_requested_by"].ne(""), "Hold — requested by " + selected["hold_requested_by"], "")
            preview = selected[["_row_id","agreement_id","customer","material","unit","agreement_value","new_price","valid_from","valid_to","effective_date","workflow_status","hold_note"]].rename(columns={"agreement_value":"as_is_price"})
            st.dataframe(preview, hide_index=True, use_container_width=True)
            if st.button("Save bulk increase batch", type="primary"):
                w["bulk_batch"] = preview.to_dict("records")
                w["bulk_pct"] = pct
                w["effective_date"] = str(effective)
                w["action"] = "Bulk price increase"
                st.success(f"Saved {len(preview):,} lines. {int((preview['workflow_status']=='Excluded - Hold').sum()):,} held lines are excluded.")
        else:
            st.info("Select at least one material to preview.")
    elif step == step_labels[3]:
        batch = pd.DataFrame(w.get("bulk_batch", []))
        if batch.empty and w.get("price_grid"):
            batch = pd.DataFrame(w["price_grid"])
        if batch.empty:
            st.warning("Create a price update in Step 2 or a bulk increase in Step 3 first.")
        else:
            if "workflow_status" in batch:
                batch = batch[batch["workflow_status"] != "Excluded - Hold"].copy()
            batch["agreement_value"] = pd.to_numeric(batch.get("new_price", batch.get("as_is_price", 0)), errors="coerce")
            base = demo[demo["_row_id"].isin(batch.get("_row_id", pd.Series(dtype=int)))].copy()
            if base.empty:
                base = demo.head(len(batch)).copy()
            base = base.reset_index(drop=True)
            batch = batch.reset_index(drop=True)
            base["agreement_value"] = batch["agreement_value"].values[:len(base)]
            checked = evaluate_guardrails(base)
            out = batch.copy()
            out["Guardrail"] = checked["guardrail_status"].values
            out["Reason"] = checked["guardrail_reason"].values
            out["Mock margin %"] = checked["mock_margin_pct"].values
            out["Reviewer action"] = "Pending"
            out["Reviewer comment"] = ""
            st.caption("Open a flagged line, accept with a comment, or send it back. These decisions are demo-session only.")
            reviewed = st.data_editor(
                out, hide_index=True, use_container_width=True,
                disabled=[c for c in out.columns if c not in ["Reviewer action", "Reviewer comment"]],
                column_config={
                    "Reviewer action": st.column_config.SelectboxColumn(
                        "Reviewer action", options=["Pending", "Accept with comment", "Send back"]
                    ),
                    "Reviewer comment": st.column_config.TextColumn("Reviewer comment"),
                },
                key="wf_guardrail_review_grid",
            )
            w["checked_batch"] = reviewed.to_dict("records")
            st.caption("Retail, bracket, cost and Expo fields are mocked because the supplied extract does not contain ZRPM, ZCPG, Expo or cost data.")
            if st.button("Mark checks complete"):
                st.success(f"Checks complete: {(reviewed['Guardrail']=='Pass').sum()} Pass, {(reviewed['Guardrail']=='Warning').sum()} Warning, {(reviewed['Guardrail']=='Block').sum()} Block. Reviewer decisions saved in this session.")
    elif step == step_labels[4]:
        batch = pd.DataFrame(w.get("checked_batch", []))
        if batch.empty:
            st.warning("Complete Step 4 guardrail checks first.")
        else:
            flags = batch["Guardrail"].isin(["Warning","Block"])
            c1,c2,c3 = st.columns(3)
            c1.metric("Records", f"{len(batch):,}")
            c2.metric("Price impact (sum of line price deltas)", f"{(pd.to_numeric(batch['new_price'],errors='coerce').fillna(0)-pd.to_numeric(batch['as_is_price'],errors='coerce').fillna(0)).sum():,.2f}" if "new_price" in batch else "N/A")
            c3.metric("Flags", f"{int(flags.sum()):,}")
            reviewer = st.text_input("Submitted by", "Pricing Manager")
            comment = st.text_area("Submission / reviewer comments")
            if st.button("Submit batch for approval", type="primary"):
                w["approval_status"] = "Pending approval"
                st.session_state.priceiq_workflow_audit.append({"Event":"Submitted","By":reviewer,"When":pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),"Comment":comment})
                st.success("Batch submitted to the demo approval queue.")
            decision = st.radio("Approver decision", ["Pending","Approve","Reject","Return for changes"], horizontal=True)
            approver = st.text_input("Approver", "Sales Admin Approver")
            approval_comment = st.text_area("Approval comments", key="wf_approval_comment")
            if st.button("Record approval decision"):
                w["approval_status"] = decision
                st.session_state.priceiq_workflow_audit.append({"Event":decision,"By":approver,"When":pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),"Comment":approval_comment})
                st.success(f"Recorded: {decision}")
            st.subheader("Audit trail")
            if st.session_state.priceiq_workflow_audit:
                st.dataframe(pd.DataFrame(st.session_state.priceiq_workflow_audit), hide_index=True, use_container_width=True)
    else:
        st.subheader("Simulated SAP posting confirmation")
        batch = pd.DataFrame(w.get("checked_batch", []))
        if batch.empty:
            st.warning("No approved batch is available.")
        elif w.get("approval_status") != "Approve":
            st.warning("The batch must be approved in Step 5 before simulated posting.")
        else:
            st.warning("Mock only: no SAP API is connected and no SAP records will be created.")
            if st.button("Simulate posting to SAP", type="primary"):
                blocked = batch[batch.get("Guardrail", pd.Series("Pass", index=batch.index)) == "Block"].copy()
                posted = batch[batch.get("Guardrail", pd.Series("Pass", index=batch.index)) != "Block"].copy()
                posted["Posting status"] = "Success"
                posted["New condition record"] = [f"9{10000000+i}" for i in range(len(posted))]
                blocked["Posting status"] = "Failed - guardrail block"
                blocked["New condition record"] = ""
                st.session_state.priceiq_workflow["posted"] = posted.to_dict("records")
                st.session_state.priceiq_workflow["failed"] = blocked.to_dict("records")
                st.success(f"Simulated posting complete. Success: {len(posted):,}; failures: {len(blocked):,}. No live SAP update occurred.")
            posted = pd.DataFrame(w.get("posted", []))
            failed = pd.DataFrame(w.get("failed", []))
            c1, c2, c3 = st.columns(3)
            c1.metric("Records posted (mock)", f"{len(posted):,}")
            c2.metric("Successful", f"{len(posted):,}")
            c3.metric("Failed", f"{len(failed):,}")
            if not posted.empty:
                st.subheader("Successful postings and new condition records")
                st.dataframe(posted, hide_index=True, use_container_width=True)
            if not failed.empty:
                st.subheader("Failed records")
                st.dataframe(failed, hide_index=True, use_container_width=True)

def add_guardrail_badges(source):
    return evaluate_guardrails(source)
