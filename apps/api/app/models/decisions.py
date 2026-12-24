"""Decision & feedback models: First-party customer feedback, immutable analysis snapshots, actions, reports."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantScopedMixin, TimestampMixin, utcnow


class CustomerFeedback(Base, TenantScopedMixin):
    """Permitted, de-identified first-party customer feedback (no scraped platform datasets)."""

    __tablename__ = "customer_feedback"
    __table_args__ = (UniqueConstraint("tenant_id", "outlet_id", "text_sha256", name="uq_feedback_outlet_hash"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="first_party")
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    feedback_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    clean_text: Mapped[str] = mapped_column(Text, nullable=False)
    text_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    language_hint: Mapped[str] = mapped_column(String(24), nullable=False, default="en")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    aspects: Mapped[list["FeedbackAspect"]] = relationship(back_populates="feedback", cascade="all, delete-orphan")


class FeedbackAspect(Base, TenantScopedMixin):
    __tablename__ = "feedback_aspects"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    feedback_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customer_feedback.id", ondelete="CASCADE"), nullable=False, index=True
    )
    aspect: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    sentiment: Mapped[str] = mapped_column(String(16), nullable=False)  # positive | negative | mixed | neutral
    mentioned_item: Mapped[str | None] = mapped_column(String(160), nullable=True)
    quote_span: Mapped[str] = mapped_column(Text, nullable=False)
    extractor_method: Mapped[str] = mapped_column(String(32), nullable=False, default="deterministic")

    feedback: Mapped["CustomerFeedback"] = relationship(back_populates="aspects")


class AnalysisSnapshot(Base, TenantScopedMixin):
    """Immutable versioned analytical snapshot backing each published weekly brief."""

    __tablename__ = "analysis_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    compare_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    compare_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_tier: Mapped[str] = mapped_column(String(16), nullable=False, default="tier_0")
    formula_version: Mapped[str] = mapped_column(String(24), nullable=False, default="v1.0")
    completeness_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    reconciliation_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    metrics_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    actions: Mapped[list["ActionRecommendation"]] = relationship(back_populates="snapshot", cascade="all, delete-orphan")


class ActionRecommendation(Base, TenantScopedMixin, TimestampMixin):
    """One primary decision + up to two supporting observations with full action loop tracking."""

    __tablename__ = "action_recommendations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    signal_code: Mapped[str] = mapped_column(String(64), nullable=False)
    slot: Mapped[str] = mapped_column(String(24), nullable=False, default="primary")  # primary | observation | unlock
    priority_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    confidence: Mapped[str] = mapped_column(String(24), nullable=False, default="Indicative")  # Verified | Indicative | Insufficient
    confidence_reason: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    headline: Mapped[str] = mapped_column(String(240), nullable=False)
    what_happened: Mapped[str] = mapped_column(Text, nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False)
    first_check: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_experiment: Mapped[str] = mapped_column(Text, nullable=False)
    impact_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    impact_min_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    impact_max_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    measurement_plan: Mapped[str] = mapped_column(Text, nullable=False)
    review_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    evidence_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    narrator_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="template")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")  # pending | started | tried | declined | inconclusive | keep | not_relevant
    owner_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    snapshot: Mapped["AnalysisSnapshot"] = relationship(back_populates="actions")


class WeeklyReport(Base, TenantScopedMixin):
    __tablename__ = "weekly_reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outlet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outlets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    pdf_object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    reminder_text: Mapped[str] = mapped_column(Text, nullable=False)
    opt_in_summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
