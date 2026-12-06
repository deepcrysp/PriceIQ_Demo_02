"""Pure, vectorized PriceIQ pricing guardrails.

This module has no Streamlit dependency. Flag thresholds and calculations
follow the reference prototype's ``evalPrice`` implementation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any, Mapping, Sequence
import re

import numpy as np
import pandas as pd

BLOCK_MASK = 1 | 2 | 4
MATERIAL_SUFFIX_RE = re.compile(r"_(FIVES|ONES|QTS|SAMPLE)$")
MATERIAL_BASE_RE = re.compile(r"_(?:FIVES|ONES|QTS|SAMPLE|L_FIVES|MU_FIVES)$")


@dataclass(frozen=True, slots=True)
class GuardrailSettings:
    """Thresholds and policy switches used by the guardrail engine."""

    minMargin: float = 25.0
    maxDisc: float = 45.0
    maxStack: float = 50.0
    peerVar: float = 50.0
    ratioLo: float = 4.0
    ratioHi: float = 5.5
    allowZPRA: bool = True
    allowZPRP: bool = False
    checkRetail: bool = True
    checkBracket: bool = True
    oppGap: float = 15.0

    def __post_init__(self) -> None:
        """Reject settings that would make the formulas undefined or inverted."""
        if not 0 <= self.minMargin < 100:
            raise ValueError("minMargin must be at least 0 and below 100")
        for name in ("maxDisc", "maxStack", "peerVar", "oppGap"):
            value = getattr(self, name)
            if not 0 <= value <= 100:
                raise ValueError(f"{name} must be between 0 and 100")
        if self.ratioLo < 0 or self.ratioHi <= self.ratioLo:
            raise ValueError("ratio bounds must be nonnegative and ratioHi must exceed ratioLo")


@dataclass(frozen=True, slots=True)
class FlagDefinition:
    """A named bit in the row-level guardrail mask."""

    bit: int
    id: str
    name: str
    severity: str


FLAGS: tuple[FlagDefinition, ...] = (
    FlagDefinition(1, "floor", "Below margin floor", "block"),
    FlagDefinition(2, "stackLimit", "Stacked discount over limit", "block"),
    FlagDefinition(4, "stackFloor", "Stacked net price below floor", "block"),
    FlagDefinition(8, "retail", "Above retail price", "warning"),
    FlagDefinition(16, "bracket", "Above bracket price (never wins)", "warning"),
    FlagDefinition(32, "maxDisc", "Discount over maximum", "warning"),
    FlagDefinition(64, "peer", "Far from peer median", "warning"),
    FlagDefinition(128, "ratio", "5GL vs 1GL price out of band", "warning"),
    FlagDefinition(256, "unit", "Unit does not match material", "warning"),
    FlagDefinition(512, "stackPolicy", "Secondary discount not allowed by policy", "warning"),
)


RESULT_COLUMNS = (
    "proposed_price", "bracket_price", "winning_price", "winning_source",
    "net_price", "margin", "agreement_margin", "margin_floor",
    "stacked_discount_pct", "peer_median", "size_ratio", "mask", "severity",
)


def _settings(value: GuardrailSettings | Mapping[str, Any] | None) -> GuardrailSettings:
    if value is None:
        return GuardrailSettings()
    if isinstance(value, GuardrailSettings):
        return value
    return GuardrailSettings(**dict(value))


def _numeric(frame: pd.DataFrame, column: str, default: float = np.nan) -> np.ndarray:
    if column not in frame:
        return np.full(len(frame), default, dtype="float64")
    return pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype="float64", na_value=np.nan)


def _reference_date(frame: pd.DataFrame, as_of: date | str | None) -> date | None:
    """Resolve an explicit date or the dataset's as-of metadata, if available."""
    value: Any = as_of if as_of is not None else frame.attrs.get("asof")
    if value is None:
        return None
    return pd.Timestamp(value).date()


def _active_masks(frame: pd.DataFrame, as_of: date | None) -> tuple[np.ndarray, np.ndarray]:
    """Return prototype-style live and current masks for peer and size checks."""
    count = len(frame)
    if as_of is None or "valid_to" not in frame:
        live = np.ones(count, dtype=bool)
    else:
        valid_to = pd.to_datetime(frame["valid_to"], errors="coerce").dt.date
        live = valid_to.to_numpy() >= as_of
    if as_of is None or "valid_from" not in frame or "valid_to" not in frame:
        current = live.copy()
    else:
        valid_from = pd.to_datetime(frame["valid_from"], errors="coerce").dt.date
        valid_to = pd.to_datetime(frame["valid_to"], errors="coerce").dt.date
        current = (valid_from.to_numpy() <= as_of) & (valid_to.to_numpy() >= as_of)
    return live, current


