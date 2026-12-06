"""Deterministic synthetic fixtures and labels for illustrative pricing fields.

The supplied prototype dataset already contains the synthetic fixture arrays
(retail, cost, expo, bracket, secondary discounts, and hold seeds). This module
preserves those values. Its generator is used only when converting a source
variant that omits one or more illustrative numeric arrays.
"""

from __future__ import annotations

from typing import Any

import numpy as np

SYNTHETIC_SEED = 33017


def synthetic_material_prices(material_count: int, seed: int = SYNTHETIC_SEED) -> dict[str, list[float | None]]:
    """Create reproducible fallback material prices when fixture arrays are absent."""
    rng = np.random.default_rng(seed)
    retail = np.round(rng.uniform(18.0, 520.0, material_count), 2)
    cost = np.round(retail * rng.uniform(0.34, 0.61, material_count), 2)
    expo = np.round(retail * rng.uniform(0.62, 0.88, material_count), 2).astype(object)
    expo[rng.random(material_count) < 0.22] = None
    return {"retail": retail.tolist(), "cost": cost.tolist(), "expo": expo.tolist()}


def synthetic_customer_brackets(customer_count: int, seed: int = SYNTHETIC_SEED + 1) -> list[int]:
    """Create deterministic customer bracket percentages for a missing array."""
    return np.random.default_rng(seed).choice([5, 10, 15, 20, 25, 30], customer_count).tolist()


def fixture_arrays(source: dict[str, Any]) -> tuple[list[float | None], list[float], list[float | None], list[int]]:
    """Return supplied synthetic arrays or deterministic fallbacks."""
    material_count = len(source["mats"])
    customer_count = len(source["custs"])
    generated = synthetic_material_prices(material_count)
    retail = source.get("retail", generated["retail"])
    cost = source.get("cost", generated["cost"])
    expo = source.get("expo", generated["expo"])
    bracket = source.get("bracket", synthetic_customer_brackets(customer_count))
    return retail, cost, expo, bracket
