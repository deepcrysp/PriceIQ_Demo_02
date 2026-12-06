"""Pure transforms and metrics shared by PriceIQ analysis views."""

from __future__ import annotations

from datetime import date, timedelta
import re
from typing import Any

import numpy as np
import pandas as pd

from core.engine import FLAGS, BLOCK_MASK

_MATERIAL_SUFFIX = re.compile(r"_(?:FIVES|ONES|QTS|SAMPLE|L_FIVES|MU_FIVES)$")
_PRODUCT_LINE = re.compile(r"^([A-Z]{4})(\d{2})-\d_")


def material_attributes(materials: pd.Series) -> pd.DataFrame:
    """Derive prototype-style material base, product line, and sheen fields."""
    values = materials.astype(str)
    base = values.str.replace(_MATERIAL_SUFFIX, "", regex=True)
    matches = values.str.extract(_PRODUCT_LINE)
    product_line = matches[0].fillna(base)
    sheen = matches[1].fillna("")
    return pd.DataFrame({"material_base": base, "product_line": product_line, "sheen": sheen}, index=materials.index)


def validity_buckets(agreements: pd.DataFrame, as_of: date | str) -> pd.Series:
    """Assign expired/future/renewed/30/60/90/active buckets from source dates."""
    reference = pd.Timestamp(as_of).date()
    starts = pd.to_datetime(agreements["valid_from"], errors="coerce").dt.date
    ends = pd.to_datetime(agreements["valid_to"], errors="coerce").dt.date
    accounts = agreements["account"].astype(str).to_numpy()
    materials = agreements["material"].astype(str).to_numpy()
    successor_starts = {
        (account, material, start)
        for account, material, start in zip(accounts, materials, starts.to_numpy(), strict=True)
        if start is not None
    }
    labels = np.full(len(agreements), "active", dtype=object)
    for pos, (start, end) in enumerate(zip(starts.to_numpy(), ends.to_numpy(), strict=True)):
        if end is None or pd.isna(end):
            labels[pos] = "active"
            continue
        if end < reference:
            labels[pos] = "expired"
        elif start is not None and not pd.isna(start) and start > reference:
            labels[pos] = "future"
        else:
            days = (end - reference).days
            renewed = days <= 90 and (accounts[pos], materials[pos], end + timedelta(days=1)) in successor_starts
            if renewed:
                labels[pos] = "renewed"
            elif days <= 30:
                labels[pos] = "30"
            elif days <= 60:
                labels[pos] = "60"
            elif days <= 90:
                labels[pos] = "90"
    return pd.Series(labels, index=agreements.index, name="validity_bucket")


def build_analysis_frame(
    agreements: pd.DataFrame,
    guardrails: pd.DataFrame,
    as_of: date | str,
) -> pd.DataFrame:
    """Join calculated prices and reusable analysis fields to agreement rows."""
    if not agreements.index.equals(guardrails.index):
        raise ValueError("Agreement and guardrail indexes must match")
    result = agreements.join(guardrails)
    attrs = material_attributes(result["material"])
    result = result.join(attrs)
    result["validity_bucket"] = validity_buckets(result, as_of)
    reference = pd.Timestamp(as_of).date()
    starts = pd.to_datetime(result["valid_from"], errors="coerce").dt.date
    ends = pd.to_datetime(result["valid_to"], errors="coerce").dt.date
    result["is_live"] = ends >= reference  # prototype includes future-dated records as live
    result["is_current"] = (starts <= reference) & (ends >= reference)
    result["flag_names"] = [
        ", ".join(flag.name for flag in FLAGS if int(mask) & flag.bit) or "Pass"
        for mask in result["mask"].to_numpy()
    ]
    result["block_flag"] = (result["mask"].astype("uint16") & BLOCK_MASK) != 0
    result["warning_only"] = (~result["block_flag"]) & (result["mask"] != 0)
    result["margin_pct"] = result["margin"] * 100.0
    result["agreement_margin_pct"] = result["agreement_margin"] * 100.0
    return result


