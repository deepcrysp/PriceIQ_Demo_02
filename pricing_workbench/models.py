"""SQLAlchemy schema for the Pricing Workbench.

Money is stored as integer cents. Percentages are stored as Numeric values in
percentage points (e.g. 25.000 means 25%). All demo seed rows are marked synthetic.
"""
from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer,
    JSON, BigInteger, Numeric, String, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Rep(Base):
    __tablename__ = "reps"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    data_origin: Mapped[str] = mapped_column(String(20), nullable=False, server_default="synthetic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (CheckConstraint("data_origin IN ('synthetic','imported','sap')", name="ck_reps_data_origin"),)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    rep_id: Mapped[int | None] = mapped_column(ForeignKey("reps.id", ondelete="SET NULL"), index=True)
    bracket_pct: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, server_default="0")
    data_origin: Mapped[str] = mapped_column(String(20), nullable=False, server_default="synthetic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (
        CheckConstraint("bracket_pct >= 0 AND bracket_pct < 100", name="ck_customers_bracket_pct"),
        CheckConstraint("data_origin IN ('synthetic','imported','sap')", name="ck_customers_data_origin"),
        Index("ix_customers_rep_name", "rep_id", "name"),
    )


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    line: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    sheen: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    size_suffix: Mapped[str] = mapped_column(String(40), nullable=False, server_default="")
    retail_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    cost_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    expo_price_cents: Mapped[int | None] = mapped_column(BigInteger)
    data_origin: Mapped[str] = mapped_column(String(20), nullable=False, server_default="synthetic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (
        CheckConstraint("retail_cents >= 0 AND cost_cents >= 0", name="ck_materials_nonnegative_money"),
        CheckConstraint("expo_price_cents IS NULL OR expo_price_cents >= 0", name="ck_materials_expo_nonnegative"),
        CheckConstraint("data_origin IN ('synthetic','imported','sap')", name="ck_materials_data_origin"),
        Index("ix_materials_line_sheen", "line", "sheen"),
    )


class Agreement(Base):
    __tablename__ = "agreements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    price_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    valid_from: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    condition_no: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    data_origin: Mapped[str] = mapped_column(String(20), nullable=False, server_default="synthetic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (
        CheckConstraint("price_cents >= 0", name="ck_agreements_price_nonnegative"),
        CheckConstraint("valid_to >= valid_from", name="ck_agreements_validity_order"),
        CheckConstraint("data_origin IN ('synthetic','imported','sap')", name="ck_agreements_data_origin"),
        Index("ix_agreements_customer_valid_to", "customer_id", "valid_to"),
        Index("ix_agreements_material_unit_valid_to", "material_id", "unit", "valid_to"),
        Index("ix_agreements_valid_to", "valid_to"),
        Index("ix_agreements_customer_material_dates", "customer_id", "material_id", "valid_from", "valid_to"),
    )


class SecondaryDiscount(Base):
    __tablename__ = "secondary_discounts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"), nullable=False)
    pct: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False)
    type: Mapped[str] = mapped_column(String(4), nullable=False)
    data_origin: Mapped[str] = mapped_column(String(20), nullable=False, server_default="synthetic")
    __table_args__ = (
        CheckConstraint("pct >= 0 AND pct < 100", name="ck_secondary_discounts_pct"),
        CheckConstraint("type IN ('ZPRA','ZPRP')", name="ck_secondary_discounts_type"),
        CheckConstraint("data_origin IN ('synthetic','imported','sap')", name="ck_secondary_discounts_data_origin"),
        UniqueConstraint("customer_id", "material_id", "type", name="uq_secondary_discount_customer_material_type"),
        Index("ix_secondary_discounts_material_customer", "material_id", "customer_id"),
    )


