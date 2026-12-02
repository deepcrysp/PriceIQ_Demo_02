"""PriceIQ Sales Admin workflow and shared guardrail settings.

Demo workflow only: approvals and SAP posting are simulated. No SAP API is called.
"""
from datetime import date, datetime
import pandas as pd
import streamlit as st

DEFAULT_RULES = {
    "minimum_margin_pct": 50.0,
    "maximum_discount_pct": 20.0,
    "peer_variance_pct": 50.0,
    "size_ratio_min": 4.0,
    "size_ratio_max": 5.5,
    "max_combined_discount_pct": 25.0,
    "allow_zpra": True,
    "allow_zprp": True,
    "allow_expo": True,
}

def init_state():
    st.session_state.setdefault("priceiq_guardrails", DEFAULT_RULES.copy())
    st.session_state.setdefault("priceiq_guardrail_audit", [])
    st.session_state.setdefault("priceiq_batch", None)
    st.session_state.setdefault("priceiq_batch_audit", [])
    st.session_state.setdefault("priceiq_role", "Sales Admin user")
    st.session_state.setdefault("priceiq_reviewer_comments", {})

def _num(row, key, default):
    try:
        value = float(row.get(key, default))
        return value if pd.notna(value) else float(default)
    except Exception:
        return float(default)

def enrich_demo_pricing(df):
    """Add clearly-labelled, deterministic mock fields where source extracts lack them."""
    out = df.copy()
    if "retail_price" not in out:
        out["retail_price"] = out["agreement_value"].fillna(0) * 1.25
    else:
        out["retail_price"] = pd.to_numeric(out["retail_price"], errors="coerce")
    if "bracket_price" not in out:
        out["bracket_price"] = out["retail_price"] * 0.90
    else:
        out["bracket_price"] = pd.to_numeric(out["bracket_price"], errors="coerce")
    if "expo_price" not in out:
        out["expo_price"] = out["agreement_value"].fillna(0) * 0.97
    else:
        out["expo_price"] = pd.to_numeric(out["expo_price"], errors="coerce")
    if "product_cost" not in out:
        out["product_cost"] = out["agreement_value"].fillna(0) * 0.40
    else:
        out["product_cost"] = pd.to_numeric(out["product_cost"], errors="coerce")
    if "secondary_discount_pct" not in out:
        out["secondary_discount_pct"] = 2.0
    else:
        out["secondary_discount_pct"] = pd.to_numeric(out["secondary_discount_pct"], errors="coerce").fillna(0)
    out["pricing_values_source"] = "MOCK — illustrative only"
    if {"region", "material", "unit", "agreement_value"}.issubset(out.columns):
        out["peer_median"] = out.groupby(["region", "material", "unit"])["agreement_value"].transform("median")
    out["size_ratio_warning"] = False
    if {"customer", "material", "unit", "agreement_value"}.issubset(out.columns):
        out["_size_family"] = out["material"].astype(str).str.replace(r"_(FIVES|ONES)$", "", regex=True)
        out["_size_type"] = out["unit"].astype(str).str.upper()
        for _, group in out.groupby(["customer", "_size_family"], dropna=False):
            five = group[group["_size_type"].str.contains("5GL|FIVE", regex=True)]
            one = group[group["_size_type"].str.contains("1GL|ONE", regex=True)]
            if not five.empty and not one.empty:
                ratio = float(five["agreement_value"].median() / max(one["agreement_value"].median(), 0.0001))
                if ratio < st.session_state["priceiq_guardrails"]["size_ratio_min"] or ratio > st.session_state["priceiq_guardrails"]["size_ratio_max"]:
                    out.loc[group.index, "size_ratio_warning"] = True
        out.drop(columns=["_size_family", "_size_type"], inplace=True)
    return out

