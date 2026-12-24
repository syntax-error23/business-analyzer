"""Weekly Business Brief ('This week') and Action Tracking endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.models.decisions import ActionRecommendation, AnalysisSnapshot, WeeklyReport
from app.models.ingestion import DataUpload
from app.modules.auth.deps import TenantContext, get_tenant_context
from app.modules.diagnosis.service import _serialize_action, generate_weekly_snapshot

router = APIRouter(prefix="/api/diagnosis", tags=["diagnosis"])


class ActionStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(pending|started|tried|declined|inconclusive|keep|not_relevant)$")
    owner_notes: str | None = Field(default=None, max_length=600)


@router.get("/this-week")
def get_this_week_brief(ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    """Return the verified 'This week' reading surface: previous action, 1 primary decision, 2 observations, vitals."""
    snapshot = ctx.db.scalars(
        select(AnalysisSnapshot)
        .where(AnalysisSnapshot.outlet_id == ctx.outlet.id)
        .order_by(AnalysisSnapshot.version_number.desc())
    ).first()

    if not snapshot:
        # Attempt on-demand generation if data already exists
        snapshot = generate_weekly_snapshot(ctx.db, tenant=ctx.tenant, outlet=ctx.outlet)
        if snapshot:
            ctx.db.commit()

    last_upload = ctx.db.scalars(
        select(DataUpload)
        .where(DataUpload.outlet_id == ctx.outlet.id)
        .order_by(DataUpload.created_at.desc())
    ).first()

    if not snapshot:
        return {
            "has_data": False,
            "outlet": {
                "id": str(ctx.outlet.id),
                "name": ctx.outlet.name,
                "tax_basis": ctx.outlet.tax_basis,
                "ai_processing_consented": ctx.tenant.ai_processing_consented,
            },
            "last_upload": None,
            "snapshot": None,
            "previous_action": None,
            "primary_action": None,
            "observations": [],
            "action_history": [],
            "report": None,
        }

    actions = ctx.db.scalars(
        select(ActionRecommendation)
        .where(ActionRecommendation.snapshot_id == snapshot.id)
        .order_by(ActionRecommendation.priority_rank.asc())
    ).all()

    primary = next((_serialize_action(a) for a in actions if a.slot == "primary"), None)
    observations = [_serialize_action(a) for a in actions if a.slot != "primary"][:2]

    # Action history from earlier snapshots or updated tests
    history_rows = ctx.db.scalars(
        select(ActionRecommendation)
        .where(
            ActionRecommendation.outlet_id == ctx.outlet.id,
            ActionRecommendation.status != "pending",
        )
        .order_by(ActionRecommendation.updated_at.desc())
        .limit(10)
    ).all()
    action_history = [_serialize_action(a) for a in history_rows]
    previous_action = next(
        (
            a for a in action_history
            if a["slot"] == "primary" and a["status"] in ("started", "tried")
            and (not primary or a["id"] != primary["id"])
        ),
        None,
    )

    report = ctx.db.scalars(
        select(WeeklyReport)
        .where(WeeklyReport.snapshot_id == snapshot.id)
        .order_by(WeeklyReport.created_at.desc())
    ).first()

    metrics = snapshot.metrics_json or {}
    return {
        "has_data": True,
        "outlet": {
            "id": str(ctx.outlet.id),
            "name": ctx.outlet.name,
            "tax_basis": ctx.outlet.tax_basis,
            "ai_processing_consented": ctx.tenant.ai_processing_consented,
        },
        "last_upload": (
            {
                "filename": last_upload.filename,
                "status": last_upload.status,
                "uploaded_at": last_upload.created_at.isoformat(),
                "date_max": last_upload.date_max.isoformat() if last_upload.date_max else None,
            }
            if last_upload
            else None
        ),
        "snapshot": {
            "id": str(snapshot.id),
            "version_number": snapshot.version_number,
            "period_start": snapshot.period_start.isoformat(),
            "period_end": snapshot.period_end.isoformat(),
            "compare_start": snapshot.compare_start.isoformat() if snapshot.compare_start else None,
            "compare_end": snapshot.compare_end.isoformat() if snapshot.compare_end else None,
            "data_tier": snapshot.data_tier,
            "completeness": snapshot.completeness_json,
            "reconciliation": snapshot.reconciliation_json,
            "waterfall": metrics.get("waterfall"),
            "comparison": metrics.get("comparison"),
            "daily_series": metrics.get("daily_series", []),
            "channels": metrics.get("channels", []),
            "created_at": snapshot.created_at.isoformat(),
        },
        "previous_action": previous_action,
        "primary_action": primary,
        "observations": observations,
        "action_history": action_history,
        "report": (
            {
                "id": str(report.id),
                "reminder_text": report.reminder_text,
                "opt_in_summary_text": report.opt_in_summary_text,
                "has_pdf": bool(report.pdf_object_key),
            }
            if report
            else None
        ),
    }


@router.post("/recompute")
def recompute_weekly_brief(ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    snapshot = generate_weekly_snapshot(ctx.db, tenant=ctx.tenant, outlet=ctx.outlet)
    ctx.db.commit()
    if not snapshot:
        raise HTTPException(status_code=400, detail="No sales data uploaded yet to compute a weekly brief")
    return {"version_number": snapshot.version_number, "snapshot_id": str(snapshot.id)}


@router.patch("/actions/{action_id}")
def update_action_status(
    action_id: UUID,
    payload: ActionStatusUpdate,
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict:
    rec = ctx.db.scalars(
        select(ActionRecommendation).where(
            ActionRecommendation.id == action_id,
            ActionRecommendation.outlet_id == ctx.outlet.id,
        )
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    rec.status = payload.status
    if payload.owner_notes is not None:
        rec.owner_notes = payload.owner_notes.strip() or None
    ctx.db.commit()
    return _serialize_action(rec)
