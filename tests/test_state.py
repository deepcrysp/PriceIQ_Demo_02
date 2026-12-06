"""Tests for PriceIQ persistence, JSON backups, holds, and audit controls."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from core.state import (
    build_seeded_holds,
    create_hold,
    default_state,
    export_state_json,
    extend_hold,
    held_agreement_count,
    hold_applies,
    import_state_json,
    initialize_session_state,
    load_persisted_state,
    persist_state,
    release_hold,
    reset_demo_state,
    update_guardrail_settings,
)


class StateTests(unittest.TestCase):
    def test_seeded_hold_rows_are_decoded_with_deterministic_ids(self) -> None:
        seeds = pd.DataFrame([{
            "requester_type": "DSM", "account": "Account 0001", "material": "EVER10-0_FIVES", "rep": "Sales Rep 1",
        }])
        holds = build_seeded_holds(seeds, "2026-12-01")
        self.assertEqual(holds[0]["id"], "H-0001")
        self.assertEqual(holds[0]["scope"], "agreement")
        self.assertEqual(holds[0]["requester_type"], "District Manager")
        self.assertEqual(holds[0]["product_line"], "EVER")

    def test_sqlite_state_round_trip(self) -> None:
        state = default_state([])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.db"
            persist_state(state, path)
            self.assertEqual(load_persisted_state(path), state)

    def test_session_initializes_once_from_seeded_state_and_sqlite(self) -> None:
        seeded = [{
            "id": "H-0001", "scope": "agreement", "account": "A", "material": "X_ONES",
            "product_line": "X", "status": "Active", "end": "2027-03-31",
        }]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.db"
            session: dict[str, object] = {}
            state = initialize_session_state(session, seeded, db_path=path)
            self.assertEqual(state["role"], "Sales Admin")
            self.assertEqual(len(state["holds"]), 1)
            session["piq_state"]["holds"].append({
                "id": "H-0002", "scope": "agreement", "account": "B", "material": "Y_ONES",
                "product_line": "Y", "status": "Active", "end": "2027-03-31",
            })
            again = initialize_session_state(session, [], db_path=path)
            self.assertEqual(len(again["holds"]), 2)
            loaded = load_persisted_state(path)
            self.assertEqual(len(loaded["holds"]), 1)  # in-session mutations need an explicit save

    def test_json_backup_round_trip_and_audit_append(self) -> None:
        state = default_state([])
        state["audit"].append({"ts": "2026-12-01T00:00:00+00:00", "who": "Pricing Manager", "action": "Before", "detail": "event"})
        imported = import_state_json(export_state_json(state), "Pricing Manager", current_state=state)
        self.assertEqual(len(imported["audit"]), 2)
        self.assertEqual(imported["audit"][-1]["action"], "State imported")

    def test_sales_admin_import_cannot_change_settings_or_release_holds(self) -> None:
        state = default_state([{
            "id": "H-0001", "scope": "agreement", "account": "A", "material": "X_ONES",
            "product_line": "X", "status": "Active", "end": "2027-03-31",
        }])
        changed_settings = deepcopy(state)
        changed_settings["settings"]["maxDisc"] = 30
        with self.assertRaises(PermissionError):
            import_state_json(export_state_json(changed_settings), "Sales Admin", current_state=state)
        released = deepcopy(state)
        released["holds"][0]["status"] = "Released"
        with self.assertRaises(PermissionError):
            import_state_json(export_state_json(released), "Sales Admin", current_state=state)

    def test_settings_are_manager_only_and_audited(self) -> None:
        state = default_state([])
        updated = dict(state["settings"], maxDisc=40.0)
        with self.assertRaises(PermissionError):
            update_guardrail_settings(state, "Sales Admin", updated)
        changes = update_guardrail_settings(state, "Pricing Manager", updated)
        self.assertEqual(state["settings"]["maxDisc"], 40.0)
        self.assertEqual(len(changes), 1)
        self.assertEqual(state["audit"][-1]["action"], "Guardrails changed")

    def test_scoped_holds_match_agreement_line_and_customer(self) -> None:
        reference = "2026-12-01"
        self.assertTrue(hold_applies({"status": "Active", "end": "2027-01-01", "scope": "agreement", "account": "A", "material": "X_ONES"}, "A", "X_ONES", "X", reference))
        self.assertTrue(hold_applies({"status": "Active", "end": "2027-01-01", "scope": "line", "account": "A", "product_line": "X"}, "A", "X_FIVES", "X", reference))
        self.assertTrue(hold_applies({"status": "Active", "end": "2027-01-01", "scope": "customer", "account": "A"}, "A", "Y_ONES", "Y", reference))
        self.assertFalse(hold_applies({"status": "Released", "end": "2027-01-01", "scope": "customer", "account": "A"}, "A", "X_ONES", "X", reference))

    def test_hold_coverage_counts_rows_once(self) -> None:
        state = default_state([
            {"id": "H-1", "scope": "agreement", "account": "A", "material": "X_ONES", "product_line": "X", "status": "Active", "end": "2027-03-31"},
            {"id": "H-2", "scope": "customer", "account": "A", "material": "", "product_line": "", "status": "Active", "end": "2027-03-31"},
        ])
        frame = pd.DataFrame({"is_live": [True, True, False], "account": ["A", "A", "A"],
                              "material": ["X_ONES", "Y_ONES", "Z_ONES"], "product_line": ["X", "Y", "Z"]})
        self.assertEqual(held_agreement_count(state, frame, "2026-12-01"), 2)

    def test_sales_admin_cannot_release_and_manager_release_is_logged(self) -> None:
        state = default_state([{
            "id": "H-0001", "scope": "agreement", "account": "A", "material": "X_ONES",
            "product_line": "X", "status": "Active", "end": "2027-03-31",
        }])
        with self.assertRaises(PermissionError):
            release_hold(state, "H-0001", "Sales Admin", "Done", "2026-12-01")
        release_hold(state, "H-0001", "Pricing Manager", "Quote finalized", "2026-12-01")
        self.assertEqual(state["holds"][0]["status"], "Released")
        self.assertEqual(state["audit"][-1]["action"], "Hold released")

    def test_create_extend_and_reset_are_audited(self) -> None:
        state = default_state([])
        hold = create_hold(
            state, "Sales Admin", scope="customer", account="Account 1", requester_type="Sales Rep",
            requester_name="Sales Rep 1", reason="Bid in progress", email_ref="mail 123",
            start="2026-12-01", end="2027-01-01", as_of="2026-12-01",
        )
        self.assertEqual(hold["id"], "H-0001")
        extend_hold(state, hold["id"], "Sales Admin", "2027-02-01", "Bid still active", "2026-12-01")
        self.assertEqual(state["audit"][-1]["action"], "Hold extended")
        with tempfile.TemporaryDirectory() as directory:
            reset = reset_demo_state([], "Pricing Manager", current_state=state, db_path=Path(directory) / "state.db")
            self.assertEqual(len(reset["holds"]), 0)
            self.assertEqual(reset["audit"][-1]["action"], "Demo reset")
            self.assertEqual(len(reset["audit"]), 3)

    def test_sales_admin_cannot_reset_full_state(self) -> None:
        with self.assertRaises(PermissionError):
            reset_demo_state([], "Sales Admin")


if __name__ == "__main__":
    unittest.main()