def evaluate_line(row, rules=None):
    rules = rules or st.session_state.get("priceiq_guardrails", DEFAULT_RULES)
    price = _num(row, "new_price", _num(row, "agreement_value", 0))
    retail = _num(row, "retail_price", price * 1.25)
    bracket = _num(row, "bracket_price", retail * .90)
    expo = _num(row, "expo_price", price * .97)
    cost = _num(row, "product_cost", price * .48)
    reasons, level = [], "Pass"
    floor = cost / max(1 - rules["minimum_margin_pct"] / 100, .001)
    if price < floor:
        level = "Block"; reasons.append(f"Below margin floor ({floor:,.2f})")
    discount = ((retail-price)/retail*100) if retail > 0 else 0
    if price > retail:
        if level != "Block": level = "Warning"
        reasons.append("Above retail price; should not win at POS")
    if price > bracket:
        if level != "Block": level = "Warning"
        reasons.append("Above customer bracket; agreement should not win at register")
    if discount > rules["maximum_discount_pct"]:
        if level != "Block": level = "Warning"
        reasons.append(f"Discount {discount:.1f}% exceeds {rules['maximum_discount_pct']:.1f}% limit")
    peer = _num(row, "peer_median", price)
    if peer > 0 and abs(price-peer)/peer*100 > rules["peer_variance_pct"]:
        if level != "Block": level = "Warning"
        reasons.append("Outside regional peer variance threshold")
    expo_allowed = rules.get("allow_expo", True)
    stack_candidates = [bracket, price]
    if expo_allowed: stack_candidates.append(expo)
    lowest = min(stack_candidates)
    secondary = _num(row, "secondary_discount_pct", 0)
    if not rules.get("allow_zpra", True) and secondary:
        secondary = 0
    if not rules.get("allow_zprp", True) and secondary:
        secondary = 0
    net = lowest * (1-secondary/100)
    combined_discount = ((retail-net)/retail*100) if retail > 0 else 0
    if combined_discount > rules["max_combined_discount_pct"]:
        if level != "Block": level = "Warning"
        reasons.append("Stacked discount exceeds combined discount limit")
    if net < floor:
        level = "Block"; reasons.append("Stacked net price falls below margin floor")
    if bool(row.get("size_ratio_warning", False)):
        if level == "Pass": level = "Warning"
        reasons.append("5GL/1GL pack-size ratio is outside the configured range")
    return {"status": level, "reason": "; ".join(dict.fromkeys(reasons)) or "Within configured demo guardrails",
            "retail_price": retail, "bracket_price": bracket, "expo_price": expo,
            "stacked_net_price": net, "product_cost": cost, "margin_pct": ((net-cost)/net*100 if net else 0),
            "margin_floor": floor, "discount_pct": discount}

