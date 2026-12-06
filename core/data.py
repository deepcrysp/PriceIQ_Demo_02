"""Cached loading and validation for the converted agreement dataset."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

import pandas as pd
import streamlit as st

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
EPOCH = pd.Timestamp("2020-01-01")
REQUIRED_COLUMNS = {
    "agreement_id", "material", "account", "rep", "unit", "valid_from", "valid_to",
    "price", "retail_price", "cost", "expo_price", "bracket_pct",
    "secondary_discount_pct", "secondary_discount_type",
}


@st.cache_data(show_spinner="Loading District 33 agreements…")
def load_agreements(path: str | Path | None = None) -> pd.DataFrame:
    """Load the bundled Parquet file, decode labels, and attach provenance metadata."""
    parquet_path = Path(path) if path is not None else DATA_DIR / "agreements.parquet"
    frame = pd.read_parquet(parquet_path)
    missing = REQUIRED_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(f"Agreement data is missing columns: {', '.join(sorted(missing))}")
    with (parquet_path.parent / "dataset_meta.json").open(encoding="utf-8") as handle:
        metadata: dict[str, Any] = json.load(handle)
    frame["valid_from"] = pd.to_datetime(frame["valid_from"], errors="raise").dt.date
    frame["valid_to"] = pd.to_datetime(frame["valid_to"], errors="raise").dt.date
    for name in ("price", "retail_price", "cost", "expo_price"):
        frame[name] = pd.to_numeric(frame[name], errors="coerce").astype("float64")
    frame["bracket_pct"] = pd.to_numeric(frame["bracket_pct"], errors="coerce").astype("float64")
    frame["secondary_discount_pct"] = pd.to_numeric(frame["secondary_discount_pct"], errors="coerce").astype("float64")
    frame.attrs.update(metadata)
    return frame


@st.cache_data(show_spinner=False)
def load_hold_seeds(path: str | Path | None = None) -> pd.DataFrame:
    """Load hold seeds and decode their masked account/material/rep labels."""
    seed_path = Path(path) if path is not None else DATA_DIR / "demo_seeds.json"
    with seed_path.open(encoding="utf-8") as handle:
        seed_data = json.load(handle)
    holds = pd.DataFrame(seed_data.get("holds", []), columns=["account_index", "material_index", "requester_type"])
    accounts = seed_data.get("accounts", [])
    materials = seed_data.get("materials", [])
    reps = seed_data.get("reps", [])
    cust_rep = seed_data.get("cust_rep", [])
    if not holds.empty and accounts and materials:
        holds["account"] = holds["account_index"].map(lambda index: accounts[int(index)])
        holds["material"] = holds["material_index"].map(lambda index: materials[int(index)])
        holds["rep"] = holds["account_index"].map(lambda index: reps[int(cust_rep[int(index)])] if reps and cust_rep else "Sales Rep")
    else:
        holds["account"] = ""
        holds["material"] = ""
        holds["rep"] = "Sales Rep"
    return holds


@st.cache_data(show_spinner="Evaluating pricing guardrails…")
def cached_guardrail_results(
    settings: Mapping[str, Any] | None = None,
    as_of: str | None = None,
) -> pd.DataFrame:
    """Cache baseline evaluation results; settings and as-of date are cache keys."""
    from core.engine import evaluate_prices

    agreements = load_agreements()
    return evaluate_prices(agreements, settings=settings, as_of=as_of)


@st.cache_data(show_spinner="Preparing analysis views…")
def load_analysis_frame(
    settings: Mapping[str, Any] | None = None,
    as_of: str | None = None,
    posted_records: list[dict[str, Any]] | None = None,
) -> pd.DataFrame:
    """Cache the enriched analysis frame by guardrail settings and reference date."""
    from core.analytics import build_analysis_frame
    from core.engine import evaluate_prices

    agreements = load_agreements()
    if posted_records:
        from core.sap import apply_posted_records

        agreements = apply_posted_records(agreements, posted_records)
    reference = as_of or str(agreements.attrs["asof"])
    evaluations = evaluate_prices(agreements, settings=settings, as_of=reference)
    return build_analysis_frame(agreements, evaluations, reference)
