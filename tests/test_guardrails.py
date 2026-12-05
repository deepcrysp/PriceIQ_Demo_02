from decimal import Decimal
import pytest

from pricing_workbench.guardrails import (
    ABOVE_BRACKET, ABOVE_RETAIL, BLOCK, DISCOUNT_OVER_MAXIMUM,
    FAR_FROM_PEER_MEDIAN, FIVEGL_RATIO_OUT_OF_BAND, SECONDARY_DISCOUNT_POLICY,
    STACKED_DISCOUNT_OVER_LIMIT, STACKED_NET_BELOW_FLOOR, UNIT_SUFFIX_MISMATCH,
    GuardrailSettings, evaluate_price,
)


def agreement(**overrides):
    base = {
        "retail_cents": 10_000, "cost_cents": 1_000, "bracket_pct": 0,
        "expo_price_cents": None, "unit": "1GL", "size_suffix": "ONES",
    }
    return {**base, **overrides}


def settings(**overrides):
    base = dict(min_margin=Decimal("25"), max_disc=Decimal("45"),
                max_stack=Decimal("50"), peer_var=Decimal("50"),
                ratio_lo=Decimal("4"), ratio_hi=Decimal("5.5"),
                allow_zpra=True, allow_zprp=False, check_retail=True,
                check_bracket=True, opp_gap=Decimal("15"))
    return GuardrailSettings(**{**base, **overrides})


def mask(result):
    return result.flags_mask


def test_flag_1_below_margin_floor_and_exact_floor_boundary():
    cfg = settings(min_margin=Decimal("25"))
    # cost 8,000 / 0.75 = floor 10,666.67 cents
    result = evaluate_price(agreement(cost_cents=8000), 10_666, settings=cfg)
    assert mask(result) & BLOCK
    exact = evaluate_price(agreement(cost_cents=7500), 10_000, settings=cfg)
    assert not (mask(exact) & BLOCK)


def test_flag_2_stacked_discount_over_limit_and_exact_boundary():
    cfg = settings(max_stack=Decimal("50"))
    exact = evaluate_price(agreement(), 6000,
        settings=cfg, secondary_discounts=[{"pct": 16.6666666667, "type": "ZPRA"}])
    assert not (mask(exact) & STACKED_DISCOUNT_OVER_LIMIT)
    over = evaluate_price(agreement(), 4900, settings=cfg)
    assert mask(over) & STACKED_DISCOUNT_OVER_LIMIT


def test_flag_4_stacked_net_below_floor_only_when_base_price_passes():
    result = evaluate_price(agreement(cost_cents=6000), 8000,
        settings=settings(min_margin=Decimal("25")),
        secondary_discounts=[{"pct": 10, "type": "ZPRA"}])
    assert not (mask(result) & BLOCK)
    assert mask(result) & STACKED_NET_BELOW_FLOOR
    base_below = evaluate_price(agreement(cost_cents=8000), 9000,
        settings=settings(min_margin=Decimal("25")),
        secondary_discounts=[{"pct": 10, "type": "ZPRA"}])
    assert mask(base_below) & BLOCK
    assert not (mask(base_below) & STACKED_NET_BELOW_FLOOR)


def test_flag_8_above_retail_and_exact_boundary():
    assert not (mask(evaluate_price(agreement(), 10_000)) & ABOVE_RETAIL)
    assert mask(evaluate_price(agreement(), 10_001)) & ABOVE_RETAIL
    assert not (mask(evaluate_price(agreement(), 10_001,
        settings=settings(check_retail=False))) & ABOVE_RETAIL)


def test_flag_16_above_bracket_and_exact_boundary():
    cfg = settings(check_retail=False, check_bracket=True)
    assert not (mask(evaluate_price(agreement(bracket_pct=20), 8000, settings=cfg)) & ABOVE_BRACKET)
    assert mask(evaluate_price(agreement(bracket_pct=20), 8001, settings=cfg)) & ABOVE_BRACKET


