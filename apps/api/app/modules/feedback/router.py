"""Optional first-party customer feedback import and summary routes."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.modules.auth.deps import TenantContext, get_tenant_context
from app.modules.diagnosis.service import generate_weekly_snapshot
from app.modules.feedback.extractor import ingest_feedback_batch, summarize_feedback

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


class FeedbackEntry(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    rating: int | None = Field(default=None, ge=1, le=5)
    feedback_date: date | None = None
    source: str = Field(default="first_party", max_length=32)
    language_hint: str = Field(default="en", max_length=24)


class FeedbackBatchRequest(BaseModel):
    entries: list[FeedbackEntry] = Field(min_length=1, max_length=200)


@router.get("/summary")
def get_feedback_summary(ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    return summarize_feedback(ctx.db, outlet_id=ctx.outlet.id)


@router.post("/import", status_code=201)
def import_feedback(payload: FeedbackBatchRequest, ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    res = ingest_feedback_batch(
        ctx.db,
        tenant_id=ctx.tenant.id,
        outlet_id=ctx.outlet.id,
        items=[e.model_dump() for e in payload.entries],
        ai_consented=ctx.tenant.ai_processing_consented,
    )
    if res["imported"] > 0:
        generate_weekly_snapshot(ctx.db, tenant=ctx.tenant, outlet=ctx.outlet)
    ctx.db.commit()
    return {**res, "summary": summarize_feedback(ctx.db, outlet_id=ctx.outlet.id)}