def _peer_medians(
    material: np.ndarray,
    unit: np.ndarray,
    portfolio_price: np.ndarray,
    live: np.ndarray,
) -> np.ndarray:
    """Compute per-material/unit medians from live portfolio agreement prices."""
    keys = pd.DataFrame({
        "material": material[live],
        "unit": unit[live],
        "price": portfolio_price[live],
    })
    keys = keys[np.isfinite(keys["price"])]
    # The prototype selects sorted_prices[floor(n / 2)], i.e. the upper middle
    # value for even groups rather than averaging the two middle values.
    medians = keys.groupby(["material", "unit"], sort=False, observed=True)["price"].quantile(
        0.5, interpolation="higher"
    )
    lookup_index = pd.MultiIndex.from_arrays([material, unit], names=["material", "unit"])
    return medians.reindex(lookup_index).to_numpy(dtype="float64")


def _size_peer_prices(
    frame: pd.DataFrame,
    material_base: np.ndarray,
    suffix: np.ndarray,
    portfolio_price: np.ndarray,
    current: np.ndarray,
) -> np.ndarray:
    """Map each row to the opposite-size current price, matching prototype order."""
    if "account" not in frame:
        return np.full(len(frame), np.nan, dtype="float64")
    candidates = pd.DataFrame({
        "account": frame["account"].astype(str).to_numpy()[current],
        "material_base": material_base[current],
        "suffix": suffix[current],
        "price": portfolio_price[current],
        "row_order": np.flatnonzero(current),
    })
    candidates = candidates[candidates["suffix"].isin(["FIVES", "ONES"]) & np.isfinite(candidates["price"])]
    # The JS Map keeps the last current row for a duplicate account/material/size key.
    candidates = candidates.drop_duplicates(["account", "material_base", "suffix"], keep="last")
    if candidates.empty:
        return np.full(len(frame), np.nan, dtype="float64")
    prices = candidates.set_index(["account", "material_base", "suffix"])["price"]
    opposite = np.where(suffix == "FIVES", "ONES", np.where(suffix == "ONES", "FIVES", ""))
    query = pd.MultiIndex.from_arrays([
        frame["account"].astype(str).to_numpy(), material_base, opposite,
    ], names=["account", "material_base", "suffix"])
    return prices.reindex(query).to_numpy(dtype="float64")


