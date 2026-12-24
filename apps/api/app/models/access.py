"""Access models: Tenant (business), Outlet, User, Membership, and explicit Consent records."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantScopedMixin, TimestampMixin, utcnow


class Tenant(Base, TimestampMixin):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    business_type: Mapped[str] = mapped_column(String(40), nullable=False, default="cafe")
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="Hyderabad")
    neighborhood: Mapped[str] = mapped_column(String(120), nullable=False, default="Kompally")
    raw_file_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    ai_processing_consented: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    benchmark_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    preferred_language: Mapped[str] = mapped_column(String(20), nullable=False, default="en")

    outlets: Mapped[list["Outlet"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")


class Outlet(Base, TenantScopedMixin, TimestampMixin):
    __tablename__ = "outlets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    business_day_cutoff: Mapped[str] = mapped_column(String(8), nullable=False, default="04:00")
    tax_basis: Mapped[str] = mapped_column(String(20), nullable=False, default="exclusive")
    gst_rate_bps: Mapped[int] = mapped_column(Integer, nullable=False, default=500)  # 5.00% = 500 bps
    prices_include_packaging: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    operating_hours_json: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: {
            "weekday": {"open": "09:00", "close": "22:30"},
            "weekend": {"open": "09:00", "close": "23:30"},
        },
    )
    channel_defaults_json: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: {
            "dine_in": {"commission_pct": 0.0, "default_packaging_paise": 0},
            "takeaway": {"commission_pct": 0.0, "default_packaging_paise": 1000},
            "swiggy": {"commission_pct": 22.0, "default_packaging_paise": 1500},
            "zomato": {"commission_pct": 23.0, "default_packaging_paise": 1500},
            "other_delivery": {"commission_pct": 18.0, "default_packaging_paise": 1500},
        },
    )
    monthly_fixed_expenses_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    tenant: Mapped["Tenant"] = relationship(back_populates="outlets")


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TenantMembership(Base, TimestampMixin):
    __tablename__ = "tenant_memberships"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_membership_tenant_user"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="owner")  # owner | manager | analyst


class ConsentRecord(Base, TenantScopedMixin):
    __tablename__ = "consent_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    consent_type: Mapped[str] = mapped_column(String(64), nullable=False)  # pilot_data | ai_processing | reminder_channel
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recorded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
