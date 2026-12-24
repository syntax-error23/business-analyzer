"""Ingestion, mapping, reconciliation control totals, and Postgres job queue models."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantScopedMixin, TimestampMixin, utcnow


class UploadMapping(Base, TenantScopedMixin, TimestampMixin):
    __tablename__ = "upload_mappings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)  # pilot_workbook | pos_sales | daily_summary
    header_signature: Mapped[str] = mapped_column(String(128), nullable=False)
    tax_basis: Mapped[str] = mapped_column(String(20), nullable=False, default="exclusive")
    column_map_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class DataUpload(Base, TenantScopedMixin, TimestampMixin):
    __tablename__ = "data_uploads"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)  # pilot_workbook | pos_sales | daily_summary | feedback
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="staged")  # staged | queued | processing | verified | warning | failed
    raw_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    date_min: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_max: Mapped[date | None] = mapped_column(Date, nullable=True)
    rows_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_imported: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_skipped_dupe: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_errored: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pii_columns_dropped_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    reconciliation_summary_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UploadRowError(Base, TenantScopedMixin):
    __tablename__ = "upload_row_errors"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    upload_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_uploads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sheet_name: Mapped[str] = mapped_column(String(64), nullable=False, default="Sales")
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    error_detail: Mapped[str] = mapped_column(Text, nullable=False)
    sanitized_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DailyControlTotal(Base, TenantScopedMixin, TimestampMixin):
    """Summary-only trading-day control totals kept strictly separate from transaction lines.

    Prevents double counting while enabling same-basis daily reconciliation against POS close reports.
    Also supports Tier 1 daily-summary-only cafés cleanly.
    """

    __tablename__ = "daily_control_totals"
    __table_args__ = (UniqueConstraint("tenant_id", "outlet_id", "business_date", name="uq_daily_control_outlet_date"),)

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
    business_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    open_status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")  # open | closed | unknown
    net_sales_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    fulfilled_bills: Mapped[int | None] = mapped_column(Integer, nullable=True)
    open_time: Mapped[str | None] = mapped_column(String(8), nullable=True)
    close_time: Mapped[str | None] = mapped_column(String(8), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class BackgroundJob(Base, TenantScopedMixin, TimestampMixin):
    """Durable PostgreSQL job table processed via SELECT ... FOR UPDATE SKIP LOCKED."""

    __tablename__ = "background_jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)  # recompute_analysis | extract_feedback | purge_raw_files
    payload_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)  # queued | running | completed | failed
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
