"""Import standardized SAP/CSV extracts into the M1 schema.

Required CSV columns: customer_name, rep_name, material_code, line, sheen,
size_suffix, unit, price, retail, cost, valid_from, valid_to, condition_no.
Optional: expo_price, bracket_pct. Monetary fields are decimal
currency amounts (e.g. 12.34), not cents. Imported rows are marked 'imported'.
This is a controlled initial-load utility, not a production SAP integration.
"""
from __future__ import annotations
import argparse
import csv
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from sqlalchemy import select
from pricing_workbench.db import session_scope
from pricing_workbench.models import Agreement, Customer, Material, Rep


def cents(value: str | None, *, required: bool = False) -> int | None:
    if value is None or not value.strip():
        if required:
            raise ValueError("A required monetary field is blank")
        return None
    return int((Decimal(value.strip()) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def import_file(path: str | Path) -> int:
    count = 0
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle, session_scope() as session:
        reader = csv.DictReader(handle)
        required = {"customer_name", "rep_name", "material_code", "line", "sheen", "size_suffix",
                    "unit", "price", "retail", "cost", "valid_from", "valid_to", "condition_no"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Missing required CSV columns: {', '.join(sorted(missing))}")
        for row in reader:
            rep_name = row["rep_name"].strip()
            rep = session.scalar(select(Rep).where(Rep.name == rep_name))
            if rep is None:
                rep = Rep(name=rep_name, data_origin="imported")
                session.add(rep); session.flush()
            customer_name = row["customer_name"].strip()
            customer = session.scalar(select(Customer).where(Customer.name == customer_name))
            if customer is None:
                customer = Customer(name=customer_name, rep_id=rep.id,
                    bracket_pct=Decimal(row.get("bracket_pct") or "0"), data_origin="imported")
                session.add(customer); session.flush()
            else:
                customer.rep_id = rep.id
            material_code = row["material_code"].strip()
            material = session.scalar(select(Material).where(Material.code == material_code))
            if material is None:
                material = Material(code=material_code, line=row["line"].strip(), sheen=row["sheen"].strip(),
                    size_suffix=row["size_suffix"].strip(), retail_cents=cents(row.get("retail"), required=True),
                    cost_cents=cents(row.get("cost"), required=True), expo_price_cents=cents(row.get("expo_price")),
                    data_origin="imported")
                session.add(material); session.flush()
            agreement = Agreement(customer_id=customer.id, material_id=material.id, unit=row["unit"].strip(),
                price_cents=cents(row["price"], required=True), valid_from=date.fromisoformat(row["valid_from"].strip()),
                valid_to=date.fromisoformat(row["valid_to"].strip()), condition_no=row["condition_no"].strip(),
                data_origin="imported")
            session.add(agreement)
            count += 1
        session.commit()
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Import standardized SAP pricing agreements CSV")
    parser.add_argument("csv_path", help="Path to the normalized agreement CSV")
    args = parser.parse_args()
    print(f"Imported {import_file(args.csv_path)} agreement rows (data_origin=imported).")


if __name__ == "__main__":
    main()