class Hold(Base):
    __tablename__ = "holds"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope: Mapped[str] = mapped_column(String(12), nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), nullable=False)
    material_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id", ondelete="CASCADE"))
    line: Mapped[str | None] = mapped_column(String(80))
    held_by_type: Mapped[str] = mapped_column(String(24), nullable=False)
    held_by_name: Mapped[str] = mapped_column(String(160), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    reference: Mapped[str | None] = mapped_column(String(200))
    start: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    end: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="Active")
    data_origin: Mapped[str] = mapped_column(String(20), nullable=False, server_default="synthetic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (
        CheckConstraint("scope IN ('agreement','line','customer')", name="ck_holds_scope"),
        CheckConstraint("held_by_type IN ('Sales Rep','District Manager')", name="ck_holds_held_by_type"),
        CheckConstraint("status IN ('Active','Released')", name="ck_holds_status"),
        CheckConstraint("end >= start", name="ck_holds_date_order"),
        CheckConstraint("(scope = 'agreement' AND material_id IS NOT NULL) OR (scope = 'line' AND line IS NOT NULL) OR (scope = 'customer')", name="ck_holds_scope_target"),
        CheckConstraint("data_origin IN ('synthetic','imported','sap')", name="ck_holds_data_origin"),
        Index("ix_holds_status_end_customer", "status", "end", "customer_id"),
        Index("ix_holds_material_line", "material_id", "line"),
    )


class Batch(Base):
    __tablename__ = "batches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="Draft")
    action: Mapped[str] = mapped_column(String(12), nullable=False)
    params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    __table_args__ = (
        CheckConstraint("status IN ('Draft','Submitted','Approved','Rejected','Posted')", name="ck_batches_status"),
        CheckConstraint("action IN ('extend','increase')", name="ck_batches_action"),
        Index("ix_batches_status_created_at", "status", "created_at"),
        Index("ix_batches_created_by", "created_by"),
    )


class BatchLine(Base):
    __tablename__ = "batch_lines"
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id", ondelete="CASCADE"), primary_key=True)
    agreement_id: Mapped[int] = mapped_column(ForeignKey("agreements.id", ondelete="RESTRICT"), primary_key=True)
    old_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    new_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    old_valid_to: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    new_valid_to: Mapped[datetime.date | None] = mapped_column(Date)
    new_valid_from: Mapped[datetime.date | None] = mapped_column(Date)
    flags_mask: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    review_status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="Pending")
    __table_args__ = (
        CheckConstraint("old_price >= 0 AND new_price >= 0", name="ck_batch_lines_nonnegative_price"),
        CheckConstraint("flags_mask >= 0 AND flags_mask <= 65535", name="ck_batch_lines_flags_mask"),
        CheckConstraint("review_status IN ('Pending','Acknowledged','Blocked','Approved','Rejected')", name="ck_batch_lines_review_status"),
        Index("ix_batch_lines_agreement", "agreement_id"),
    )


class Setting(Base):
    __tablename__ = "settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    min_margin: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, server_default="25")
    max_disc: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, server_default="45")
    max_stack: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, server_default="50")
    peer_var: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, server_default="50")
    ratio_lo: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, server_default="4.0")
    ratio_hi: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, server_default="5.5")
    allow_zpra: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    allow_zprp: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    check_retail: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    check_bracket: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    opp_gap: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False, server_default="15")
    updated_by: Mapped[str | None] = mapped_column(String(200))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_settings_singleton"),
        CheckConstraint("min_margin >= 0 AND min_margin < 100", name="ck_settings_min_margin"),
        CheckConstraint("max_disc >= 0 AND max_disc < 100 AND max_stack >= 0 AND max_stack < 100", name="ck_settings_discount_limits"),
        CheckConstraint("peer_var >= 0 AND ratio_lo > 0 AND ratio_hi >= ratio_lo", name="ck_settings_peer_ratio"),
        CheckConstraint("opp_gap >= 0 AND opp_gap < 100", name="ck_settings_opp_gap"),
    )


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    user: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    detail: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    __table_args__ = (Index("ix_audit_log_user_ts", "user", "ts"), Index("ix_audit_log_action_ts", "action", "ts"))
