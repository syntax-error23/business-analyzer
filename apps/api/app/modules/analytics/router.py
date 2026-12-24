"""Sales, channel economics, menu profitability matrix, and reconciliation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.modules.analytics.engine import compute_outlet_analytics
from app.modules.auth.deps import TenantContext, get_tenant_context
from app.modules.feedback.extractor import summarize_feedback

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/sales-menu")
def get_sales_menu_analytics(
    window_days: int = Query(default=7, ge=7, le=30),
    channel: str = Query(default="all"),
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict:
    """Return full Pillar 2 analytics + reconciliation bridge + optional first-party feedback summary."""
    data = compute_outlet_analytics(
        ctx.db,
        outlet=ctx.outlet,
        window_days=window_days,
        channel_filter=None if channel == "all" else channel,
    )
    data["feedback_summary"] = summarize_feedback(ctx.db, outlet_id=ctx.outlet.id)
    data["outlet"] = {
        "id": str(ctx.outlet.id),
        "name": ctx.outlet.name,
        "tax_basis": ctx.outlet.tax_basis,
        "business_day_cutoff": ctx.outlet.business_day_cutoff,
    }
    return data
