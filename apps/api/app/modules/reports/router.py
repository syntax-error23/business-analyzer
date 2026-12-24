"""Weekly PDF download and privacy-safe reminder export routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select

from app.core.storage import storage
from app.models.decisions import WeeklyReport
from app.modules.auth.deps import TenantContext, get_tenant_context

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/latest/pdf")
def download_latest_pdf(ctx: TenantContext = Depends(get_tenant_context)) -> Response:
    report = ctx.db.scalars(
        select(WeeklyReport)
        .where(WeeklyReport.outlet_id == ctx.outlet.id)
        .order_by(WeeklyReport.created_at.desc())
    ).first()
    if not report or not report.pdf_object_key:
        raise HTTPException(status_code=404, detail="No weekly PDF brief generated yet")

    try:
        pdf_bytes = storage.read_bytes(ctx.tenant.id, report.pdf_object_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Stored PDF brief not found") from exc

    filename = f"weekly_brief_{report.period_end.isoformat()}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{report_id}/pdf")
def download_report_pdf(report_id: UUID, ctx: TenantContext = Depends(get_tenant_context)) -> Response:
    report = ctx.db.scalars(
        select(WeeklyReport).where(WeeklyReport.id == report_id, WeeklyReport.outlet_id == ctx.outlet.id)
    ).first()
    if not report or not report.pdf_object_key:
        raise HTTPException(status_code=404, detail="Report not found")
    pdf_bytes = storage.read_bytes(ctx.tenant.id, report.pdf_object_key)
    filename = f"weekly_brief_{report.period_end.isoformat()}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
