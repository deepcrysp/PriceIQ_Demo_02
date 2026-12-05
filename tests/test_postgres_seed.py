import os
import pytest
from sqlalchemy import create_engine, text


@pytest.mark.skipif(
    not os.getenv("DATABASE_URL", "").startswith("postgresql"),
    reason="Seed integration is exercised against PostgreSQL in CI",
)
def test_postgres_seed_populates_synthetic_demo_data():
    engine = create_engine(os.environ["DATABASE_URL"], future=True)
    with engine.connect() as connection:
        counts = {
            table: connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
            for table in ("reps", "customers", "materials", "agreements",
                          "secondary_discounts", "holds", "settings", "audit_log")
        }
        agreement_origins = connection.execute(
            text("SELECT COUNT(DISTINCT data_origin) FROM agreements")
        ).scalar_one()
        settings = connection.execute(
            text("SELECT min_margin, max_disc, max_stack, peer_var, ratio_lo, ratio_hi, "
                 "allow_zpra, allow_zprp, check_retail, check_bracket, opp_gap FROM settings WHERE id = 1")
        ).one()
    assert counts["agreements"] == 1000
    assert counts["reps"] == 9
    assert counts["customers"] == 200
    assert counts["materials"] == 80
    assert counts["secondary_discounts"] > 0
    assert counts["holds"] > 0
    assert counts["settings"] == 1
    assert agreement_origins == 1
    assert tuple(float(v) if i < 6 or i == 10 else v for i, v in enumerate(settings)) == (
        25.0, 45.0, 50.0, 50.0, 4.0, 5.5, True, False, True, True, 15.0
    )
    engine.dispose()