def overview_metrics(frame: pd.DataFrame) -> dict[str, Any]:
    """Calculate the overview KPIs and chart source tables."""
    live = frame[frame["is_live"]]
    buckets = frame["validity_bucket"].value_counts()
    counts = {key: int(buckets.get(key, 0)) for key in ("30", "60", "90", "active", "renewed", "future", "expired")}
    masks = live["mask"].to_numpy(dtype="uint16")
    flag_counts = pd.DataFrame([
        {"Flag": flag.name, "Count": int(np.count_nonzero(masks & flag.bit)), "Severity": flag.severity}
        for flag in FLAGS
    ])
    rep_counts = live.groupby("rep", observed=True).agg(
        Blocked=("block_flag", "sum"), Warnings=("warning_only", "sum"), Agreements=("agreement_id", "count")
    ).sort_values(["Blocked", "Warnings"], ascending=False).head(12).reset_index()
    material_counts = live[live["mask"] != 0].groupby("material", observed=True).size().sort_values(ascending=False).head(8)
    return {
        "live": int(len(live)),
        "accounts": int(live["account"].nunique()),
        "expiring_30": counts["30"],
        "expiring_60": counts["30"] + counts["60"],
        "expiring_90": counts["30"] + counts["60"] + counts["90"],
        "blocked": int(np.count_nonzero(masks & BLOCK_MASK)),
        "warnings": int(np.count_nonzero((masks & BLOCK_MASK) == 0) - np.count_nonzero(masks == 0)),
        "counts": counts,
        "flag_counts": flag_counts,
        "rep_counts": rep_counts,
        "material_counts": material_counts.rename("Flagged agreements").rename_axis("Material").reset_index(),
    }


def filter_analysis_frame(
    frame: pd.DataFrame,
    *,
    rep: str = "All",
    account: str = "All",
    product_line: str = "All",
    sheen: str = "All",
    unit: str = "All",
    validity: str = "Current & future",
    flag: str = "Any",
    search: str = "",
) -> pd.DataFrame:
    """Apply the shared explorer/flag page filters."""
    selected = frame["is_live"].copy() if validity == "Current & future" else pd.Series(True, index=frame.index)
    if rep != "All":
        selected &= frame["rep"].eq(rep)
    if account != "All":
        selected &= frame["account"].eq(account)
    if product_line != "All":
        selected &= frame["product_line"].eq(product_line)
    if sheen != "All":
        selected &= frame["sheen"].eq(sheen)
    if unit != "All":
        selected &= frame["unit"].eq(unit)
    if validity not in ("All", "Current & future"):
        selected &= frame["validity_bucket"].eq(validity)
    if flag == "Any flagged rule":
        selected &= frame["mask"].ne(0)
    elif flag == "Block":
        selected &= frame["block_flag"]
    elif flag != "Any":
        definition = next((definition for definition in FLAGS if definition.name == flag), None)
        selected &= (frame["mask"].astype("uint16") & definition.bit) != 0 if definition else False
    if search.strip():
        query = search.strip().casefold()
        selected &= (
            frame["account"].str.casefold().str.contains(query, regex=False)
            | frame["material"].str.casefold().str.contains(query, regex=False)
            | frame["agreement_id"].astype(str).str.contains(query, regex=False)
        )
    return frame.loc[selected]


def opportunity_rows(frame: pd.DataFrame, opp_gap: float) -> pd.DataFrame:
    """Find current lines below peer/bracket opportunities and rank per-line uplift.

    The source has no contracted quantity or sales volume, so dollar upside is
    reported per agreement line rather than as revenue.
    """
    current = frame[frame["is_current"]].copy()
    current["gap_to_peer_pct"] = np.where(
        current["peer_median"].notna() & current["peer_median"].ne(0),
        (current["peer_median"] - current["price"]) / current["peer_median"] * 100.0,
        np.nan,
    )
    current["gap_to_bracket_pct"] = np.where(
        current["bracket_price"].notna() & current["bracket_price"].ne(0),
        (current["bracket_price"] - current["price"]) / current["bracket_price"] * 100.0,
        np.nan,
    )
    candidate = current["gap_to_peer_pct"].ge(opp_gap) | current["gap_to_bracket_pct"].ge(opp_gap)
    current["suggested_price"] = current[["peer_median", "bracket_price"]].min(axis=1, skipna=True)
    current["upside_per_line"] = (current["suggested_price"] - current["price"]).clip(lower=0)
    return current.loc[candidate & current["upside_per_line"].gt(0)].sort_values(
        ["upside_per_line", "gap_to_peer_pct"], ascending=False
    )
