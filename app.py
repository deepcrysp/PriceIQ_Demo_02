"""PriceIQ — Pricing Workbench Streamlit entry point."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from core.data import load_analysis_frame, load_agreements, load_hold_seeds
from core.state import append_audit, build_seeded_holds, initialize_session_state, persist_state
from views.analysis import render_explorer, render_flags, render_opportunities, render_overview, render_waterfall
from views.admin import render_audit_page, render_holds_page, render_settings_page
from views.approvals import render_approvals_page
from views.about import render_about_page
from views.state_tools import render_state_tools
from views.workflow import render_workflow_page
from core.sap import apply_posted_records

st.set_page_config(
    page_title="PriceIQ — Pricing Workbench",
    page_icon="🎨",
    layout="wide",
    initial_sidebar_state="expanded",
)

GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Montserrat:wght@400;500;600;700;800&display=swap');
:root {
  color-scheme: light;
  --piq-bg: #f7f6f3;
  --piq-panel: #ffffff;
  --piq-ink: #171717;
  --piq-sub: #5f5c58;
  --piq-line: #e1ddd7;
  --piq-accent: #e7681f;
  --piq-orange: #f58220;
  --piq-black: #111111;
  --piq-ok: #28734b;
  --piq-warn: #996000;
  --piq-block: #b3261e;
  --piq-ok-bg: #e8f3eb;
  --piq-warn-bg: #fff2dc;
  --piq-block-bg: #fde9e6;
}
html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"],
[data-testid="stAppViewContainer"] button, [data-testid="stSidebar"] button,
[data-testid="stAppViewContainer"] input, [data-testid="stSidebar"] input,
[data-testid="stAppViewContainer"] textarea, [data-testid="stSidebar"] textarea {
  font-family: Montserrat, "Avenir Next", "Segoe UI", sans-serif;
}
.material-symbols-rounded, .material-icons, [data-testid="stIconMaterial"] {
  font-family: "Material Symbols Rounded", "Material Icons" !important;
  font-weight: normal;
  font-style: normal;
  line-height: 1;
  white-space: nowrap;
}
[data-testid="stAppViewContainer"] { background: var(--piq-bg); color: var(--piq-ink); }
[data-testid="stSidebar"] { background: var(--piq-black); color: #f7f4ef; border-right: 1px solid #272522; }
[data-testid="stSidebar"] * { color: #f7f4ef; }
[data-testid="stSidebar"] [data-testid="stImage"] { margin: .35rem 0 .1rem; }
[data-testid="stSidebar"] [data-testid="stRadio"] label[data-checked="true"] p { color: var(--piq-orange); font-weight: 700; }
[data-testid="stSidebar"] [data-testid="stSelectbox"] label { color: #c9c4bd; }
[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] > div { background:#f7f6f3 !important; border-color:#d5d0c9 !important; }
[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] * { color:#171717 !important; fill:#171717 !important; }
[data-testid="stSidebar"] [data-baseweb="popover"] li,
[data-testid="stSidebar"] [data-baseweb="popover"] li * { color:#171717 !important; }
[data-testid="stSidebar"] [data-testid="stCaption"] { color: #b9b2a9; }
[data-testid="stSidebar"] [data-testid="stExpander"],
[data-testid="stSidebar"] [data-testid="stExpander"] details,
[data-testid="stSidebar"] [data-testid="stExpander"] summary { background:#1c1b19 !important; border-color:#49443e; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary,
[data-testid="stSidebar"] [data-testid="stExpander"] summary * { color:#f7f4ef !important; }
[data-testid="stSidebar"] [data-testid="stExpander"] button:not([kind="primary"]) { background:#f7f6f3 !important; color:#171717 !important; border-color:#d5d0c9 !important; }
[data-testid="stSidebar"] [data-testid="stExpander"] button:not([kind="primary"]) * { color:#171717 !important; }
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stFileUploader"] { color:#f7f4ef; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stAppViewContainer"] > .main::before { content:""; display:block; height:4px; background:var(--piq-orange); }
[data-testid="stMainBlockContainer"] { padding-top: 1.7rem; }
h1, h2, h3 { letter-spacing: -.025em; }
h1 { font-weight: 700 !important; }
#MainMenu, footer, [data-testid="stDeployButton"] { visibility: hidden; }
div[data-testid="stMetric"] { background: var(--piq-panel); padding: 14px 16px; border:1px solid var(--piq-line); border-top:3px solid var(--piq-orange); border-radius: 8px; box-shadow:0 2px 8px #1d17100a; }
div[data-testid="stMetricValue"] { font-weight: 700; font-variant-numeric: tabular-nums; }
div[data-testid="stButton"] button[kind="primary"] { background:var(--piq-accent); border-color:var(--piq-accent); color:#fff; font-weight:700; }
div[data-testid="stButton"] button[kind="primary"]:hover { background:#cc5719; border-color:#cc5719; color:#fff; }
[data-testid="stRadio"] [aria-checked="true"] > div:first-child { background-color:var(--piq-accent); border-color:var(--piq-accent); }
[data-testid="stCheckbox"] [aria-checked="true"] > div:first-child { background-color:var(--piq-accent); border-color:var(--piq-accent); }
div[data-testid="stDataFrame"] { border: 1px solid var(--piq-line); border-radius: 8px; background:#fff; }
div[data-testid="stExpander"] { border-color:var(--piq-line); border-radius:8px; background:var(--piq-panel); }
.piq-asof { color: var(--piq-sub); font-size: .84rem; text-align: right; }
.piq-chip { display:inline-block; border-radius:10px; padding:2px 9px; font-size:.76rem; font-weight:600; }
.piq-chip.synthetic { background:var(--piq-warn-bg); color:var(--piq-warn); }
</style>
"""