def test_flag_32_discount_over_maximum_and_exact_boundary():
    cfg = settings(max_disc=Decimal("45"))
    assert not (mask(evaluate_price(agreement(), 5500, settings=cfg)) & DISCOUNT_OVER_MAXIMUM)
    assert mask(evaluate_price(agreement(), 5499, settings=cfg)) & DISCOUNT_OVER_MAXIMUM


def test_flag_64_peer_variance_and_exact_boundary():
    cfg = settings(peer_var=Decimal("50"), check_retail=False)
    assert not (mask(evaluate_price(agreement(), 15_000, settings=cfg,
        peer_prices_cents=[10_000, 10_000])) & FAR_FROM_PEER_MEDIAN)
    assert mask(evaluate_price(agreement(), 15_001, settings=cfg,
        peer_prices_cents=[10_000, 10_000])) & FAR_FROM_PEER_MEDIAN
    assert not (mask(evaluate_price(agreement(), 15_001, settings=cfg,
        peer_prices_cents=[])) & FAR_FROM_PEER_MEDIAN)


@pytest.mark.parametrize("ratio,expected", [
    (Decimal("4.0"), False), (Decimal("5.5"), False),
    (Decimal("3.999"), True), (Decimal("5.501"), True),
])
def test_flag_128_ratio_bounds(ratio, expected):
    # Proposed 5GL price 10,000; paired 1GL price yields the requested ratio.
    proposed = 1_000_000
    paired = int(Decimal(proposed) / ratio)
    if ratio in (Decimal("4.0"), Decimal("5.5")):
        paired = int(Decimal(proposed) / ratio)
    elif ratio == Decimal("3.999"):
        paired += 1
    result = evaluate_price(agreement(unit="5GL", size_suffix="FIVES"),
                            proposed, settings=settings(check_retail=False),
                            paired_unit_price_cents=paired)
    assert bool(mask(result) & FIVEGL_RATIO_OUT_OF_BAND) is expected


@pytest.mark.parametrize("unit,suffix,expected", [
    ("5GL", "FIVES", False), ("1GL", "ONES", False), ("QT", "QTS", False),
    ("1GL", "FIVES", True), ("5GL", "ONES", True), ("QT", "SAMPLE", False),
])
def test_flag_256_unit_suffix_validation(unit, suffix, expected):
    result = evaluate_price(agreement(unit=unit, size_suffix=suffix), 9000)
    assert bool(mask(result) & UNIT_SUFFIX_MISMATCH) is expected


def test_flag_512_secondary_discount_policy():
    allowed = evaluate_price(agreement(), 9000, settings=settings(allow_zpra=True),
                             secondary_discounts=[{"pct": 5, "type": "ZPRA"}])
    blocked_by_policy = evaluate_price(agreement(), 9000, settings=settings(allow_zprp=False),
                             secondary_discounts=[{"pct": 5, "type": "ZPRP"}])
    assert not (mask(allowed) & SECONDARY_DISCOUNT_POLICY)
    assert mask(blocked_by_policy) & SECONDARY_DISCOUNT_POLICY


def test_winning_price_uses_lowest_of_proposed_bracket_and_expo():
    result = evaluate_price(agreement(bracket_pct=20, expo_price_cents=7000), 9000)
    assert result.winning_price_cents == 7000
    assert result.bracket_price_cents == 8000


def test_multiple_secondary_discounts_compound_and_generator_is_supported():
    discounts = (x for x in [{"pct": 10, "type": "ZPRA"}, {"pct": 20, "type": "ZPRP"}])
    result = evaluate_price(agreement(), 9000, settings=settings(allow_zprp=True),
                            secondary_discounts=discounts)
    assert result.secondary_discount_pct == Decimal("28.00")
    assert result.net_price_cents == 6480


def test_result_classifies_blockers_and_warnings():
    result = evaluate_price(agreement(), 5000, peer_prices_cents=[10_000])
    assert result.blocking is False
    assert result.requires_acknowledgement is True
    blocked = evaluate_price(agreement(cost_cents=9000), 5000)
    assert blocked.blocking is True
