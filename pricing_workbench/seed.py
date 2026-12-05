"""Generate clearly labelled synthetic PriceIQ data for local demos.

Run after migrations:
  python -m pricing_workbench.seed --agreements 1000 --seed 33
The script refuses to seed a database that already contains agreements.
"""
from __future__ import annotations
import argparse
import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select, func
from pricing_workbench.db import session_scope
from pricing_workbench.models import (
    Agreement, AuditLog, Base, Customer, Hold, Material, Rep, SecondaryDiscount, Setting,
)


def build_demo(agreements: int = 1000, seed: int = 33) -> dict[str, int]:
    rng = random.Random(seed)
    today = date.today()
    suffix_units = {"FIVES": "5GL", "ONES": "1GL", "QTS": "QT", "SAMPLE": "HPT"}
    with session_scope() as session:
        if session.scalar(select(func.count()).select_from(Agreement)):
            raise RuntimeError("Agreements already exist. Use a fresh database for synthetic seed data.")
        reps = [Rep(name=f"Demo Sales Rep {i:02d}", data_origin="synthetic") for i in range(1, 10)]
        session.add_all(reps)
        session.flush()
        customers = []
        for i in range(1, 201):
            customers.append(Customer(name=f"Demo Account {i:04d}", rep_id=reps[(i - 1) % len(reps)].id,
                                      bracket_pct=Decimal(str(rng.randint(8, 28))), data_origin="synthetic"))
        session.add_all(customers)
        session.flush()
        materials = []
        suffixes = list(suffix_units)
        for i in range(1, 81):
            line = ["EverShield", "Aristoshield", "Evershield", "Spartawall", "Premium" ] [(i - 1) % 5]
            sheen = ["Flat", "Eggshell", "Satin", "Semi-Gloss"][(i - 1) % 4]
            suffix = suffixes[(i - 1) % len(suffixes)]
            retail = rng.randint(1800, 12500) * 100
            cost = max(5000, int(retail * rng.uniform(0.28, 0.58)))
            expo = int(retail * rng.uniform(0.72, 0.94)) if i % 5 == 0 else None
            materials.append(Material(code=f"DE{(i-1)//4+1:04d}_{suffix}", line=line, sheen=sheen,
                                      size_suffix=suffix, retail_cents=retail, cost_cents=cost,
                                      expo_price_cents=expo, data_origin="synthetic"))
        session.add_all(materials)
        session.flush()
        rows = []
        for i in range(agreements):
            customer = rng.choice(customers)
            material = rng.choice(materials)
            unit = suffix_units[material.size_suffix]
            retail = material.retail_cents
            price = max(100, int(retail * rng.uniform(0.52, 0.96)))
            start_offset = rng.choice([-420, -180, -90, -30, -5, 0, 15, 45, 120])
            duration = rng.choice([30, 60, 90, 180, 365])
            valid_from = today + timedelta(days=start_offset)
            valid_to = valid_from + timedelta(days=duration)
            rows.append(Agreement(customer_id=customer.id, material_id=material.id, unit=unit,
                                  price_cents=price, valid_from=valid_from, valid_to=valid_to,
                                  condition_no=f"SYN-{i+1:08d}", data_origin="synthetic"))
        session.add_all(rows)
        session.flush()
        discounts = []
        for customer in rng.sample(customers, min(140, len(customers))):
            for material in rng.sample(materials, 2):
                discounts.append(SecondaryDiscount(customer_id=customer.id, material_id=material.id,
                    pct=Decimal(str(rng.randint(2, 12))), type="ZPRA" if rng.random() < 0.8 else "ZPRP",
                    data_origin="synthetic"))
        session.add_all(discounts)
        holds = []
        for i in range(min(60, agreements)):
            agreement = rows[i * max(1, agreements // min(60, agreements))]
            scope = ["agreement", "line", "customer"][i % 3]
            material = next(m for m in materials if m.id == agreement.material_id)
            holds.append(Hold(scope=scope, customer_id=agreement.customer_id,
                material_id=agreement.material_id if scope == "agreement" else None,
                line=material.line if scope == "line" else None,
                held_by_type="District Manager" if i % 2 == 0 else "Sales Rep",
                held_by_name="Demo District Manager" if i % 2 == 0 else "Demo Sales Rep",
                reason="Synthetic demo hold: pricing review pending", reference=f"DEMO-HOLD-{i+1:04d}",
                start=today - timedelta(days=3), end=today + timedelta(days=30 + (i % 45)),
                status="Active", data_origin="synthetic"))
        session.add_all(holds)
        session.add(Setting(id=1, min_margin=25, max_disc=45, max_stack=50, peer_var=50,
            ratio_lo=4.0, ratio_hi=5.5, allow_zpra=True, allow_zprp=False,
            check_retail=True, check_bracket=True, opp_gap=15, updated_by="seed"))
        session.add(AuditLog(user="seed", role="system", action="M1_SYNTHETIC_SEED_CREATED",
            detail={"seed": seed, "agreements": agreements, "data_origin": "synthetic"}))
        session.commit()
        return {"reps": len(reps), "customers": len(customers), "materials": len(materials),
                "agreements": len(rows), "secondary_discounts": len(discounts), "holds": len(holds)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed PriceIQ with synthetic demo data")
    parser.add_argument("--agreements", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=33)
    args = parser.parse_args()
    if args.agreements < 1:
        parser.error("--agreements must be positive")
    print("Synthetic seed summary:", build_demo(args.agreements, args.seed))


if __name__ == "__main__":
    main()
