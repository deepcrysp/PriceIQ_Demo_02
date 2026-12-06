"""Convert the prototype's compact parallel-array JSON to app-ready Parquet."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from seed_synthetic import fixture_arrays

EPOCH = pd.Timestamp("2020-01-01")


def _validate(source: dict[str, Any]) -> int:
    """Validate compact columns and return the common agreement count."""
    columns = source.get("cols")
    if not isinstance(columns, dict):
        raise ValueError("Expected a 'cols' object containing parallel arrays")
    required = {"m", "c", "vo", "vt", "v", "u", "k"}
    missing = required.difference(columns)
    if missing:
        raise ValueError(f"Missing compact columns: {', '.join(sorted(missing))}")
    lengths = {key: len(columns[key]) for key in required}
    if len(set(lengths.values())) != 1:
        raise ValueError(f"Parallel column lengths differ: {lengths}")
    count = next(iter(lengths.values()))
    for key in ("mats", "units", "custs", "reps", "cust_rep"):
        if key not in source:
            raise ValueError(f"Missing required array: {key}")
    if len(source["cust_rep"]) != len(source["custs"]):
        raise ValueError("cust_rep length must match custs length")
    for compact, labels in (("m", source["mats"]), ("c", source["custs"]), ("u", source["units"])):
        values = columns[compact]
        if values and (min(values) < 0 or max(values) >= len(labels)):
            raise ValueError(f"Column {compact!r} contains an out-of-range label index")
    return count


def _date_days(values: list[int]) -> list[str]:
    dates = EPOCH + pd.to_timedelta(np.asarray(values, dtype="int32"), unit="D")
    return dates.strftime("%Y-%m-%d").tolist()


def convert(source_path: Path, output_dir: Path) -> tuple[Path, Path]:
    """Decode source arrays, join synthetic fixtures, and write Parquet plus seeds."""
    with source_path.open(encoding="utf-8") as handle:
        source: dict[str, Any] = json.load(handle)
    count = _validate(source)
    cols = source["cols"]
    retail, cost, expo, bracket = fixture_arrays(source)
    if not (len(retail) == len(cost) == len(expo) == len(source["mats"])):
        raise ValueError("Material pricing arrays must match the number of materials")
    if len(bracket) != len(source["custs"]):
        raise ValueError("Bracket array must match the number of customers")

    discounts: dict[tuple[int, int], tuple[float, str]] = {}
    for row in source.get("sec", []):
        if len(row) != 4:
            raise ValueError(f"Invalid secondary discount record: {row!r}")
        customer_index, material_index, pct, kind = row
        key = (int(customer_index), int(material_index))
        if key in discounts:
            raise ValueError(f"Duplicate secondary discount key: {key}")
        discounts[key] = (float(pct), str(kind))

    material_indices = np.asarray(cols["m"], dtype="int16")
    customer_indices = np.asarray(cols["c"], dtype="int16")
    material_names = np.asarray(source["mats"], dtype=object)[material_indices]
    customer_names = np.asarray(source["custs"], dtype=object)[customer_indices]
    rep_indices = np.asarray(source["cust_rep"], dtype="int16")[customer_indices]
    rep_names = np.asarray(source["reps"], dtype=object)[rep_indices]
    secondary = [discounts.get((int(c), int(m)), (None, None)) for c, m in zip(cols["c"], cols["m"], strict=True)]

    frame = pd.DataFrame({
        "agreement_id": np.asarray(cols["k"], dtype="int64"),
        "material": material_names,
        "account": customer_names,
        "rep": rep_names,
        "unit": np.asarray(source["units"], dtype=object)[np.asarray(cols["u"], dtype="int8")],
        "valid_from": _date_days(cols["vo"]),
        "valid_to": _date_days(cols["vt"]),
        "price": np.asarray(cols["v"], dtype="int64") / 100.0,
        "retail_price": np.asarray(retail, dtype="float64")[material_indices],
        "cost": np.asarray(cost, dtype="float64")[material_indices],
        "expo_price": np.asarray([np.nan if value is None else value for value in expo], dtype="float64")[material_indices],
        "bracket_pct": np.asarray(bracket, dtype="float64")[customer_indices],
        "secondary_discount_pct": [item[0] for item in secondary],
        "secondary_discount_type": [item[1] for item in secondary],
    })
    frame["agreement_id"] = frame["agreement_id"].astype("int64")
    frame["price"] = frame["price"].astype("float64")
    frame["retail_price"] = frame["retail_price"].astype("float64")
    frame["cost"] = frame["cost"].astype("float64")
    frame["expo_price"] = frame["expo_price"].astype("float64")
    frame["bracket_pct"] = frame["bracket_pct"].astype("float64")
    frame["secondary_discount_pct"] = frame["secondary_discount_pct"].astype("float64")

    output_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = output_dir / "agreements.parquet"
    frame.to_parquet(parquet_path, index=False, compression="zstd")
    seed_path = output_dir / "demo_seeds.json"
    seed_data = {
        "holds": source.get("hold", []),
        "accounts": source["custs"],
        "materials": source["mats"],
        "reps": source["reps"],
        "cust_rep": source["cust_rep"],
        "synthetic_fields": [
            "retail_price", "bracket_pct", "cost", "expo_price", "secondary_discount_pct", "secondary_discount_type", "seeded holds"
        ],
    }
    seed_path.write_text(json.dumps(seed_data, separators=(",", ":")), encoding="utf-8")
    metadata = {
        "asof": source.get("asof", "2026-12-01"),
        "row_count": count,
        "source_file": source_path.name,
        "synthetic_fields": seed_data["synthetic_fields"],
        "synthetic_fixture_note": "The provided prototype JSON includes illustrative fixture arrays; they are retained and marked synthetic. Deterministic fallbacks are used only if those arrays are absent.",
    }
    (output_dir / "dataset_meta.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return parquet_path, seed_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to the compact data.json")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    parquet_path, seed_path = convert(args.source, args.output_dir)
    print(f"Wrote {parquet_path}")
    print(f"Wrote {seed_path}")


if __name__ == "__main__":
    main()
