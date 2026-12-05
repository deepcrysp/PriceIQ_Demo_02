"""Create the Pricing Workbench relational schema.

Revision ID: 0001_pricing_workbench
Revises: None
"""
from alembic import op
from pricing_workbench.models import Base

revision = "0001_pricing_workbench"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Initial schema is defined in SQLAlchemy metadata. Later changes must be
    # explicit Alembic revisions; autogenerate is enabled in env.py.
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        op.execute("""
        CREATE OR REPLACE FUNCTION pricing_workbench_audit_log_immutable()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_log is append-only; UPDATE and DELETE are prohibited';
        END;
        $$ LANGUAGE plpgsql;
        """)
        op.execute("""
        CREATE TRIGGER trg_audit_log_immutable
        BEFORE UPDATE OR DELETE ON audit_log
        FOR EACH ROW EXECUTE FUNCTION pricing_workbench_audit_log_immutable();
        """)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_audit_log_immutable ON audit_log")
        op.execute("DROP FUNCTION IF EXISTS pricing_workbench_audit_log_immutable()")
    Base.metadata.drop_all(bind=bind, checkfirst=True)
