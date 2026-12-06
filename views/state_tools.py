"""Sidebar backup, import, and demo reset controls."""

from __future__ import annotations

from typing import Any

import streamlit as st

from core.state import export_state_json, import_state_json, persist_state, reset_demo_state


def render_state_tools(state: dict[str, Any], actor: str, seeded_holds: list[dict[str, Any]]) -> dict[str, Any]:
    """Render state backup controls and apply validated imports/resets."""
    with st.expander("State backup and reset"):
        if not st.session_state.get("reset_confirmation"):
            st.session_state.pop("confirm_reset_demo", None)
        st.caption("Streamlit Cloud storage is temporary. Download a JSON backup to keep your demo state.")
        st.download_button(
            "Export state",
            data=export_state_json(state).encode("utf-8"),
            file_name="priceiq-state.json",
            mime="application/json",
            key="export_state_json",
            width="stretch",
        )
        uploaded = st.file_uploader("Import state backup", type=["json"], key="import_state_file")
        if st.button("Import selected backup", disabled=uploaded is None, key="import_state_button"):
            try:
                new_state = import_state_json(uploaded.getvalue(), actor, current_state=state)
                persist_state(new_state)
                st.session_state["piq_state"] = new_state
                st.session_state["signed_in_role"] = new_state["role"]
                st.session_state["reset_confirmation"] = False
                st.success("State imported and recorded in the audit log.")
                st.rerun()
            except (ValueError, TypeError, PermissionError) as exc:
                st.error(str(exc))

        can_reset = actor == "Pricing Manager"
        if not can_reset:
            st.caption("Only a Pricing Manager can reset the complete demo state.")
        if st.button("Reset demo", key="open_reset_demo", disabled=not can_reset):
            st.session_state["reset_confirmation"] = True
            st.session_state["confirm_reset_demo"] = False
        if st.session_state.get("reset_confirmation"):
            st.warning("Reset settings, holds, batches, approvals, and posts to the demo defaults? The audit log will be retained and record the reset.")
            confirm = st.checkbox("I understand this replaces the current demo state", key="confirm_reset_demo")
            yes, no = st.columns(2)
            if yes.button("Confirm reset", disabled=(not confirm or not can_reset), key="confirm_reset_button"):
                new_state = reset_demo_state(seeded_holds, actor, current_state=state)
                st.session_state["piq_state"] = new_state
                st.session_state["signed_in_role"] = new_state["role"]
                st.session_state["reset_confirmation"] = False
                st.rerun()
            if no.button("Cancel", key="cancel_reset_button"):
                st.session_state["reset_confirmation"] = False
                st.session_state["confirm_reset_demo"] = False
                st.rerun()
    return st.session_state.get("piq_state", state)
