"""Operational models: Menu items, aliases, effective-dated costs, orders, order lines, adjustments, notes."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantScopedMixin, TimestampMixin, utcnow


class MenuItem(Base, TenantScopedMixin, TimestampMixin):
    __tablename__ = "menu_items"
    __table_args__ = (
        UniqueConstraint("tenant_id", "outlet_id", "canonical_name", "size_variant", name="uq_menu_item_outlet_name_var"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_name: Mapped[str] = mapped_column(String(160), nullable=False)
    size_variant: Mapped[str] = mapped_column(String(64), nullable=False, default="Standard")
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="Uncategorised")
    standard_price_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class MenuItemAlias(Base, TenantScopedMixin, TimestampMixin):
    __tablename__ = "menu_item_aliases"
    __table_args__ = (UniqueConstraint("tenant_id", "outlet_id", "raw_name_normalized", name="uq_alias_outlet_raw"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    raw_name_normalized: Mapped[str] = mapped_column(String(200), nullable=False)
    menu_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("menu_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confirmed_by_user: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ItemCostSnapshot(Base, TenantScopedMixin, TimestampMixin):
    """Effective-dated unit costs with optional low/high bounds for quadrant sensitivity testing."""

    __tablename__ = "item_cost_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    menu_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("menu_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="all")  # all | dine_in | takeaway | swiggy | zomato
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    ingredient_cost_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    packaging_cost_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    other_variable_cost_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    lower_total_cost_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    upper_total_cost_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    cost_source: Mapped[str] = mapped_column(String(40), nullable=False, default="owner_estimate")

    @property
    def total_unit_cost_paise(self) -> int:
        return self.ingredient_cost_paise + self.packaging_cost_paise + self.other_variable_cost_paise


class Order(Base, TenantScopedMixin, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("tenant_id", "outlet_id", "idempotency_key", name="uq_order_tenant_idemp"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    upload_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_uploads.id", ondelete="SET NULL"), nullable=True
    )
    external_order_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    business_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    order_time: Mapped[str | None] = mapped_column(String(8), nullable=True)  # HH:MM (24h Asia/Kolkata)
    order_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shift_bucket: Mapped[str | None] = mapped_column(String(24), nullable=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown", index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="fulfilled", index=True)
    discount_funded_by: Mapped[str] = mapped_column(String(24), nullable=False, default="cafe")
    gross_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    discount_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tax_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    commission_amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    commission_is_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    net_sales_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    realised_revenue_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base, TenantScopedMixin):
    __tablename__ = "order_items"
    __table_args__ = (UniqueConstraint("tenant_id", "outlet_id", "idempotency_key", name="uq_order_item_tenant_idemp"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    menu_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("menu_items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    line_ref: Mapped[str] = mapped_column(String(40), nullable=False, default="1")
    raw_item_name: Mapped[str] = mapped_column(String(200), nullable=False)
    size_variant: Mapped[str] = mapped_column(String(64), nullable=False, default="Standard")
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="Uncategorised")
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_list_price_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    line_discount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    allocated_bill_discount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    line_net_sales_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    allocated_commission_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    line_realised_revenue_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_combo_component: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    order: Mapped["Order"] = relationship(back_populates="items")


class OrderAdjustment(Base, TenantScopedMixin):
    """Linked refund/correction event preserving original bill cohort and prepared-unit consumption."""

    __tablename__ = "order_adjustments"
    __table_args__ = (UniqueConstraint("tenant_id", "outlet_id", "adjustment_ref", name="uq_adj_outlet_ref"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    adjustment_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    original_bill_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    original_line_ref: Mapped[str | None] = mapped_column(String(40), nullable=True)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    returned_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    was_prepared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    funded_by: Mapped[str] = mapped_column(String(24), nullable=False, default="cafe")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CalendarNote(Base, TenantScopedMixin):
    __tablename__ = "calendar_notes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    note_type: Mapped[str] = mapped_column(String(32), nullable=False, default="event")  # holiday | weather | stockout | promo | closure
    label: Mapped[str] = mapped_column(String(240), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
