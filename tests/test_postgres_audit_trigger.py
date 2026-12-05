import os
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError


@pytest.mark.skipif(
    not os.getenv("DATABASE_URL", "").startswith("postgresql"),
    reason="PostgreSQL append-only trigger is validated in PostgreSQL CI only",
)
def test_postgres_audit_log_rejects_update_and_delete():
    engine = create_engine(os.environ["DATABASE_URL"], future=True)
    with engine.begin() as connection:
        audit_id = connection.execute(
            text(
                "INSERT INTO audit_log (ts, \"user\", role, action, detail) "
                "VALUES (CURRENT_TIMESTAMP, 'pytest', 'system', 'IMMUTABILITY_TEST', "
                """'{"source":"pytest"}'::json) RETURNING id"""
            )
        ).scalar_one()

    with pytest.raises(DBAPIError):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE audit_log SET action = 'MUTATED' WHERE id = :id"),
                {"id": audit_id},
            )

    with pytest.raises(DBAPIError):
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM audit_log WHERE id = :id"), {"id": audit_id})

    with engine.connect() as connection:
        action = connection.execute(
            text("SELECT action FROM audit_log WHERE id = :id"), {"id": audit_id}
        ).scalar_one()
    assert action == "IMMUTABILITY_TEST"
    engine.dispose()
