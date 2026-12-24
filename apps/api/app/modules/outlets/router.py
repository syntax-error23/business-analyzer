"""Outlet configuration, channel defaults, consent settings, calendar notes, and full data deletion."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.core.money import paise_to_float, rupees_to_paise
from app.core.storage import storage
from app.models.access import ConsentRecord
from app.models.decisions import ActionRecommendation, AnalysisSnapshot, CustomerFeedback, WeeklyReport
from app.models.ingestion import DailyControlTotal, DataUpload, UploadMapping
from app.models.operations import CalendarNote, ItemCostSnapshot, MenuItem, Order, OrderAdjustment
from app.modules.auth.deps import TenantContext, get_tenant_context

router = APIRouter(prefix="/api/outlet", tags=["outlet"])


class OutletSettingsUpdate(BaseModel):
    outlet_name: str | None = Field(default=None, min_length=2, max_length=160)
    business_day_cutoff: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    tax_basis: str | None = Field(default=None, pattern=r"^(exclusive|inclusive)$")
    gst_rate_pct: float | None = Field(default=None, ge=0, le=28)
    prices_include_packaging: bool | None = None
    operating_hours_json: dict | None = None
    channel_defaults_json: dict | None = None
    monthly_fixed_expenses_inr: float | None = Field(default=None, ge=0)
    raw_file_retention_days: int | None = Field(default=None, ge=0, le=30)
    ai_processing_consented: bool | None = None
    preferred_language: str | None = Field(default=None, pattern=r"^(en|te|hi)$")


class CalendarNoteCreate(BaseModel):
    start_date: date
    end_date: date
    note_type: str = Field(default="event", pattern=r"^(holiday|weather|stockout|promo|closure|event)$")
    label: str = Field(min_length=2, max_length=240)


@router.get("/settings")
def get_settings_endpoint(ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    notes = ctx.db.scalars(
        select(CalendarNote).where(CalendarNote.outlet_id == ctx.outlet.id).order_by(CalendarNote.start_date.desc()).limit(25)
    ).all()
    return {
        "tenant_id": str(ctx.tenant.id),
        "tenant_name": ctx.tenant.name,
        "city": ctx.tenant.city,
        "neighborhood": ctx.tenant.neighborhood,
        "raw_file_retention_days": ctx.tenant.raw_file_retention_days,
        "ai_processing_consented": ctx.tenant.ai_processing_consented,
        "preferred_language": ctx.tenant.preferred_language,
        "outlet_id": str(ctx.outlet.id),
        "outlet_name": ctx.outlet.name,
        "timezone": ctx.outlet.timezone,
        "business_day_cutoff": ctx.outlet.business_day_cutoff,
        "tax_basis": ctx.outlet.tax_basis,
        "gst_rate_pct": ctx.outlet.gst_rate_bps / 100.0,
        "prices_include_packaging": ctx.outlet.prices_include_packaging,
        "operating_hours_json": ctx.outlet.operating_hours_json,
        "channel_defaults_json": ctx.outlet.channel_defaults_json,
        "monthly_fixed_expenses_inr": (
            paise_to_float(ctx.outlet.monthly_fixed_expenses_paise)
            if ctx.outlet.monthly_fixed_expenses_paise is not None
            else None
        ),
        "calendar_notes": [
            {
                "id": str(n.id),
                "start_date": n.start_date.isoformat(),
                "end_date": n.end_date.isoformat(),
                "note_type": n.note_type,
                "label": n.label,
            }
            for n in notes
        ],
    }


@router.patch("/settings")
def update_settings_endpoint(payload: OutletSettingsUpdate, ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    if payload.outlet_name is not None:
        ctx.outlet.name = payload.outlet_name.strip()
    if payload.business_day_cutoff is not None:
        ctx.outlet.business_day_cutoff = payload.business_day_cutoff
    if payload.tax_basis is not None:
        ctx.outlet.tax_basis = payload.tax_basis
    if payload.gst_rate_pct is not None:
        ctx.outlet.gst_rate_bps = int(round(payload.gst_rate_pct * 100))
    if payload.prices_include_packaging is not None:
        ctx.outlet.prices_include_packaging = payload.prices_include_packaging
    if payload.operating_hours_json is not None:
        ctx.outlet.operating_hours_json = payload.operating_hours_json
    if payload.channel_defaults_json is not None:
        ctx.outlet.channel_defaults_json = payload.channel_defaults_json
    if "monthly_fixed_expenses_inr" in payload.model_fields_set:
        amount = payload.monthly_fixed_expenses_inr
        ctx.outlet.monthly_fixed_expenses_paise = rupees_to_paise(amount) if amount is not None else None
    if payload.raw_file_retention_days is not None:
        ctx.tenant.raw_file_retention_days = payload.raw_file_retention_days
    if payload.preferred_language is not None:
        ctx.tenant.preferred_language = payload.preferred_language
    if payload.ai_processing_consented is not None and payload.ai_processing_consented != ctx.tenant.ai_processing_consented:
        ctx.tenant.ai_processing_consented = payload.ai_processing_consented
        ctx.db.add(
            ConsentRecord(
                tenant_id=ctx.tenant.id,
                consent_type="ai_processing",
                granted=payload.ai_processing_consented,
                recorded_by_user_id=ctx.user.id,
                notes="Updated via outlet privacy settings",
            )
        )
    ctx.db.commit()
    return get_settings_endpoint(ctx)


@router.post("/calendar-notes", status_code=201)
def add_calendar_note(payload: CalendarNoteCreate, ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date cannot be earlier than start date")
    note = CalendarNote(
        tenant_id=ctx.tenant.id,
        outlet_id=ctx.outlet.id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        note_type=payload.note_type,
        label=payload.label.strip(),
    )
    ctx.db.add(note)
    ctx.db.commit()
    return {"id": str(note.id), "label": note.label}


@router.delete("/data-purge")
def delete_all_business_data(ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    """Hard-delete all uploaded sales, costs, reviews, snapshots, reports, and raw files for this tenant."""
    if ctx.membership.role != "owner":
        raise HTTPException(status_code=403, detail="Only workspace owners may purge all business data")

    for model in (
        WeeklyReport,
        ActionRecommendation,
        AnalysisSnapshot,
        CustomerFeedback,
        OrderAdjustment,
        Order,
        ItemCostSnapshot,
        MenuItem,
        DailyControlTotal,
        DataUpload,
        UploadMapping,
        CalendarNote,
    ):
        ctx.db.execute(delete(model).where(model.tenant_id == ctx.tenant.id))

    ctx.db.commit()
    storage.purge_tenant(ctx.tenant.id)
    return {"purged": True, "message": "All structured business data, reports, and uploaded raw files have been deleted."}
