"""M5 workflow selection, pricing, review, and submission checks."""

from __future__ import annotations

import unittest

import pandas as pd

from core.analytics import build_analysis_frame
from core.engine import evaluate_prices
from core.state import default_state
from core.workflow import apply_bulk_increase, new_draft, preset_draft, review_counts, submit_draft, workflow_candidates


def sample_frame() -> pd.DataFrame:
    source = pd.DataFrame([
        {"agreement_id": 1, "material": "EVSH10-0_FIVES", "account": "Alpha", "rep": "R1", "unit": "5GL", "valid_from": "2026-01-01", "valid_to": "2027-01-01", "price": 50.0, "retail_price": 100.0, "cost": 10.0, "expo_price": None, "bracket_pct": 10.0, "secondary_discount_pct": None, "secondary_discount_type": None},
        {"agreement_id": 2, "material": "EVSH10-0_FIVES", "account": "Beta", "rep": "R2", "unit": "5GL", "valid_from": "2026-01-01", "valid_to": "2027-01-01", "price": 50.0, "retail_price": 100.0, "cost": 10.0, "expo_price": None, "bracket_pct": 10.0, "secondary_discount_pct": None, "secondary_discount_type": None},
        {"agreement_id": 3, "material": "EVSH20-0_FIVES", "account": "Gamma", "rep": "R1", "unit": "5GL", "valid_from": "2026-01-01", "valid_to": "2027-01-01", "price": 50.0, "retail_price": 100.0, "cost": 10.0, "expo_price": None, "bracket_pct": 10.0, "secondary_discount_pct": None, "secondary_discount_type": None},
    ])
    return build_analysis_frame(source, evaluate_prices(source, as_of="2026-12-01"), "2026-12-01")


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.frame = sample_frame()
        self.state = default_state([{"id": "H-1", "status": "Active", "account": "Alpha", "material": "EVSH10-0_FIVES", "start": "2026-01-01", "end": "2027-01-01"}])

    def test_preset_selects_matching_current_lines_and_skips_holds(self) -> None:
        draft = preset_draft("EverShield 10 +3% increase", 0, self.frame, "2026-12-01", self.state)
        self.assertEqual(draft["selected_ids"], [1, 2])
        self.assertNotIn("1", draft["prices"])
        self.assertAlmostEqual(draft["prices"]["2"], 51.5)
        self.assertEqual(draft["step"], 3)

    def test_filters_and_bulk_increase_round_to_cents(self) -> None:
        candidates = workflow_candidates(self.frame, {"validity": "All", "product_line": "EVSH", "sheen": "10", "rep": "All", "unit": "All", "flag": "Any", "account": "alpha"})
        self.assertEqual(candidates["agreement_id"].tolist(), [1])
        draft = new_draft("test", 0, "2026-12-01")
        draft["selected_ids"] = [1, 2]
        changed = apply_bulk_increase(draft, self.frame, 3.0, "2026-12-01", self.state)
        self.assertEqual(changed, 1)
        self.assertEqual(draft["prices"], {"2": 51.5})

    def test_submission_requires_comment_for_accepted_warning(self) -> None:
        draft = new_draft("warning batch", 0, "2026-12-01")
        draft.update({"selected_ids": [2], "action": "price", "effective_from": "2026-12-02", "new_to": "2027-12-31", "prices": {"2": 110.0}, "review": {"2": {"accepted": True}}})
        with self.assertRaisesRegex(ValueError, "reviewer comment"):
            submit_draft(self.state, self.frame, draft, "Pricing Manager", "2026-12-01")
        draft["review"]["2"]["comment"] = "Customer approved exception"
        batch = submit_draft(self.state, self.frame, draft, "Pricing Manager", "2026-12-01")
        self.assertEqual(batch["status"], "Submitted")
        self.assertEqual(batch["lines"][0]["agreement_id"], 2)
        self.assertIsNone(self.state["draft"])
        self.assertEqual(self.state["audit"][-1]["action"], "Batch submitted")

    def test_blocked_lines_stop_submission_and_review_counts(self) -> None:
        draft = new_draft("blocked", 0, "2026-12-01")
        draft.update({"selected_ids": [2], "action": "price", "effective_from": "2026-12-02", "new_to": "2027-12-31", "prices": {"2": 1.0}})
        rows, _ = __import__("core.workflow", fromlist=["evaluate_draft"]).evaluate_draft(self.frame, self.state, draft, "2026-12-01")
        self.assertEqual(review_counts(rows)["blocked"], 1)
        with self.assertRaisesRegex(ValueError, "blocked line"):
            submit_draft(self.state, self.frame, draft, "Pricing Manager", "2026-12-01")


if __name__ == "__main__":
    unittest.main()
