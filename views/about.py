"""Data provenance, demo assumptions, and deployment limitations."""

from __future__ import annotations

from typing import Any

import streamlit as st


def render_about_page(frame, state: dict[str, Any]) -> None:
    """Explain what the workbench data and integrations represent."""
    st.markdown("The bundled District 33 snapshot powers the analysis and workflow. Synthetic pricing fields and local mock integrations make the demo usable without SAP or an external database.")
    real, demo = st.columns(2)
    with real:
        st.subheader("Source agreement data")
        st.write(f"- **{len(frame):,}** agreement rows, including simulated condition records created by the mock posting flow.")
        st.write(f"- **{frame['material'].nunique():,}** materials, **{frame['unit'].nunique():,}** sizes, and **{frame['rep'].nunique():,}** sales representatives.")
        st.write(f"- Snapshot date: **{frame.attrs.get('asof', '2026-12-01')}**.")
        st.write("- Account and representative labels are masked in the supplied demo data.")
        st.caption("Bundled input: data/agreements.parquet, converted from the supplied parallel-array JSON.")
    with demo:
        st.subheader("Illustrative fields and behavior")
        st.write("- Retail price, customer bracket, product cost, Expo prices, and secondary discounts are synthetic demo values.")
        st.write(f"- **{sum(bool(hold.get('seeded')) for hold in state.get('holds', [])):,}** seeded holds give the workflow examples to skip.")
        st.write("- Manager actions use a role selector for demonstration; it is not sign-on or production authorization.")
        st.write("- SAP posting is simulated locally. It creates demo condition records and does not contact SAP.")
    st.subheader("State and deployment")
    st.write("Local runs mirror app state to data/state.db. Streamlit Community Cloud does not guarantee persistence of local files; a restart or redeploy can remove that state. Use the sidebar’s **Export state** download before a restart and **Import state** afterward. The bundled agreements and seed data are read-only inputs.")
    st.info("Production would need authenticated roles, durable shared storage, and an approved SAP integration before real price changes could be posted.")