def evaluate_prices(
    agreements: pd.DataFrame,
    proposed_prices: Sequence[float] | pd.Series | np.ndarray | None = None,
    settings: GuardrailSettings | Mapping[str, Any] | None = None,
    *,
    as_of: date | str | None = None,
) -> pd.DataFrame:
    """Evaluate proposed prices for a whole agreement frame using vectorized math.

    ``agreements`` must contain material, unit, price, retail_price, cost, and
    bracket_pct. expo_price, secondary_discount_pct/type, account, and validity
    columns are optional. Portfolio peer medians use each row's stored price;
    ``proposed_prices`` supplies the candidate price for the row being checked.
    """
    if not isinstance(agreements, pd.DataFrame):
        raise TypeError("agreements must be a pandas DataFrame")
    required = {"material", "unit", "price", "retail_price", "cost", "bracket_pct"}
    missing = required.difference(agreements.columns)
    if missing:
        raise ValueError(f"Missing engine input columns: {', '.join(sorted(missing))}")
    count = len(agreements)
    if count == 0:
        return pd.DataFrame(index=agreements.index, columns=RESULT_COLUMNS)

    cfg = _settings(settings)
    portfolio_price = _numeric(agreements, "price")
    proposed = portfolio_price.copy() if proposed_prices is None else np.asarray(proposed_prices, dtype="float64")
    if proposed.ndim != 1 or len(proposed) != count:
        raise ValueError("proposed_prices must contain exactly one value per agreement row")
    material = agreements["material"].astype(str).to_numpy()
    unit = agreements["unit"].astype(str).to_numpy()
    account = agreements["account"].astype(str).to_numpy() if "account" in agreements else np.repeat("", count)
    retail = _numeric(agreements, "retail_price")
    cost = _numeric(agreements, "cost")
    bracket_pct = _numeric(agreements, "bracket_pct")
    expo = _numeric(agreements, "expo_price")
    discount_pct = _numeric(agreements, "secondary_discount_pct", default=0.0)
    discount_pct = np.nan_to_num(discount_pct, nan=0.0)
    discount_type = agreements["secondary_discount_type"].astype("string").fillna("").to_numpy() if "secondary_discount_type" in agreements else np.repeat("", count)
    suffix = np.array([((match := MATERIAL_SUFFIX_RE.search(name)) and match.group(1)) or "" for name in material], dtype=object)
    material_base = np.array([MATERIAL_BASE_RE.sub("", name) for name in material], dtype=object)

    bracket_price = retail * (1.0 - bracket_pct / 100.0)
    has_expo = np.isfinite(expo) & (expo != 0.0)  # zero is absent in the prototype
    winning_price = np.minimum(proposed, bracket_price)
    winning_source = np.where(proposed <= bracket_price, "Agreement", "Bracket")
    winning_price = np.where(has_expo & (expo < winning_price), expo, winning_price)
    winning_source = np.where(has_expo & (expo < np.minimum(proposed, bracket_price)), "Expo", winning_source)
    net_price = winning_price * (1.0 - discount_pct / 100.0)
    margin_floor = cost / (1.0 - cfg.minMargin / 100.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        margin = 1.0 - cost / net_price
        agreement_margin = 1.0 - cost / proposed
        stacked_discount_pct = (1.0 - net_price / retail) * 100.0

    as_of_date = _reference_date(agreements, as_of)
    live, current = _active_masks(agreements, as_of_date)
    peer_median = _peer_medians(material, unit, portfolio_price, live)
    peer_delta = np.full(count, np.nan, dtype="float64")
    valid_peer = np.isfinite(peer_median) & (peer_median != 0)
    peer_delta[valid_peer] = np.abs(proposed[valid_peer] - peer_median[valid_peer]) / np.abs(peer_median[valid_peer])
    size_peer_price = _size_peer_prices(agreements, material_base, suffix, portfolio_price, current)
    size_ratio = np.full(count, np.nan, dtype="float64")
    five = (suffix == "FIVES") & np.isfinite(size_peer_price)
    one = (suffix == "ONES") & np.isfinite(size_peer_price)
    with np.errstate(divide="ignore", invalid="ignore"):
        size_ratio[five] = proposed[five] / size_peer_price[five]
        size_ratio[one] = size_peer_price[one] / proposed[one]

    mask = np.zeros(count, dtype=np.uint16)
    mask[proposed < margin_floor - 1e-9] |= 1
    mask[(1.0 - net_price / retail) > cfg.maxStack / 100.0] |= 2
    mask[((mask & 1) == 0) & (net_price < margin_floor - 1e-9)] |= 4
    if cfg.checkRetail:
        mask[proposed > retail + 1e-9] |= 8
    if cfg.checkBracket:
        mask[proposed > bracket_price + 0.005] |= 16
    mask[(1.0 - proposed / retail) > cfg.maxDisc / 100.0] |= 32
    mask[peer_delta > cfg.peerVar / 100.0] |= 64
    has_size_pair = np.isfinite(size_peer_price) & np.isin(suffix, ["FIVES", "ONES"])
    mask[has_size_pair & ((size_ratio < cfg.ratioLo) | (size_ratio > cfg.ratioHi))] |= 128
    unit_mismatch = (
        ((suffix == "FIVES") & (unit != "5GL"))
        | ((suffix == "ONES") & (unit != "1GL"))
        | ((suffix == "QTS") & (unit != "QT"))
    )
    mask[unit_mismatch] |= 256
    disallowed = ((discount_type == "ZPRA") & (not cfg.allowZPRA)) | ((discount_type == "ZPRP") & (not cfg.allowZPRP))
    mask[disallowed] |= 512

    block = (mask & BLOCK_MASK) != 0
    severity = np.where(block, "Block", np.where(mask != 0, "Warning", "Pass"))
    result = pd.DataFrame({
        "proposed_price": proposed,
        "bracket_price": bracket_price,
        "winning_price": winning_price,
        "winning_source": winning_source,
        "net_price": net_price,
        "margin": margin,
        "agreement_margin": agreement_margin,
        "margin_floor": margin_floor,
        "stacked_discount_pct": stacked_discount_pct,
        "peer_median": peer_median,
        "size_ratio": size_ratio,
        "mask": mask.astype("uint16"),
        "severity": severity,
    }, index=agreements.index)
    return result


def summarize_flags(masks: Sequence[int] | pd.Series | np.ndarray) -> pd.DataFrame:
    """Count each flag across a mask vector, including flags with zero matches."""
    values = np.asarray(masks, dtype="uint16")
    return pd.DataFrame([
        {"bit": flag.bit, "id": flag.id, "name": flag.name, "severity": flag.severity,
         "count": int(np.count_nonzero(values & flag.bit))}
        for flag in FLAGS
    ])


def settings_dict(settings: GuardrailSettings | Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return a plain dictionary suitable for state serialization and UI controls."""
    return asdict(_settings(settings))
