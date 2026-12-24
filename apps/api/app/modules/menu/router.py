"""Menu catalog, effective-dated non-overlapping cost editor, and human-confirmed alias resolution."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from sqlalchemy import select

from app.core.money import paise_to_float, rupees_to_paise
from app.models.operations import ItemCostSnapshot, MenuItem, MenuItemAlias, OrderItem
from app.modules.auth.deps import TenantContext, get_tenant_context
from app.modules.diagnosis.service import generate_weekly_snapshot
from app.modules.ingestion.parser import normalize_item_key

router = APIRouter(prefix="/api/menu", tags=["menu"])


class CostUpsertRequest(BaseModel):
    channel: str = Field(default="all", pattern=r"^(all|dine_in|takeaway|swiggy|zomato|other_delivery)$")
    effective_from: date = Field(default_factory=lambda: datetime.now(ZoneInfo("Asia/Kolkata")).date())
    ingredient_cost_inr: float = Field(ge=0)
    packaging_cost_inr: float = Field(default=0.0, ge=0)
    other_variable_cost_inr: float = Field(default=0.0, ge=0)
    lower_total_cost_inr: float | None = Field(default=None, ge=0)
    upper_total_cost_inr: float | None = Field(default=None, ge=0)
    category: str | None = None
    cost_source: str = Field(default="owner_estimate", max_length=40)


class AliasMergeRequest(BaseModel):
    source_menu_item_id: UUID
    target_menu_item_id: UUID


@router.get("/items")
def list_menu_items(ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    items = ctx.db.scalars(
        select(MenuItem).where(MenuItem.outlet_id == ctx.outlet.id).order_by(MenuItem.category, MenuItem.canonical_name)
    ).all()
    costs = ctx.db.scalars(
        select(ItemCostSnapshot)
        .where(ItemCostSnapshot.outlet_id == ctx.outlet.id)
        .order_by(ItemCostSnapshot.effective_from.desc())
    ).all()

    costs_by_item: dict[UUID, list[ItemCostSnapshot]] = {}
    for c in costs:
        costs_by_item.setdefault(c.menu_item_id, []).append(c)

    # Suggest potential fuzzy aliases (never auto-merged!)
    alias_suggestions = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a.size_variant.lower() != b.size_variant.lower():
                continue
            score = fuzz.token_sort_ratio(a.canonical_name.lower(), b.canonical_name.lower())
            if score >= 85 and a.canonical_name.lower() != b.canonical_name.lower():
                alias_suggestions.append(
                    {
                        "source_id": str(b.id),
                        "source_name": f"{b.canonical_name} ({b.size_variant})",
                        "target_id": str(a.id),
                        "target_name": f"{a.canonical_name} ({a.size_variant})",
                        "similarity": round(score, 1),
                    }
                )

    return {
        "items": [
            {
                "id": str(m.id),
                "canonical_name": m.canonical_name,
                "size_variant": m.size_variant,
                "category": m.category,
                "standard_price_inr": paise_to_float(m.standard_price_paise),
                "costs": [
                    {
                        "id": str(c.id),
                        "channel": c.channel,
                        "effective_from": c.effective_from.isoformat(),
                        "effective_to": c.effective_to.isoformat() if c.effective_to else None,
                        "ingredient_cost_inr": paise_to_float(c.ingredient_cost_paise),
                        "packaging_cost_inr": paise_to_float(c.packaging_cost_paise),
                        "other_variable_cost_inr": paise_to_float(c.other_variable_cost_paise),
                        "total_unit_cost_inr": paise_to_float(c.total_unit_cost_paise),
                        "lower_total_cost_inr": paise_to_float(c.lower_total_cost_paise) if c.lower_total_cost_paise is not None else None,
                        "upper_total_cost_inr": paise_to_float(c.upper_total_cost_paise) if c.upper_total_cost_paise is not None else None,
                        "cost_source": c.cost_source,
                    }
                    for c in costs_by_item.get(m.id, [])
                ],
            }
            for m in items
        ],
        "alias_suggestions": alias_suggestions[:10],
    }


@router.put("/items/{item_id}/cost")
def upsert_item_cost(
    item_id: UUID,
    payload: CostUpsertRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict:
    """Save non-overlapping effective-dated direct unit cost and refresh weekly snapshot."""
    item = ctx.db.scalars(
        select(MenuItem).where(MenuItem.id == item_id, MenuItem.outlet_id == ctx.outlet.id)
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")

    if payload.category:
        item.category = payload.category.strip()

    ing = rupees_to_paise(payload.ingredient_cost_inr)
    pkg = rupees_to_paise(payload.packaging_cost_inr)
    other = rupees_to_paise(payload.other_variable_cost_inr)
    low = rupees_to_paise(payload.lower_total_cost_inr) if payload.lower_total_cost_inr is not None else None
    high = rupees_to_paise(payload.upper_total_cost_inr) if payload.upper_total_cost_inr is not None else None
    if low is not None and high is not None and low > high:
        raise HTTPException(status_code=400, detail="Lower cost estimate cannot exceed upper cost estimate")

    # Enforce non-overlapping intervals for (menu_item_id, channel)
    existing = ctx.db.scalars(
        select(ItemCostSnapshot).where(
            ItemCostSnapshot.outlet_id == ctx.outlet.id,
            ItemCostSnapshot.menu_item_id == item.id,
            ItemCostSnapshot.channel == payload.channel,
        )
    ).all()

    same_date_snap = None
    for snap in existing:
        if snap.effective_from == payload.effective_from:
            same_date_snap = snap
        elif snap.effective_from < payload.effective_from and (snap.effective_to is None or snap.effective_to >= payload.effective_from):
            snap.effective_to = payload.effective_from - timedelta(days=1)

    next_start = min((s.effective_from for s in existing if s.effective_from > payload.effective_from), default=None)
    if same_date_snap:
        same_date_snap.ingredient_cost_paise = ing
        same_date_snap.packaging_cost_paise = pkg
        same_date_snap.other_variable_cost_paise = other
        same_date_snap.lower_total_cost_paise = low
        same_date_snap.upper_total_cost_paise = high
        same_date_snap.cost_source = payload.cost_source
    else:
        ctx.db.add(
            ItemCostSnapshot(
                tenant_id=ctx.tenant.id,
                outlet_id=ctx.outlet.id,
                menu_item_id=item.id,
                channel=payload.channel,
                effective_from=payload.effective_from,
                effective_to=next_start - timedelta(days=1) if next_start else None,
                ingredient_cost_paise=ing,
                packaging_cost_paise=pkg,
                other_variable_cost_paise=other,
                lower_total_cost_paise=low,
                upper_total_cost_paise=high,
                cost_source=payload.cost_source,
            )
        )

    ctx.db.flush()
    snapshot = generate_weekly_snapshot(ctx.db, tenant=ctx.tenant, outlet=ctx.outlet)
    ctx.db.commit()
    return {
        "updated": True,
        "menu_item_id": str(item.id),
        "total_unit_cost_inr": paise_to_float(ing + pkg + other),
        "snapshot_version": snapshot.version_number if snapshot else None,
    }


@router.post("/aliases/merge")
def merge_menu_alias(payload: AliasMergeRequest, ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    """Confirm merging a raw variant into a canonical menu item (explicit owner action only)."""
    if payload.source_menu_item_id == payload.target_menu_item_id:
        raise HTTPException(status_code=400, detail="Source and target menu items must differ")

    src = ctx.db.scalars(select(MenuItem).where(MenuItem.id == payload.source_menu_item_id, MenuItem.outlet_id == ctx.outlet.id)).first()
    tgt = ctx.db.scalars(select(MenuItem).where(MenuItem.id == payload.target_menu_item_id, MenuItem.outlet_id == ctx.outlet.id)).first()
    if not src or not tgt:
        raise HTTPException(status_code=404, detail="Menu item not found")

    raw_key = normalize_item_key(src.canonical_name, src.size_variant)
    existing_alias = ctx.db.scalars(
        select(MenuItemAlias).where(MenuItemAlias.outlet_id == ctx.outlet.id, MenuItemAlias.raw_name_normalized == raw_key)
    ).first()
    if existing_alias:
        existing_alias.menu_item_id = tgt.id
        existing_alias.confirmed_by_user = True
    else:
        ctx.db.add(
            MenuItemAlias(
                tenant_id=ctx.tenant.id,
                outlet_id=ctx.outlet.id,
                raw_name_normalized=raw_key,
                menu_item_id=tgt.id,
                confirmed_by_user=True,
            )
        )

    # Re-point existing order lines to target canonical item
    lines = ctx.db.scalars(select(OrderItem).where(OrderItem.menu_item_id == src.id)).all()
    for ln in lines:
        ln.menu_item_id = tgt.id
        ln.category = tgt.category
    src.is_active = False
    ctx.db.flush()
    generate_weekly_snapshot(ctx.db, tenant=ctx.tenant, outlet=ctx.outlet)
    ctx.db.commit()
    return {"merged": True, "repointed_order_lines": len(lines)}
