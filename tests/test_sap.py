"""M6 manager approvals and simulated SAP adapter checks."""

from __future__ import annotations

from datetime import date
import unittest

import pandas as pd

from core.sap import apply_posted_records, approve_batch, post_approved_batch
from core.state import default_state


class SapWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.agreements = pd.DataFrame([{
            "agreement_id": 90001, "material": "EVSH10-0_FIVES", "account": "Alpha", "rep": "R1",
            "unit": "5GL", "valid_from": date(2026, 1, 1), "valid_to": date(2027, 1, 1),
            "price": 50.0, "retail_price": 100.0, "cost": 10.0, "expo_price": 0.0,
            "bracket_pct": 10.0, "secondary_discount_pct": 0.0, "secondary_discount_type": "",
        }])
        self.state = default_state([])
        self.state["batches"] = [{
            "id": "B-1001", "name": "Test change", "action": "price", "status": "Submitted",
            "created_at": "2026-12-01T00:00:00Z", "by": "Sales Admin",
            "effective_from": "2026-12-15", "new_to": "2027-12-31", "held": 0,
            "lines": [{"agreement_id": 90001, "account": "Alpha", "material": "EVSH10-0_FIVES", "unit": "5GL", "old_price": 50.0, "price": 52.0, "mask": 0}],
            "history": [{"what": "Submitted", "who": "Sales Admin", "ts": "2026-12-01T00:00:00Z"}],
        }]

    def test_manager_only_decisions_and_required_return_comment(self) -> None:
        with self.assertRaises(PermissionError):
            approve_batch(self.state, "B-1001", "Sales Admin", "Approved")
        with self.assertRaisesRegex(ValueError, "comment is required"):
            approve_batch(self.state, "B-1001", "Pricing Manager", "Returned")
        batch = approve_batch(self.state, "B-1001", "Pricing Manager", "Returned", "Correct the dates")
        self.assertEqual(batch["status"], "Returned")
        self.assertEqual(batch["history"][-1]["comment"], "Correct the dates")
        self.assertEqual(self.state["audit"][-1]["action"], "Batch returned")

    def test_mock_post_end_dates_old_and_adds_condition_record(self) -> None:
        approve_batch(self.state, "B-1001", "Pricing Manager", "Approved")
        receipt = post_approved_batch(self.state, "B-1001", "Pricing Manager", self.agreements)
        self.assertEqual(receipt["count"], 1)
        self.assertEqual(receipt["ended"], 1)
        self.assertEqual(self.state["batches"][0]["status"], "Posted")
        updated = apply_posted_records(self.agreements, self.state["posts"])
        self.assertEqual(len(updated), 2)
        self.assertEqual(updated.loc[0, "valid_to"], date(2026, 12, 14))
        self.assertEqual(updated.loc[1, "valid_from"], date(2026, 12, 15))
        self.assertEqual(updated.loc[1, "price"], 52.0)
        self.assertEqual(self.state["audit"][-1]["action"], "Posted to SAP")

    def test_posting_cannot_be_repeated_or_run_by_sales_admin(self) -> None:
        approve_batch(self.state, "B-1001", "Pricing Manager", "Approved")
        with self.assertRaises(PermissionError):
            post_approved_batch(self.state, "B-1001", "Sales Admin", self.agreements)
        post_approved_batch(self.state, "B-1001", "Pricing Manager", self.agreements)
        with self.assertRaisesRegex(ValueError, "Only an approved batch"):
            post_approved_batch(self.state, "B-1001", "Pricing Manager", self.agreements)

    def test_later_post_can_end_date_a_previously_simulated_record(self) -> None:
        approve_batch(self.state, "B-1001", "Pricing Manager", "Approved")
        post_approved_batch(self.state, "B-1001", "Pricing Manager", self.agreements)
        overlay = apply_posted_records(self.agreements, self.state["posts"])
        self.state["batches"].append({
            "id": "B-1002", "name": "Follow-up", "action": "price", "status": "Submitted",
            "effective_from": "2027-06-01", "new_to": "2027-12-31", "lines": [
                {"agreement_id": 90002, "account": "Alpha", "material": "EVSH10-0_FIVES", "unit": "5GL", "old_price": 52.0, "price": 53.0, "mask": 0},
            ], "history": [],
        })
        approve_batch(self.state, "B-1002", "Pricing Manager", "Approved")
        post_approved_batch(self.state, "B-1002", "Pricing Manager", overlay)
        updated = apply_posted_records(self.agreements, self.state["posts"])
        self.assertEqual(updated.loc[updated["agreement_id"].eq(90002), "valid_to"].iloc[0], date(2027, 5, 31))
        self.assertEqual(updated.loc[updated["agreement_id"].eq(90003), "price"].iloc[0], 53.0)


if __name__ == "__main__":
    unittest.main()
