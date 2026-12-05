"""Pure pricing guardrail engine (M2).

All prices are integer cents. All percentages are percentage points (25 == 25%).
This module is deliberately independent of SQLAlchemy and Streamlit so the same
function can power server-side enforcement and a UI live preview.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from decimal import Decimal, ROUND_HALF_UP
from statistics import median
from typing import Iterable, Mapping, Any

BLOCK = 1
STACKED_DISCOUNT_OVER_LIMIT = 2
STACKED_NET_BELOW_FLOOR = 4
ABOVE_RETAIL = 8
ABOVE_BRACKET = 16
DISCOUNT_OVER_MAXIMUM = 32
FAR_FROM_PEER_MEDIAN = 64
FIVEGL_RATIO_OUT_OF_BAND = 128
UNIT_SUFFIX_MISMATCH = 256
SECONDARY_DISCOUNT_POLICY = 512

FLAG_DEFINITIONS = {
    1: ("Below margin floor", "BLOCK"),
    2: ("Stacked discount over limit", "BLOCK"),
    4: ("Stacked net price below floor", "BLOCK"),
    8: ("Above retail price", "WARN"),
    16: ("Above bracket price, never wins", "WARN"),
    32: ("Discount over maximum", "WARN"),
    64: ("Far from peer median", "WARN"),
    128: ("5GL vs 1GL price ratio out of band", "WARN"),
    256: ("Unit does not match material suffix", "WARN"),
    512: ("Secondary discount not allowed by policy", "WARN"),
}

D = lambda value: Decimal(str(value if value is not None else 0))
def _cents(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class GuardrailSettings:
    min_margin: Decimal = Decimal("25")
    max_disc: Decimal = Decimal("45")
    max_stack: Decimal = Decimal("50")
    peer_var: Decimal = Decimal("50")
    ratio_lo: Decimal = Decimal("4.0")
    ratio_hi: Decimal = Decimal("5.5")
    allow_zpra: bool = True
    allow_zprp: bool = False
    check_retail: bool = True
    check_bracket: bool = True
    opp_gap: Decimal = Decimal("15")

    @classmethod
    def from_model(cls, row: Any) -> "GuardrailSettings":
        if row is None:
            return cls()
        return cls(**{name: getattr(row, name) for name in cls.__dataclass_fields__})


@dataclass(frozen=True)
class GuardrailResult:
    flags_mask: int
    flags: tuple[dict, ...]
    blocking: bool
    requires_acknowledgement: bool
    retail_cents: int
    cost_cents: int
    bracket_price_cents: int
    expo_price_cents: int | None
    winning_price_cents: int
    secondary_discount_pct: Decimal
    net_price_cents: int
    floor_price_cents: int
    margin_pct: Decimal | None
    peer_median_cents: int | None
    fivegl_ratio: Decimal | None

    def to_dict(self) -> dict:
        result = asdict(self)
        result["secondary_discount_pct"] = str(self.secondary_discount_pct)
        result["margin_pct"] = str(self.margin_pct) if self.margin_pct is not None else None
        result["fivegl_ratio"] = str(self.fivegl_ratio) if self.fivegl_ratio is not None else None
        return result


def combined_secondary_discount(discounts: Iterable[Mapping[str, Any]]) -> Decimal:
    """Compound multiple discounts sequentially, rather than adding percentages."""
    remaining = Decimal("1")
    for discount in discounts:
        pct = D(discount.get("pct", 0))
        if pct < 0 or pct >= 100:
            raise ValueError("Secondary discount percentages must be >= 0 and < 100")
        remaining *= (Decimal("1") - pct / Decimal("100"))
    return (Decimal("1") - remaining) * Decimal("100")


def _flag(mask: int, bit: int, detail: str) -> int:
    return mask | bit


def evaluate_price(
    agreement: Mapping[str, Any],
    proposed_price_cents: int,
    *,
    settings: GuardrailSettings | Any | None = None,
    secondary_discounts: Iterable[Mapping[str, Any]] = (),
    peer_prices_cents: Iterable[int] = (),
    paired_unit_price_cents: int | None = None,
) -> GuardrailResult:
    """Evaluate one proposed agreement price against all ten defined flags.

    Required agreement keys: retail_cents, cost_cents, bracket_pct, unit,
    size_suffix. Optional expo_price_cents. paired_unit_price_cents is the
    counterpart price: for a 5GL agreement it is the same customer's 1GL
    agreement price; for a 1GL agreement it is the corresponding 5GL price.
    """
    cfg = settings if isinstance(settings, GuardrailSettings) else GuardrailSettings.from_model(settings)
    secondary_discounts = list(secondary_discounts)
    price = int(proposed_price_cents)
    if price < 0:
        raise ValueError("Proposed price cannot be negative")
    retail = int(agreement["retail_cents"])
    cost = int(agreement["cost_cents"])
    if retail <= 0:
        raise ValueError("Retail price must be greater than zero")
    if cost < 0:
        raise ValueError("Cost cannot be negative")

    bracket = D(retail) * (Decimal("1") - D(agreement.get("bracket_pct", 0)) / 100)
    expo_raw = agreement.get("expo_price_cents")
    expo = int(expo_raw) if expo_raw is not None else None
    candidates = [Decimal(price), bracket]
    if expo is not None:
        candidates.append(Decimal(expo))
    winning = min(candidates)
    discount_pct = combined_secondary_discount(secondary_discounts)
    net = winning * (Decimal("1") - discount_pct / 100)
    floor = Decimal(cost) / (Decimal("1") - D(cfg.min_margin) / 100)
    peer_values = [int(v) for v in peer_prices_cents if int(v) > 0]
    peer_med = int(Decimal(str(median(peer_values))).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if peer_values else None

    mask = 0
    details: list[dict] = []
    def add(bit: int, detail: str):
        nonlocal mask
        mask = _flag(mask, bit, detail)
        name, severity = FLAG_DEFINITIONS[bit]
        details.append({"bit": bit, "name": name, "severity": severity, "detail": detail})

    # Flag 1: base winning price below floor.
    if winning < floor:
        add(BLOCK, f"Winning price {winning:.2f} cents is below floor {floor:.2f} cents")
    # Flag 2: total stacked discount exceeds policy limit.
    stacked_pct = (Decimal("1") - net / Decimal(retail)) * 100
    if stacked_pct > D(cfg.max_stack):
        add(STACKED_DISCOUNT_OVER_LIMIT, f"Stacked discount {stacked_pct:.3f}% exceeds {cfg.max_stack}%")
    # Flag 4 only applies when flag 1 did not already identify the base-price floor breach.
    if not (mask & BLOCK) and net < floor:
        add(STACKED_NET_BELOW_FLOOR, f"Net price {net:.2f} cents is below floor {floor:.2f} cents")

    if cfg.check_retail and Decimal(price) > retail:
        add(ABOVE_RETAIL, f"Proposed price {price} exceeds retail {retail}")
    if cfg.check_bracket and Decimal(price) > bracket:
        add(ABOVE_BRACKET, f"Proposed price {price} exceeds bracket price {bracket:.2f}")
    direct_discount = (Decimal("1") - Decimal(price) / Decimal(retail)) * 100
    if direct_discount > D(cfg.max_disc):
        add(DISCOUNT_OVER_MAXIMUM, f"Direct discount {direct_discount:.3f}% exceeds {cfg.max_disc}%")
    if peer_med is not None and abs(Decimal(price) - Decimal(peer_med)) / Decimal(peer_med) * 100 > D(cfg.peer_var):
        add(FAR_FROM_PEER_MEDIAN, f"Proposed price differs from peer median {peer_med} by more than {cfg.peer_var}%")

    unit = str(agreement.get("unit", "")).upper()
    suffix = str(agreement.get("size_suffix", "")).upper()
    expected = {"FIVES": "5GL", "ONES": "1GL", "QTS": "QT"}
    if suffix in expected and unit != expected[suffix]:
        add(UNIT_SUFFIX_MISMATCH, f"Material suffix {suffix} expects unit {expected[suffix]}, got {unit}")

    ratio = None
    if unit in ("5GL", "1GL") and paired_unit_price_cents is not None and int(paired_unit_price_cents) > 0:
        five, one = (price, int(paired_unit_price_cents)) if unit == "5GL" else (int(paired_unit_price_cents), price)
        ratio = Decimal(five) / Decimal(one)
        if ratio < D(cfg.ratio_lo) or ratio > D(cfg.ratio_hi):
            add(FIVEGL_RATIO_OUT_OF_BAND, f"5GL/1GL ratio {ratio:.3f} is outside [{cfg.ratio_lo}, {cfg.ratio_hi}]")

    policy_disallowed = [
        d for d in secondary_discounts
        if (str(d.get("type", "")).upper() == "ZPRA" and not cfg.allow_zpra)
        or (str(d.get("type", "")).upper() == "ZPRP" and not cfg.allow_zprp)
    ]
    if policy_disallowed:
        kinds = ", ".join(sorted({str(d.get("type")).upper() for d in policy_disallowed}))
        add(SECONDARY_DISCOUNT_POLICY, f"Secondary discount type not allowed: {kinds}")

    margin = (net - cost) / net * 100 if net > 0 else None
    return GuardrailResult(
        flags_mask=mask, flags=tuple(details), blocking=bool(mask & 7),
        requires_acknowledgement=bool(mask & ~7), retail_cents=retail,
        cost_cents=cost, bracket_price_cents=_cents(bracket),
        expo_price_cents=expo, winning_price_cents=_cents(winning),
        secondary_discount_pct=discount_pct, net_price_cents=_cents(net),
        floor_price_cents=_cents(floor), margin_pct=margin,
        peer_median_cents=peer_med, fivegl_ratio=ratio,
    )
