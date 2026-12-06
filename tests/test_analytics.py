"""Tests for M3 validity, filter, and opportunity data transforms."""

from __future__ import annotations

import unittest

import pandas as pd

from core.analytics import build_analysis_frame, filter_analysis_frame, opportunity_rows, validity_buckets
from core.engine import evaluate_prices


class AnalyticsTests(unittest.TestCase):
    def test_validity_buckets_and_successor_renewal(self) -> None:
        frame = pd.DataFrame([
            {"account": "A", "material": "X_ONES", "valid_from": "2026-01-01", "valid_to": "2026-12-11"},
            {"account": "B", "material": "X_ONES", "valid_from": "2026-09-01", "valid_to": "2027-02-09"},
            {"account": "B", "material": "X_ONES", "valid_from": "2027-02-10", "valid_to": "2027-12-31"},
            {"account": "C", "material": "X_ONES", "valid_from": "2026-01-01", "valid_to": "2027-12-31"},
            {"account": "D", "material": "X_ONES", "valid_from": "2025-01-01", "valid_to": "2026-11-30"},
            {"account": "E", "material": "X_ONES", "valid_from": "2026-01-01", "valid_to": "2027-03-31"},
        ])
        buckets = validity_buckets(frame, "2026-12-01").tolist()
        self.assertEqual(buckets, ["30", "renewed", "future", "active", "expired", "active"])

    def test_analysis_frame_derives_line_and_live_state(self) -> None:
        source = pd.DataFrame([{
            "agreement_id": 1, "material": "EVER10-0_FIVES", "account": "A", "rep": "R",
            "unit": "5GL", "valid_from": "2026-01-01", "valid_to": "2026-12-31",
            "price": 80.0, "retail_price": 120.0, "cost": 20.0, "expo_price": None,
            "bracket_pct": 10.0, "secondary_discount_pct": None, "secondary_discount_type": None,
        }])
        guardrails = evaluate_prices(source, as_of="2026-12-01")
        frame = build_analysis_frame(source, guardrails, "2026-12-01")
        self.assertEqual(frame.loc[0, "product_line"], "EVER")
        self.assertEqual(frame.loc[0, "sheen"], "10")
        self.assertEqual(frame.loc[0, "validity_bucket"], "30")
        self.assertTrue(bool(frame.loc[0, "is_current"]))

    def test_shared_filters_handle_flag_and_material_search(self) -> None:
        frame = pd.DataFrame({
            "is_live": [True, True, False], "rep": ["R1", "R2", "R1"],
            "account": ["Account 1", "Account 2", "Account 3"],
            "product_line": ["EVER", "ACHS", "EVER"], "sheen": ["10", "30", "10"],
            "unit": ["5GL", "1GL", "5GL"], "validity_bucket": ["30", "active", "expired"],
            "mask": [1, 0, 32], "block_flag": [True, False, False],
            "material": ["EVER10-0_FIVES", "ACHS30-0_ONES", "EVER10-0_FIVES"],
            "agreement_id": [100, 200, 300],
        })
        result = filter_analysis_frame(frame, rep="R1", flag="Any flagged rule", search="ever10")
        self.assertEqual(result["agreement_id"].tolist(), [100])

    def test_opportunities_use_lower_reference_and_rank_per_line_uplift(self) -> None:
        source = pd.DataFrame([
            {"agreement_id": 1, "material": "X_ONES", "account": "A", "rep": "R",
             "unit": "1GL", "valid_from": "2026-01-01", "valid_to": "2027-01-01",
             "price": 50.0, "retail_price": 100.0, "cost": 5.0, "expo_price": None,
             "bracket_pct": 20.0, "secondary_discount_pct": None, "secondary_discount_type": None},
            {"agreement_id": 2, "material": "X_ONES", "account": "B", "rep": "R",
             "unit": "1GL", "valid_from": "2026-01-01", "valid_to": "2027-01-01",
             "price": 100.0, "retail_price": 100.0, "cost": 5.0, "expo_price": None,
             "bracket_pct": 20.0, "secondary_discount_pct": None, "secondary_discount_type": None},
            {"agreement_id": 3, "material": "X_ONES", "account": "C", "rep": "R",
             "unit": "1GL", "valid_from": "2026-01-01", "valid_to": "2027-01-01",
             "price": 75.0, "retail_price": 100.0, "cost": 5.0, "expo_price": None,
             "bracket_pct": 20.0, "secondary_discount_pct": None, "secondary_discount_type": None},
        ])
        guardrails = evaluate_prices(source, as_of="2026-12-01")
        frame = build_analysis_frame(source, guardrails, "2026-12-01")
        rows = opportunity_rows(frame, 15.0)
        self.assertEqual(rows["agreement_id"].tolist(), [1])
        self.assertEqual(float(rows.iloc[0]["suggested_price"]), 75.0)
        self.assertEqual(float(rows.iloc[0]["upside_per_line"]), 25.0)


if __name__ == "__main__":
    unittest.main()
