"""Boundary and bit-flag tests for the pure pricing guardrail engine."""

from __future__ import annotations

import unittest

import pandas as pd

from core.engine import BLOCK_MASK, GuardrailSettings, evaluate_prices, summarize_flags


AS_OF = "2026-12-01"


def row(**updates: object) -> dict[str, object]:
    values: dict[str, object] = {
        "agreement_id": 1,
        "material": "TEST10-0_FIVES",
        "account": "A",
        "unit": "5GL",
        "valid_from": "2026-01-01",
        "valid_to": "2027-12-31",
        "price": 80.0,
        "retail_price": 100.0,
        "cost": 10.0,
        "expo_price": None,
        "bracket_pct": 0.0,
        "secondary_discount_pct": None,
        "secondary_discount_type": None,
    }
    values.update(updates)
    return values


def evaluate(rows: list[dict[str, object]], prices: list[float] | None = None, **settings: object) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    frame.attrs["asof"] = AS_OF
    return evaluate_prices(frame, prices, GuardrailSettings(**settings))


class GuardrailFlagTests(unittest.TestCase):
    def test_pass_and_winning_price_waterfall(self) -> None:
        result = evaluate([row(expo_price=75.0, secondary_discount_pct=10.0, secondary_discount_type="ZPRA")]).iloc[0]
        self.assertEqual(int(result["mask"]), 0)
        self.assertEqual(result["winning_source"], "Expo")
        self.assertAlmostEqual(result["winning_price"], 75.0)
        self.assertAlmostEqual(result["net_price"], 67.5)

    def test_zero_expo_is_absent_and_ties_keep_first_candidate(self) -> None:
        absent = evaluate([row(expo_price=0.0)]).iloc[0]
        tied = evaluate([row(price=100.0, retail_price=100.0, expo_price=100.0)]).iloc[0]
        self.assertEqual(absent["winning_source"], "Agreement")
        self.assertEqual(tied["winning_source"], "Agreement")

    def test_flag_1_below_margin_floor(self) -> None:
        result = evaluate([row(cost=75.0)]).iloc[0]
        self.assertTrue(int(result["mask"]) & 1)
        self.assertEqual(result["severity"], "Block")

    def test_flag_2_stacked_discount_over_limit(self) -> None:
        result = evaluate([row(secondary_discount_pct=60.0, secondary_discount_type="ZPRA")]).iloc[0]
        self.assertTrue(int(result["mask"]) & 2)
        self.assertFalse(int(result["mask"]) & 4)

    def test_flag_4_stacked_net_below_floor_when_agreement_price_passes(self) -> None:
        result = evaluate(
            [row(cost=50.0, secondary_discount_pct=20.0, secondary_discount_type="ZPRA")],
            maxStack=60.0,
        ).iloc[0]
        self.assertFalse(int(result["mask"]) & 1)
        self.assertTrue(int(result["mask"]) & 4)

    def test_flag_8_above_retail(self) -> None:
        result = evaluate([row()], [110.0], checkBracket=False).iloc[0]
        self.assertTrue(int(result["mask"]) & 8)

    def test_flag_16_above_bracket_but_below_retail(self) -> None:
        result = evaluate([row(bracket_pct=30.0)], [80.0]).iloc[0]
        self.assertTrue(int(result["mask"]) & 16)

    def test_flag_32_discount_over_maximum(self) -> None:
        result = evaluate([row()], [54.0]).iloc[0]
        self.assertTrue(int(result["mask"]) & 32)

    def test_flag_64_far_from_peer_median(self) -> None:
        result = evaluate([row()], [39.0], maxDisc=100.0, maxStack=100.0).iloc[0]
        self.assertTrue(int(result["mask"]) & 64)

    def test_flag_128_size_ratio_out_of_band(self) -> None:
        rows = [row(retail_price=200.0), row(
            agreement_id=2, material="TEST10-0_ONES", unit="1GL", price=20.0,
            retail_price=200.0, cost=2.0,
        )]
        result = evaluate(rows, [120.0, 20.0], peerVar=100.0).iloc[0]
        self.assertAlmostEqual(result["size_ratio"], 6.0)
        self.assertTrue(int(result["mask"]) & 128)

    def test_size_ratio_zero_denominator_matches_javascript_infinity(self) -> None:
        rows = [row(), row(
            agreement_id=2, material="TEST10-0_ONES", unit="1GL", price=20.0,
            retail_price=100.0, cost=2.0,
        )]
        result = evaluate(rows, [80.0, 0.0], maxDisc=100.0, maxStack=100.0).iloc[1]
        self.assertTrue(int(result["mask"]) & 128)

    def test_flag_256_unit_material_suffix_mismatch(self) -> None:
        result = evaluate([row(unit="1GL")]).iloc[0]
        self.assertTrue(int(result["mask"]) & 256)

    def test_flag_512_secondary_discount_policy(self) -> None:
        result = evaluate([row(secondary_discount_pct=0.0, secondary_discount_type="ZPRP")]).iloc[0]
        self.assertTrue(int(result["mask"]) & 512)


