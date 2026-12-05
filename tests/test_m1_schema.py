from datetime import date
from decimal import Decimal
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pricing_workbench.models import (
    Agreement, AuditLog, Base, Customer, Hold, Material, Rep, SecondaryDiscount, Setting,
)


def make_session():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    return Session(engine)


def test_schema_creates_all_required_tables_and_indexes():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    assert {"agreements", "materials", "customers", "reps", "secondary_discounts",
            "holds", "batches", "batch_lines", "settings", "audit_log"}.issubset(
                set(Base.metadata.tables)
            )
    indexes = {idx.name for idx in Agreement.__table__.indexes}
    assert {"ix_agreements_customer_valid_to", "ix_agreements_material_unit_valid_to",
            "ix_agreements_valid_to"}.issubset(indexes)


def test_relationships_money_units_and_default_policy_seed():
    with make_session() as session:
        rep = Rep(name="Test Rep", data_origin="synthetic")
        session.add(rep); session.flush()
        customer = Customer(name="Test Customer", rep_id=rep.id, bracket_pct=Decimal("15"))
        material = Material(code="TEST_FIVES", line="EverShield", sheen="Satin", size_suffix="FIVES",
                            retail_cents=10000, cost_cents=4000, expo_price_cents=8500)
        session.add_all([customer, material]); session.flush()
        agreement = Agreement(customer_id=customer.id, material_id=material.id, unit="5GL",
            price_cents=7500, valid_from=date(2026, 1, 1), valid_to=date(2026, 12, 31),
            condition_no="TEST-0001")
        discount = SecondaryDiscount(customer_id=customer.id, material_id=material.id,
                                     pct=Decimal("5"), type="ZPRA")
        hold = Hold(scope="agreement", customer_id=customer.id, material_id=material.id,
            held_by_type="Sales Rep", held_by_name="Test Rep", reason="Testing hold",
            start=date(2026, 1, 1), end=date(2026, 12, 31), status="Active")
        setting = Setting(id=1)
        session.add_all([agreement, discount, hold, setting])
        session.commit()
        assert session.scalar(select(Agreement)).price_cents == 7500
        assert session.scalar(select(Setting)).min_margin == Decimal("25.000")
        assert session.scalar(select(SecondaryDiscount)).type == "ZPRA"
        assert session.scalar(select(Hold)).status == "Active"


def test_invalid_secondary_discount_type_is_rejected():
    with make_session() as session:
        rep = Rep(name="Rep")
        session.add(rep); session.flush()
        customer = Customer(name="Customer", rep_id=rep.id, bracket_pct=0)
        material = Material(code="M1", line="Line", sheen="Flat", size_suffix="ONES",
                            retail_cents=1000, cost_cents=500)
        session.add_all([customer, material]); session.flush()
        session.add(SecondaryDiscount(customer_id=customer.id, material_id=material.id,
                                      pct=Decimal("5"), type="BAD"))
        try:
            session.commit()
            assert False, "invalid discount type should violate database check constraint"
        except IntegrityError:
            session.rollback()


def test_audit_log_is_insertable_and_json_detail_roundtrips():
    with make_session() as session:
        session.add(AuditLog(user="demo.user", role="Sales Admin", action="M1_TEST",
                             detail={"source": "pytest", "data_origin": "synthetic"}))
        session.commit()
        row = session.scalar(select(AuditLog))
        assert row.detail["data_origin"] == "synthetic"