def render_guardrail_settings():
    init_state()
    st.header("Guardrail Settings")
    st.caption("Shared demo rules used by pricing workflow checks. Defaults are placeholders pending Sales Admin confirmation.")
    role = st.selectbox("Demo user role", ["Pricing Manager", "Sales Admin user"], key="priceiq_role")
    can_edit = role == "Pricing Manager"
    if not can_edit:
        st.info("Read-only view: switch to Pricing Manager to demonstrate authorized rule maintenance. Production access must use enterprise identity and RBAC.")
    rules = st.session_state["priceiq_guardrails"]
    st.markdown("### Active pricing policy")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Minimum margin", f"{rules['minimum_margin_pct']:.1f}%")
    k2.metric("Max discount", f"{rules['maximum_discount_pct']:.1f}%")
    k3.metric("Stacked discount cap", f"{rules['max_combined_discount_pct']:.1f}%")
    k4.metric("Rule changes this session", len(st.session_state["priceiq_guardrail_audit"]))
    st.info("These controls are shared with Agreement Explorer, anomaly review and the Price Change Workflow. Update a rule here, then re-run the relevant validation.")
    with st.form("guardrail_settings_form"):
        c1,c2,c3 = st.columns(3)
        with c1:
            margin = st.number_input("Minimum margin (%)", 0.0, 95.0, float(rules["minimum_margin_pct"]), 1.0, disabled=not can_edit)
            discount = st.number_input("Maximum discount vs retail (%)", 0.0, 90.0, float(rules["maximum_discount_pct"]), 1.0, disabled=not can_edit)
            combined = st.number_input("Maximum combined stacked discount (%)", 0.0, 95.0, float(rules["max_combined_discount_pct"]), 1.0, disabled=not can_edit)
        with c2:
            peer = st.number_input("Peer variance threshold (%)", 0.0, 200.0, float(rules["peer_variance_pct"]), 5.0, disabled=not can_edit)
            ratio_min = st.number_input("5GL / 1GL minimum ratio", 1.0, 10.0, float(rules["size_ratio_min"]), .1, disabled=not can_edit)
            ratio_max = st.number_input("5GL / 1GL maximum ratio", 1.0, 15.0, float(rules["size_ratio_max"]), .1, disabled=not can_edit)
        with c3:
            allow_expo = st.checkbox("Allow Expo in price stacking", bool(rules["allow_expo"]), disabled=not can_edit)
            allow_zpra = st.checkbox("Allow ZPRA secondary discount", bool(rules["allow_zpra"]), disabled=not can_edit)
            allow_zprp = st.checkbox("Allow ZPRP secondary discount", bool(rules["allow_zprp"]), disabled=not can_edit)
        submitted = st.form_submit_button("Save global guardrails", type="primary", disabled=not can_edit)
    if submitted:
        new = {"minimum_margin_pct":margin,"maximum_discount_pct":discount,"max_combined_discount_pct":combined,
               "peer_variance_pct":peer,"size_ratio_min":ratio_min,"size_ratio_max":ratio_max,
               "allow_expo":allow_expo,"allow_zpra":allow_zpra,"allow_zprp":allow_zprp}
        old = rules.copy()
        st.session_state["priceiq_guardrails"] = new
        st.session_state["priceiq_guardrail_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"who":role,"old":old,"new":new})
        st.success("Global guardrails updated for this demo session. Revisit the workflow to re-run checks.")
    st.subheader("Global rule behavior")
    st.dataframe(pd.DataFrame([
        ["Minimum margin","Agreement / stacked net price vs product cost","Block"],
        ["Maximum discount","Agreement price vs retail (ZRPM)","Warning"],
        ["Above retail","Agreement price vs retail (ZRPM)","Warning"],
        ["Above bracket","Agreement price vs customer bracket (ZCPG)","Warning"],
        ["Stacking","Lowest of bracket, agreement and enabled Expo, less enabled secondary discounts","Block if floor / combined cap breached"],
        ["Peer variance","Same material and unit within region","Warning"],
        ["Size consistency","5GL vs 1GL same customer/product","Warning"],
    ],columns=["Rule","Check","Outcome"]),hide_index=True,use_container_width=True)
    st.caption("Retail, bracket, Expo, secondary discount and cost values are visibly marked as mock where source extracts do not supply them.")
    st.subheader("Guardrail change audit")
    audit = st.session_state["priceiq_guardrail_audit"]
    if audit:
        st.dataframe(pd.DataFrame([{"When":a["when"],"Who":a["who"],"Changed fields":", ".join(k for k in a["new"] if a["old"].get(k)!=a["new"].get(k))} for a in audit]),hide_index=True,use_container_width=True)
        with st.expander("View old/new values"):
            for a in audit: st.json(a)
    else:
        st.info("No rule changes recorded in this session.")

def _workflow_source(df):
    data = enrich_demo_pricing(df)
    if {"region", "material", "unit", "agreement_value"}.issubset(data.columns):
        data["peer_median"] = data.groupby(["region", "material", "unit"])["agreement_value"].transform("median")
    if "sales_rep" not in data: data["sales_rep"] = data.get("employee_no", "Unassigned")
    if "sales_rep" in data: data["sales_rep"] = data["sales_rep"].fillna("Unassigned").astype(str)
    if "hold_requested_by" not in data: data["hold_requested_by"] = ""
    return data

def render_price_change_workflow(df):
    init_state()
    st.header("Sales Admin | Price Change Workbench")
    st.caption("A guided six-step process for agreement selection, bulk price changes, guardrail review, approval and simulated SAP posting.")
    st.warning("Demonstration environment: approval and SAP posting are simulated. Confirm commercial assumptions and source fields before using real pricing data.")
    st.markdown("**Workflow:** 1. Identify agreements  →  2. Choose action  →  3. Bulk increase  →  4. Guardrail check  →  5. Approval  →  6. SAP posting")
    data = _workflow_source(df)
    today = pd.Timestamp.today().normalize()
    data["valid_to"] = pd.to_datetime(data["valid_to"], errors="coerce")
    data["days_to_expiry"] = (data["valid_to"] - today).dt.days
    c1,c2,c3 = st.columns(3)
    c1.metric("Expires in 0–30 days", int(data["days_to_expiry"].between(0,30).sum()))
    c2.metric("Expires in 31–60 days", int(data["days_to_expiry"].between(31,60).sum()))
    c3.metric("Expires in 61–90 days", int(data["days_to_expiry"].between(61,90).sum()))
    step = st.radio("Workflow step", ["1. Identify agreements","2. Choose action","3. Bulk price increase","4. Guardrail check","5. Approval","6. SAP posting"], horizontal=True, key="priceiq_workflow_step")
    if step.startswith("1."):
        bucket = st.selectbox("Expiry outlook", ["Next 30 days","31–60 days","61–90 days","All agreements"])
        ranges = {"Next 30 days":(0,30),"31–60 days":(31,60),"61–90 days":(61,90)}
        view = data if bucket=="All agreements" else data[data["days_to_expiry"].between(*ranges[bucket])]
        a,b,c,d = st.columns(4)
        with a: cust = st.text_input("Customer contains", key="wf_customer")
        with b: mat = st.text_input("Material contains", key="wf_material")
        with c:
            regions = sorted(view["region"].astype(str).unique())
            reg = st.selectbox("Region", ["All"]+regions)
        with d:
            reps = sorted(view["sales_rep"].astype(str).unique())
            rep = st.selectbox("Sales rep", ["All"]+reps)
        district = st.selectbox("District", ["All"] + sorted(view["district"].astype(str).unique().tolist()))
        if district != "All": view=view[view["district"].astype(str)==district]
        if cust: view=view[view["customer"].astype(str).str.contains(cust,case=False,na=False)]
        if mat: view=view[view["material"].astype(str).str.contains(mat,case=False,na=False)]
        if reg!="All": view=view[view["region"].astype(str)==reg]
        if rep!="All": view=view[view["sales_rep"].astype(str)==rep]
        view=view.sort_values("valid_to").head(300).copy()
        if view.empty: st.warning("No agreements match this selection. Try All agreements or another expiry bucket.")
        else:
            view.insert(0,"Select",False)
            selection_columns = ["Select","customer","material","unit","agreement_value","valid_from","valid_to","region","district","sales_rep","agreement_id","retail_price","bracket_price","expo_price","product_cost","secondary_discount_pct","peer_median","size_ratio_warning"]
            selection_columns = [c for c in selection_columns if c in view.columns]
            edited=st.data_editor(view[selection_columns],hide_index=True,use_container_width=True,disabled=[c for c in selection_columns if c!="Select"],key="wf_select_grid")
            selected=edited[edited["Select"]]
            if st.button("Use selected agreements",type="primary",disabled=selected.empty):
                batch=selected.drop(columns=["Select"]).copy()
                batch["new_price"]=batch["agreement_value"]
                batch["hold_requested_by"]=""
                batch["status"]="Pending"
                batch["reason"]=""
                st.session_state["priceiq_batch"]=batch
                st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":"Selected records","count":len(batch)})
                st.success(f"{len(batch)} agreements added to the working batch. Continue to Step 2.")
    elif step.startswith("2."):
        batch=st.session_state.get("priceiq_batch")
        if batch is None or batch.empty: st.warning("Select agreements in Step 1 first.")
        else:
            st.dataframe(batch,hide_index=True,use_container_width=True)
            action=st.radio("Choose action",["Extend validity","Update price"],horizontal=True)
            if action=="Extend validity":
                new_date=st.date_input("New Valid To date",value=date.today())
                if st.button("Apply extension to selected batch",type="primary"):
                    batch["valid_to"]=pd.Timestamp(new_date)
                    st.session_state["priceiq_batch"]=batch
                    st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":"Extended validity","count":len(batch),"new_date":str(new_date)})
                    st.success("New validity date applied to the batch.")
            else:
                edited=st.data_editor(batch[["customer","material","agreement_value","new_price","valid_from","valid_to"]],hide_index=True,use_container_width=True,disabled=["customer","material","agreement_value","valid_from","valid_to"],key="wf_update_price")
                if st.button("Save edited prices",type="primary"):
                    batch["new_price"]=edited["new_price"].values
                    st.session_state["priceiq_batch"]=batch
                    st.success("Price edits saved.")
    elif step.startswith("3."):
        batch=st.session_state.get("priceiq_batch")
        if batch is None or batch.empty: st.warning("Select agreements in Step 1 first.")
        else:
            materials=sorted(batch["material"].astype(str).unique())
            sku=st.multiselect("Select SKUs for bulk increase",materials,default=materials)
            pct=st.number_input("Bulk price increase (%)",0.0,100.0,3.0,.5)
            effective=st.date_input("New effective date",value=date.today())
            st.caption("Hold exclusions are demo inputs. Confirm with Sales Admin before using any real price action.")
            holds=st.text_input("Hold keys and requester (comma-separated)",help="Example: CUST123|MAT456|Jane Smith, CUST777|MAT888|DSM")
            hold_map={}
            for item in holds.split(","):
                parts=[p.strip() for p in item.split("|")]
                if len(parts)>=2:
                    hold_map[f"{parts[0]}|{parts[1]}"] = parts[2] if len(parts)>=3 and parts[2] else "Sales rep / DSM (demo)"
            batch["hold_requested_by"] = batch.apply(lambda r: hold_map.get(f"{r['customer']}|{r['material']}", ""),axis=1)
            apply_mask=batch["material"].astype(str).isin(sku)&batch["hold_requested_by"].eq("")
            batch.loc[apply_mask,"new_price"]=batch.loc[apply_mask,"agreement_value"]*(1+pct/100)
            batch.loc[apply_mask,"valid_from"]=pd.Timestamp(effective)
            batch["status"]=batch["hold_requested_by"].apply(lambda x:"Excluded — Hold requested" if x else "Ready")
            st.session_state["priceiq_batch"]=batch
            st.metric("Lines selected for increase",int(apply_mask.sum()))
            st.metric("Lines excluded by hold",int((~apply_mask).sum()))
            st.dataframe(batch[["customer","material","agreement_value","new_price","valid_from","valid_to","status","hold_requested_by"]],hide_index=True,use_container_width=True)
            if st.button("Save bulk price preview",type="primary"):
                st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":f"Bulk increase {pct:.2f}%","effective_date":str(effective),"count":int(apply_mask.sum()),"excluded":int((~apply_mask).sum())})
                st.success("Bulk price preview saved. Continue to Step 4.")
    elif step.startswith("4."):
        batch=st.session_state.get("priceiq_batch")
        if batch is None or batch.empty: st.warning("Select agreements in Step 1 first.")
        else:
            rules=st.session_state["priceiq_guardrails"]
            rows=[]
            for _,r in batch.iterrows():
                if str(r.get("hold_requested_by","")):
                    result={"status":"Excluded","reason":"Hold requested"}
                    rows.append({**r.to_dict(),**result}); continue
                result=evaluate_line(r,rules)
                rows.append({**r.to_dict(),**result})
            checked=pd.DataFrame(rows)
            st.session_state["priceiq_batch"]=checked
            counts=checked["status"].value_counts().to_dict()
            a,b,c=st.columns(3)
            a.metric("Pass",counts.get("Pass",0)); b.metric("Warning",counts.get("Warning",0)); c.metric("Block",counts.get("Block",0))
            st.dataframe(checked[["customer","material","agreement_value","new_price","retail_price","bracket_price","stacked_net_price","margin_pct","status","reason"]],hide_index=True,use_container_width=True)
            with st.expander("Review a flagged line"):
                flagged=checked[checked["status"].isin(["Warning","Block"])]
                if not flagged.empty:
                    idx=st.selectbox("Flagged record",flagged.index.tolist(),format_func=lambda i:f"{checked.loc[i,'customer']} / {checked.loc[i,'material']}")
                    comment=st.text_area("Reviewer comment",key=f"wf_comment_{idx}")
                    review_action = st.radio("Review decision", ["Accept warning with comment", "Return line for correction"], horizontal=True, key=f"wf_review_action_{idx}")
                    if st.button("Record review decision"):
                        st.session_state["priceiq_reviewer_comments"][str(idx)]=comment
                        if review_action.startswith("Accept") and checked.loc[idx, "status"] == "Warning":
                            checked.loc[idx, "status"] = "Warning accepted"
                            st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":"Accepted warning","line":str(idx),"comment":comment})
                        elif review_action.startswith("Return"):
                            checked.loc[idx, "status"] = "Returned"
                            checked.loc[idx, "reason"] = str(checked.loc[idx, "reason"]) + " | Returned for correction"
                            st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":"Returned line","line":str(idx),"comment":comment})
                        else:
                            st.warning("Hard blocks cannot be accepted. Return the line or correct the price.")
                        st.session_state["priceiq_batch"] = checked
                        st.success("Review decision recorded.")
                else: st.success("No flags to review.")
    elif step.startswith("5."):
        batch=st.session_state.get("priceiq_batch")
        if batch is None or batch.empty: st.warning("No batch selected.")
        else:
            if "status" not in batch: batch["status"]="Pending"
            price_delta=(pd.to_numeric(batch["new_price"],errors="coerce")-pd.to_numeric(batch["agreement_value"],errors="coerce")).fillna(0)
            a,b,c=st.columns(3); a.metric("Records",len(batch)); b.metric("Total price impact",f"{price_delta.sum():,.2f}"); c.metric("Flags",int(batch["status"].isin(["Warning","Block"]).sum()))
            st.dataframe(batch[["customer","material","agreement_value","new_price","status"]],hide_index=True,use_container_width=True)
            approver = st.selectbox("Approver", ["Adriane Neal", "Pricing Director (demo)"])
            comment=st.text_area("Submission / approver comments")
            c1,c2,c3=st.columns(3)
            if c1.button("Submit batch for approval",type="primary"):
                if batch.get("status",pd.Series(dtype=str)).isin(["Block","Warning","Returned","Excluded — Hold requested"]).any():
                    st.error("Resolve or review all warnings and remove blocked, returned or held lines before submitting.")
                else:
                    st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":"Submitted for approval","who":st.session_state["priceiq_role"],"comment":comment})
                    st.session_state["priceiq_batch_state"]="Submitted"
                    st.success("Batch submitted in the demo workflow.")
            if c2.button("Approve batch"):
                if batch.get("status",pd.Series(dtype=str)).isin(["Block","Warning","Returned","Excluded — Hold requested"]).any(): st.error("Resolve or explicitly accept every warning, and remove blocked, returned or held lines before approval.")
                else:
                    st.session_state["priceiq_batch_state"]="Approved"
                    st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":"Approved","who":approver,"comment":comment})
                    st.success("Batch approved in the demo workflow.")
            if c3.button("Reject / return batch"):
                st.session_state["priceiq_batch_state"]="Returned"
                st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":"Returned","who":st.session_state["priceiq_role"],"comment":comment})
                st.warning("Batch returned in the demo workflow.")
            st.info(f"Batch state: {st.session_state.get('priceiq_batch_state','Draft')}")
            st.subheader("Audit trail")
            st.dataframe(pd.DataFrame(st.session_state["priceiq_batch_audit"]),hide_index=True,use_container_width=True)
    elif step.startswith("6."):
        batch=st.session_state.get("priceiq_batch")
        if batch is None or batch.empty: st.warning("No batch available.")
        else:
            state=st.session_state.get("priceiq_batch_state","Draft")
            st.warning("This is a posting simulation only. No SAP endpoint is configured or called.")
            if state!="Approved": st.info("Approve the batch in Step 5 before simulating posting.")
            elif st.button("Simulate SAP posting",type="primary"):
                posted=batch.copy()
                posted["simulated_condition_record"]=["SIM-"+str(i+1).zfill(8) for i in range(len(posted))]
                st.session_state["priceiq_batch_state"]="Posted (simulated)"
                st.session_state["priceiq_posted"]=posted
                st.session_state["priceiq_batch_audit"].append({"when":datetime.now().isoformat(timespec="seconds"),"action":"Simulated SAP posting","records":len(posted)})
            posted=st.session_state.get("priceiq_posted")
            if posted is not None:
                st.success(f"Simulated posting complete: {len(posted)} records.")
                st.dataframe(posted[["customer","material","new_price","simulated_condition_record"]],hide_index=True,use_container_width=True)
    st.divider()
    st.subheader("Workflow audit trail")
    if st.session_state["priceiq_batch_audit"]:
        st.dataframe(pd.DataFrame(st.session_state["priceiq_batch_audit"]),hide_index=True,use_container_width=True)