class ThresholdTests(unittest.TestCase):
    def test_margin_floor_equality_passes(self) -> None:
        # cost / (1 - 25%) equals the proposed $100.
        result = evaluate([row(price=100.0, retail_price=200.0, cost=75.0)], [100.0], peerVar=100.0).iloc[0]
        self.assertFalse(int(result["mask"]) & 1)

    def test_stack_and_max_discount_equality_pass(self) -> None:
        result = evaluate([row()], [50.0], maxStack=50.0, maxDisc=50.0, peerVar=100.0).iloc[0]
        self.assertFalse(int(result["mask"]) & 2)
        self.assertFalse(int(result["mask"]) & 32)

    def test_stack_net_floor_equality_passes(self) -> None:
        result = evaluate(
            [row(cost=37.5, secondary_discount_pct=16.666666666666664, secondary_discount_type="ZPRA")],
            [60.0], maxStack=50.0, peerVar=100.0,
        ).iloc[0]
        self.assertFalse(int(result["mask"]) & 4)

    def test_retail_equality_passes(self) -> None:
        result = evaluate([row()], [100.0]).iloc[0]
        self.assertFalse(int(result["mask"]) & 8)

    def test_bracket_tolerance_equality_passes(self) -> None:
        result = evaluate([row(bracket_pct=10.0)], [90.005]).iloc[0]
        self.assertFalse(int(result["mask"]) & 16)

    def test_peer_variance_equality_passes(self) -> None:
        result = evaluate([row(retail_price=200.0)], [120.0], peerVar=50.0, maxDisc=100.0).iloc[0]
        self.assertFalse(int(result["mask"]) & 64)

    def test_even_peer_group_uses_prototype_upper_middle_value(self) -> None:
        rows = [row(account="A", price=80.0, retail_price=300.0), row(
            account="B", price=100.0, retail_price=300.0,
        )]
        result = evaluate(rows, [150.0, 100.0], peerVar=50.0, maxDisc=100.0, maxStack=100.0)
        self.assertEqual(result.loc[0, "peer_median"], 100.0)
        self.assertFalse(int(result.loc[0, "mask"]) & 64)

    def test_size_ratio_bounds_are_inclusive(self) -> None:
        for five_price in (80.0, 110.0):  # 4.0x and 5.5x the 1GL price
            rows = [row(retail_price=200.0), row(
                agreement_id=2, material="TEST10-0_ONES", unit="1GL", price=20.0,
                retail_price=200.0, cost=2.0,
            )]
            result = evaluate(rows, [five_price, 20.0], peerVar=100.0).iloc[0]
            self.assertFalse(int(result["mask"]) & 128)


class EngineContractTests(unittest.TestCase):
    def test_flags_are_aggregated_by_bit_and_block_mask(self) -> None:
        summary = summarize_flags([0, 1, 3, 512])
        self.assertEqual(int(summary.loc[summary["bit"] == 1, "count"].iloc[0]), 2)
        self.assertEqual(int(summary.loc[summary["bit"] == 512, "count"].iloc[0]), 1)
        self.assertEqual(BLOCK_MASK, 7)

    def test_invalid_settings_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            GuardrailSettings(minMargin=100.0)
        with self.assertRaises(ValueError):
            GuardrailSettings(ratioLo=5.5, ratioHi=4.0)

    def test_wrong_candidate_count_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            evaluate_prices(pd.DataFrame([row()]), [10.0, 20.0])


if __name__ == "__main__":
    unittest.main()