st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

PAGES = [
    "Executive overview",
    "Price change workflow",
    "Approvals",
    "Holds",
    "Agreement explorer",
    "Guardrail flags",
    "Opportunity finder",
    "Price waterfall",
    "Audit trail",
    "Guardrail settings",
    "Data & assumptions",
]


def main() -> None:
    """Render the shared navigation and route to the delivered page views."""
    try:
        agreements = load_agreements()
        as_of = str(agreements.attrs["asof"])
        hold_seeds = load_hold_seeds()
        seeded_holds = build_seeded_holds(hold_seeds, as_of)
        state = initialize_session_state(st.session_state, seeded_holds)
    except (FileNotFoundError, ValueError, OSError) as exc:
        st.error(f"PriceIQ could not load its data or saved state: {exc}")
        return

    with st.sidebar:
        logo_path = Path(__file__).resolve().parent / "assets" / "DE_logo.webp"
        st.image(str(logo_path), width=205)
        st.markdown("### **PriceIQ**")
        st.caption("PRICING WORKBENCH · DISTRICT 33")
        st.divider()
        page = st.radio("Navigation", PAGES, key="navigation", label_visibility="collapsed")
        role = st.selectbox("Signed in as", ["Sales Admin", "Pricing Manager"], key="signed_in_role")
        if role != state["role"]:
            previous_role = state["role"]
            state["role"] = role
            append_audit(state, role, "Role switched", f"{previous_role} → {role}")
            persist_state(state)
        state = render_state_tools(state, role, seeded_holds)
        st.caption("Illustrative pricing fields are synthetic demo data.")

    st.title(page)
    state = st.session_state.get("piq_state", state)
    st.markdown(f'<div class="piq-asof">Data as of {as_of} · Signed in as {role}</div>', unsafe_allow_html=True)
    current_settings = state["settings"]
    frame = load_analysis_frame(current_settings, as_of, state.get("posts", []))
    agreements = apply_posted_records(agreements, state.get("posts", []))

    if page == "Executive overview":
        batches = state.get("batches", [])
        pending = sum(batch.get("status") == "Submitted" for batch in batches)
        ready = sum(batch.get("status") == "Approved" for batch in batches)
        active_holds = sum(hold.get("status") == "Active" and hold.get("end", "") >= as_of for hold in state["holds"])
        render_overview(frame, active_holds, pending, ready)
    elif page == "Price change workflow":
        render_workflow_page(state, role, frame, as_of)
    elif page == "Approvals":
        render_approvals_page(state, role, agreements)
    elif page == "Holds":
        render_holds_page(state, role, frame, as_of)
    elif page == "Agreement explorer":
        render_explorer(frame)
    elif page == "Guardrail flags":
        render_flags(frame)
    elif page == "Opportunity finder":
        render_opportunities(frame, float(current_settings.get("oppGap", 15.0)))
    elif page == "Price waterfall":
        render_waterfall(
            frame,
            float(current_settings.get("minMargin", 25.0)),
            float(current_settings.get("maxStack", 50.0)),
            bool(current_settings.get("allowZPRA", True)),
            bool(current_settings.get("allowZPRP", False)),
        )
    elif page == "Guardrail settings":
        render_settings_page(state, role, frame)
    elif page == "Audit trail":
        render_audit_page(state)
    elif page == "Data & assumptions":
        render_about_page(frame, state)
    else:
        st.error("This navigation item does not have a page renderer.")


if __name__ == "__main__":
    main()
