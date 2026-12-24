"""Deterministic Pillar 2 Analytics Engine (exact integer-paise math, progressive tiers, zero LLM math)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import median
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import decompose_sales_change, paise_to_float
from app.models.access import Outlet
from app.models.decisions import CustomerFeedback
from app.models.ingestion import DailyControlTotal
from app.models.operations import CalendarNote, ItemCostSnapshot, MenuItem, Order, OrderAdjustment, OrderItem
from app.modules.ingestion.reconciler import compute_reconciliation_report


def _resolve_unit_cost(
    cost_map: dict[tuple[UUID, str], list[ItemCostSnapshot]],
    menu_item_id: UUID | None,
    channel: str,
    bdate: date,
) -> ItemCostSnapshot | None:
    """Find the effective-dated cost snapshot for (menu_item_id, channel or 'all') on business_date."""
    if not menu_item_id:
        return None
    for ch in (channel, "all"):
        candidates = cost_map.get((menu_item_id, ch), [])
        for snap in candidates:
            if snap.effective_from <= bdate and (snap.effective_to is None or bdate <= snap.effective_to):
                return snap
    return None


def _day_group(d: date) -> str:
    wd = d.weekday()
    if wd <= 3:
        return "Mon-Thu"
    if wd == 4:
        return "Fri"
    return "Sat-Sun"


def compute_outlet_analytics(
    db: Session,
    *,
    outlet: Outlet,
    window_days: int = 7,
    channel_filter: str | None = None,
) -> dict[str, Any]:
    """Compute full deterministic analytics payload for an outlet over its latest available period."""
    orders = db.scalars(
        select(Order).where(Order.outlet_id == outlet.id).order_by(Order.business_date.asc())
    ).all()
    order_items = db.scalars(select(OrderItem).where(OrderItem.outlet_id == outlet.id)).all()
    daily_controls = db.scalars(
        select(DailyControlTotal).where(DailyControlTotal.outlet_id == outlet.id).order_by(DailyControlTotal.business_date.asc())
    ).all()
    menu_items = db.scalars(select(MenuItem).where(MenuItem.outlet_id == outlet.id)).all()
    cost_snapshots = db.scalars(
        select(ItemCostSnapshot)
        .where(ItemCostSnapshot.outlet_id == outlet.id)
        .order_by(ItemCostSnapshot.effective_from.desc())
    ).all()
    adjustments = db.scalars(select(OrderAdjustment).where(OrderAdjustment.outlet_id == outlet.id)).all()
    feedback_count = len(db.scalars(select(CustomerFeedback.id).where(CustomerFeedback.outlet_id == outlet.id)).all())
    notes = db.scalars(select(CalendarNote).where(CalendarNote.outlet_id == outlet.id)).all()

    items_by_order: dict[UUID, list[OrderItem]] = defaultdict(list)
    for oi in order_items:
        items_by_order[oi.order_id].append(oi)

    menu_by_id = {m.id: m for m in menu_items}
    cost_map: dict[tuple[UUID, str], list[ItemCostSnapshot]] = defaultdict(list)
    for cs in cost_snapshots:
        cost_map[(cs.menu_item_id, cs.channel)].append(cs)

    # Determine available trading calendar
    all_order_dates = sorted({o.business_date for o in orders})
    all_ctrl_dates = sorted({c.business_date for c in daily_controls})
    all_dates = sorted(set(all_order_dates) | set(all_ctrl_dates))

    if not all_dates:
        return {
            "data_tier": "tier_0" if feedback_count > 0 else "empty",
            "period": None,
            "completeness": {
                "trading_days": 0,
                "has_orders": False,
                "has_items": False,
                "has_bill_ids": False,
                "has_timestamps": False,
                "has_channels": False,
                "has_costs": len(cost_snapshots) > 0,
                "cost_coverage_pct": 0.0,
                "feedback_count": feedback_count,
                "unlocked_capabilities": ["feedback"] if feedback_count > 0 else [],
            },
            "reconciliation": compute_reconciliation_report(db, outlet_id=outlet.id),
            "waterfall": None,
            "comparison": None,
            "channels": [],
            "menu_matrix": [],
            "hourly_demand": [],
            "co_purchases": [],
            "daily_series": [],
        }

    period_end = all_dates[-1]
    period_start = period_end - timedelta(days=window_days - 1)
    compare_end = period_start - timedelta(days=1)
    compare_start = compare_end - timedelta(days=window_days - 1)
    menu_window_start = max(all_dates[0], period_end - timedelta(days=29))  # 30-day window for stable menu/hourly analysis

    # Detect data capabilities & progressive tier
    fulfilled_orders = [
        o for o in orders
        if o.status == "fulfilled" and (not channel_filter or channel_filter == "all" or o.channel == channel_filter)
    ]
    has_orders = len(fulfilled_orders) > 0
    has_items = len(order_items) > 0
    has_bill_ids = any(o.external_order_id for o in fulfilled_orders)
    has_timestamps = any(o.order_hour is not None for o in fulfilled_orders)
    known_channels = {o.channel for o in fulfilled_orders if o.channel != "unknown"}
    has_channels = len(known_channels) > 0
    has_costs = len(cost_snapshots) > 0

    # Close totals belong to the entire outlet, never to a single channel.
    outlet_wide = not channel_filter or channel_filter == "all"
    order_dates = set(all_order_dates)

    # Index linked refunds by original_bill_id
    adj_by_bill: dict[str, list[OrderAdjustment]] = defaultdict(list)
    for adj in adjustments:
        if adj.original_bill_id:
            adj_by_bill[adj.original_bill_id].append(adj)

    # Helper to compute waterfall + order stats for any date slice
    def summarize_slice(d_start: date, d_end: date) -> dict[str, Any]:
        slice_orders = [o for o in fulfilled_orders if d_start <= o.business_date <= d_end]
        slice_ctrls = [c for c in daily_controls if d_start <= c.business_date <= d_end]

        # Tier 1 fallback when only DailyControlTotals exist
        if outlet_wide and not slice_orders and slice_ctrls and not any(
            d_start <= d <= d_end for d in order_dates
        ):
            net_paise = sum(c.net_sales_paise or 0 for c in slice_ctrls if c.open_status != "closed")
            bills = sum(c.fulfilled_bills or 0 for c in slice_ctrls if c.open_status != "closed")
            has_cnt = all(c.fulfilled_bills is not None for c in slice_ctrls if c.open_status != "closed")
            return {
                "basis": "daily_summary_only",
                "fulfilled_bills": bills if has_cnt else None,
                "gross_revenue_paise": net_paise,
                "discounts_paise": 0,
                "net_sales_paise": net_paise,
                "refund_adjustments_paise": 0,
                "commissions_paise": 0,
                "realised_revenue_paise": net_paise,
                "covered_net_sales_paise": 0,
                "covered_direct_cost_paise": 0,
                "covered_direct_contribution_paise": 0,
                "cost_coverage_pct": 0.0,
                "aov_paise": (net_paise // bills) if (has_cnt and bills > 0) else None,
                "median_order_paise": None,
                "items_per_order": None,
                "open_days": sum(1 for c in slice_ctrls if c.open_status == "open"),
            }

        gross = sum(o.gross_amount_paise for o in slice_orders)
        discounts = sum(o.discount_amount_paise for o in slice_orders)
        net_sales = sum(o.net_sales_paise for o in slice_orders)
        commissions = sum(o.commission_amount_paise for o in slice_orders)

        # Linked refunds reduce net sales & realised revenue of their original cohort
        refund_paise = 0
        for o in slice_orders:
            if o.external_order_id and o.external_order_id in adj_by_bill:
                for adj in adj_by_bill[o.external_order_id]:
                    if adj.funded_by == "cafe":
                        refund_paise += adj.amount_paise

        net_sales_after_refunds = max(0, net_sales - refund_paise)
        realised = net_sales_after_refunds - commissions

        covered_net = 0
        covered_realised = 0
        covered_cost = 0
        total_item_qty = 0
        bill_totals: list[int] = []

        for o in slice_orders:
            bill_totals.append(o.net_sales_paise)
            for oi in items_by_order.get(o.id, []):
                if oi.is_combo_component:
                    continue
                total_item_qty += oi.qty
                snap = _resolve_unit_cost(cost_map, oi.menu_item_id, o.channel, o.business_date)
                if snap:
                    # Prepared units still consume ingredients even if later refunded
                    unit_cost = snap.total_unit_cost_paise
                    covered_net += oi.line_net_sales_paise
                    covered_realised += oi.line_realised_revenue_paise
                    covered_cost += unit_cost * oi.qty

        # Deduct linked refunds from covered realised revenue when item was costed
        covered_contribution = covered_realised - covered_cost
        coverage_pct = round((covered_net / net_sales * 100.0), 1) if net_sales > 0 else 0.0
        bills_count = len(slice_orders) if has_bill_ids else None
        aov_paise = int(round(net_sales_after_refunds / len(slice_orders))) if (has_bill_ids and slice_orders) else None
        mov_paise = int(median(bill_totals)) if (has_bill_ids and bill_totals) else None
        ipo = round(total_item_qty / len(slice_orders), 2) if (has_bill_ids and slice_orders) else None

        open_days = len({o.business_date for o in slice_orders})
        return {
            "basis": "order_items",
            "fulfilled_bills": bills_count,
            "gross_revenue_paise": gross,
            "discounts_paise": discounts,
            "net_sales_paise": net_sales_after_refunds,
            "refund_adjustments_paise": refund_paise,
            "commissions_paise": commissions,
            "realised_revenue_paise": realised,
            "covered_net_sales_paise": covered_net,
            "covered_direct_cost_paise": covered_cost,
            "covered_direct_contribution_paise": covered_contribution,
            "cost_coverage_pct": coverage_pct,
            "aov_paise": aov_paise,
            "median_order_paise": mov_paise,
            "items_per_order": ipo,
            "open_days": open_days,
        }

    current_summary = summarize_slice(period_start, period_end)
    prior_summary = summarize_slice(compare_start, compare_end)
    month_summary = summarize_slice(menu_window_start, period_end)

    # Determine effective Progressive Data Tier
    cost_cov = month_summary["cost_coverage_pct"]
    if not has_orders and daily_controls:
        data_tier = "tier_1"
    elif has_orders and not has_bill_ids:
        data_tier = "tier_2"
    elif has_orders and has_bill_ids and not has_costs:
        data_tier = "tier_3"
    elif (
        outlet_wide and has_orders and has_costs and outlet.monthly_fixed_expenses_paise
        and current_summary["covered_net_sales_paise"] > 0
        and current_summary["covered_net_sales_paise"] == current_summary["net_sales_paise"]
        and current_summary["refund_adjustments_paise"] == 0
    ):
        data_tier = "tier_4b"
    elif has_orders and has_costs:
        data_tier = "tier_4"
    else:
        data_tier = "tier_0"

    # Estimated Operating Profit strictly gated to Tier 4b (current period fully costed, outlet-wide only)
    est_operating_profit_paise: int | None = None
    if data_tier == "tier_4b" and outlet.monthly_fixed_expenses_paise is not None:
        prorated_fixed = int(round(outlet.monthly_fixed_expenses_paise * (window_days / 30.0)))
        est_operating_profit_paise = current_summary["covered_direct_contribution_paise"] - prorated_fixed

    # Exact Volume vs AOV decomposition for current vs prior matched week
    decomp = decompose_sales_change(
        prior_summary["fulfilled_bills"] or 0,
        prior_summary["net_sales_paise"],
        current_summary["fulfilled_bills"] or 0,
        current_summary["net_sales_paise"],
    )
    net_delta_pct = (
        round((current_summary["net_sales_paise"] - prior_summary["net_sales_paise"]) / prior_summary["net_sales_paise"] * 100.0, 1)
        if prior_summary["net_sales_paise"] > 0
        else None
    )

    # Channel Economics over 30-day window (and current 7-day window)
    channel_orders = [o for o in fulfilled_orders if menu_window_start <= o.business_date <= period_end]
    ch_agg: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "bills": 0,
            "gross_paise": 0,
            "discount_paise": 0,
            "net_paise": 0,
            "commission_paise": 0,
            "realised_paise": 0,
            "covered_net_paise": 0,
            "covered_cost_paise": 0,
            "covered_contrib_paise": 0,
            "has_estimated_comm": False,
        }
    )
    for o in channel_orders:
        c = ch_agg[o.channel]
        c["bills"] += 1
        c["gross_paise"] += o.gross_amount_paise
        c["discount_paise"] += o.discount_amount_paise
        c["net_paise"] += o.net_sales_paise
        c["commission_paise"] += o.commission_amount_paise
        c["realised_paise"] += o.realised_revenue_paise
        if o.commission_is_estimated:
            c["has_estimated_comm"] = True
        for oi in items_by_order.get(o.id, []):
            if oi.is_combo_component:
                continue
            snap = _resolve_unit_cost(cost_map, oi.menu_item_id, o.channel, o.business_date)
            if snap:
                cost = snap.total_unit_cost_paise * oi.qty
                c["covered_net_paise"] += oi.line_net_sales_paise
                c["covered_cost_paise"] += cost
                c["covered_contrib_paise"] += oi.line_realised_revenue_paise - cost

    channels_out = []
    for ch_name, stats in sorted(ch_agg.items(), key=lambda kv: -kv[1]["net_paise"]):
        disc_pct = round(stats["discount_paise"] / stats["gross_paise"] * 100.0, 1) if stats["gross_paise"] > 0 else 0.0
        realisation_pct = round(stats["realised_paise"] / stats["gross_paise"] * 100.0, 1) if stats["gross_paise"] > 0 else 0.0
        cov_pct = round(stats["covered_net_paise"] / stats["net_paise"] * 100.0, 1) if stats["net_paise"] > 0 else 0.0
        contrib_margin_pct = (
            round(stats["covered_contrib_paise"] / stats["covered_net_paise"] * 100.0, 1)
            if stats["covered_net_paise"] > 0
            else None
        )
        channels_out.append(
            {
                "channel": ch_name,
                "fulfilled_bills": stats["bills"] if has_bill_ids else None,
                "gross_revenue_paise": stats["gross_paise"],
                "gross_revenue_inr": paise_to_float(stats["gross_paise"]),
                "discount_paise": stats["discount_paise"],
                "discount_inr": paise_to_float(stats["discount_paise"]),
                "discount_rate_pct": disc_pct,
                "net_sales_paise": stats["net_paise"],
                "net_sales_inr": paise_to_float(stats["net_paise"]),
                "commission_paise": stats["commission_paise"],
                "commission_inr": paise_to_float(stats["commission_paise"]),
                "commission_is_estimated": stats["has_estimated_comm"],
                "realised_revenue_paise": stats["realised_paise"],
                "realised_revenue_inr": paise_to_float(stats["realised_paise"]),
                "realisation_ratio_pct": realisation_pct,
                "covered_contribution_paise": stats["covered_contrib_paise"],
                "covered_contribution_inr": paise_to_float(stats["covered_contrib_paise"]),
                "cost_coverage_pct": cov_pct,
                "contribution_margin_pct": contrib_margin_pct,
                "aov_inr": paise_to_float(int(round(stats["net_paise"] / stats["bills"]))) if (has_bill_ids and stats["bills"] > 0) else None,
            }
        )

    # Menu Engineering Matrix (Category-Normalized Kasavana & Smith + Low/High Cost Sensitivity)
    item_stats: dict[UUID, dict[str, Any]] = defaultdict(
        lambda: {
            "qty": 0,
            "bill_ids": set(),
            "gross_paise": 0,
            "discount_paise": 0,
            "net_paise": 0,
            "realised_paise": 0,
            "cost_paise": 0,
            "low_cost_paise": 0,
            "high_cost_paise": 0,
            "costed_qty": 0,
            "active_days": set(),
            "by_channel": defaultdict(lambda: {"qty": 0, "net_paise": 0, "realised_paise": 0, "cost_paise": 0, "discount_paise": 0, "gross_paise": 0}),
        }
    )

    for o in channel_orders:
        for oi in items_by_order.get(o.id, []):
            if oi.is_combo_component or not oi.menu_item_id:
                continue
            st = item_stats[oi.menu_item_id]
            st["qty"] += oi.qty
            st["bill_ids"].add(o.id)
            st["gross_paise"] += oi.unit_list_price_paise * oi.qty
            st["discount_paise"] += oi.line_discount_paise + oi.allocated_bill_discount_paise
            st["net_paise"] += oi.line_net_sales_paise
            st["realised_paise"] += oi.line_realised_revenue_paise
            st["active_days"].add(o.business_date)

            ch_st = st["by_channel"][o.channel]
            ch_st["qty"] += oi.qty
            ch_st["gross_paise"] += oi.unit_list_price_paise * oi.qty
            ch_st["discount_paise"] += oi.line_discount_paise + oi.allocated_bill_discount_paise
            ch_st["net_paise"] += oi.line_net_sales_paise
            ch_st["realised_paise"] += oi.line_realised_revenue_paise

            snap = _resolve_unit_cost(cost_map, oi.menu_item_id, o.channel, o.business_date)
            if snap:
                u_cost = snap.total_unit_cost_paise
                u_low = snap.lower_total_cost_paise if snap.lower_total_cost_paise is not None else u_cost
                u_high = snap.upper_total_cost_paise if snap.upper_total_cost_paise is not None else u_cost
                st["cost_paise"] += u_cost * oi.qty
                st["low_cost_paise"] += u_low * oi.qty
                st["high_cost_paise"] += u_high * oi.qty
                st["costed_qty"] += oi.qty
                ch_st["cost_paise"] += u_cost * oi.qty

    # Group items by category for normalized menu engineering
    by_category: dict[str, list[UUID]] = defaultdict(list)
    for mid in item_stats:
        mi = menu_by_id.get(mid)
        cat = mi.category if mi else "Uncategorised"
        by_category[cat].append(mid)

    total_eligible_bills = len(channel_orders)
    menu_matrix_out: list[dict[str, Any]] = []

    for cat, mids in by_category.items():
        cat_total_qty = sum(item_stats[m]["qty"] for m in mids)
        costed_mids = [m for m in mids if item_stats[m]["costed_qty"] == item_stats[m]["qty"] and item_stats[m]["qty"] > 0]
        cat_costed_qty = sum(item_stats[m]["qty"] for m in costed_mids)
        cat_total_contrib = sum(item_stats[m]["realised_paise"] - item_stats[m]["cost_paise"] for m in costed_mids)
        wacm_paise = int(round(cat_total_contrib / cat_costed_qty)) if cat_costed_qty > 0 else None

        # Kasavana & Smith 70% rule when >= 4 costed items; simple median fallback otherwise
        if len(costed_mids) >= 4 and cat_total_qty > 0:
            pop_threshold_share = 0.70 / len(mids)
            threshold_method = "kasavana_70_rule"
        elif mids and cat_total_qty > 0:
            pop_threshold_share = median([item_stats[m]["qty"] / cat_total_qty for m in mids])
            threshold_method = "small_category_median"
        else:
            pop_threshold_share = 0.0
            threshold_method = "insufficient"

        for mid in mids:
            mi = menu_by_id[mid]
            st = item_stats[mid]
            qty = st["qty"]
            mix_share = (qty / cat_total_qty) if cat_total_qty > 0 else 0.0
            is_costed = st["costed_qty"] == qty and qty > 0
            avg_realised_price = int(round(st["realised_paise"] / qty)) if qty > 0 else 0
            avg_net_price = int(round(st["net_paise"] / qty)) if qty > 0 else 0
            disc_pct = round(st["discount_paise"] / st["gross_paise"] * 100.0, 1) if st["gross_paise"] > 0 else 0.0

            unit_cm_paise = int(round((st["realised_paise"] - st["cost_paise"]) / qty)) if is_costed else None
            total_cm_paise = (st["realised_paise"] - st["cost_paise"]) if is_costed else None

            # Sensitivity check with lower/upper unit cost bounds
            quadrant = "uncosted"
            owner_label = "Add cost to unlock"
            sensitivity_stable = True
            if is_costed and wacm_paise is not None:
                high_pop = mix_share >= pop_threshold_share
                high_cm = unit_cm_paise >= wacm_paise
                if high_pop and high_cm:
                    quadrant, owner_label = "star", "Top Performer"
                elif high_pop and not high_cm:
                    quadrant, owner_label = "plowhorse", "Popular — Tight Margin"
                elif not high_pop and high_cm:
                    quadrant, owner_label = "puzzle", "Hidden Gem"
                else:
                    quadrant, owner_label = "dog", "Low Return — Review"

                # Check if cost uncertainty flips the margin half
                cm_with_low_cost = int(round((st["realised_paise"] - st["low_cost_paise"]) / qty))
                cm_with_high_cost = int(round((st["realised_paise"] - st["high_cost_paise"]) / qty))
                if (cm_with_low_cost >= wacm_paise) != (cm_with_high_cost >= wacm_paise):
                    sensitivity_stable = False

            ch_breakdown = {}
            for ch_name, cst in st["by_channel"].items():
                ch_unit_cm = int(round((cst["realised_paise"] - cst["cost_paise"]) / cst["qty"])) if (is_costed and cst["qty"] > 0) else None
                ch_disc = round(cst["discount_paise"] / cst["gross_paise"] * 100.0, 1) if cst["gross_paise"] > 0 else 0.0
                ch_breakdown[ch_name] = {
                    "qty": cst["qty"],
                    "net_sales_inr": paise_to_float(cst["net_paise"]),
                    "realised_inr": paise_to_float(cst["realised_paise"]),
                    "discount_pct": ch_disc,
                    "unit_cm_paise": ch_unit_cm,
                    "unit_cm_inr": paise_to_float(ch_unit_cm) if ch_unit_cm is not None else None,
                }

            menu_matrix_out.append(
                {
                    "menu_item_id": str(mid),
                    "item_name": mi.canonical_name,
                    "size_variant": mi.size_variant,
                    "category": cat,
                    "standard_price_inr": paise_to_float(mi.standard_price_paise),
                    "qty_sold": qty,
                    "bill_penetration_pct": round(len(st["bill_ids"]) / total_eligible_bills * 100.0, 1) if (has_bill_ids and total_eligible_bills > 0) else None,
                    "category_mix_pct": round(mix_share * 100.0, 1),
                    "category_pop_threshold_pct": round(pop_threshold_share * 100.0, 1),
                    "threshold_method": threshold_method,
                    "net_sales_paise": st["net_paise"],
                    "net_sales_inr": paise_to_float(st["net_paise"]),
                    "realised_revenue_paise": st["realised_paise"],
                    "realised_revenue_inr": paise_to_float(st["realised_paise"]),
                    "discount_rate_pct": disc_pct,
                    "avg_net_price_inr": paise_to_float(avg_net_price),
                    "avg_realised_price_inr": paise_to_float(avg_realised_price),
                    "is_costed": is_costed,
                    "unit_cm_paise": unit_cm_paise,
                    "unit_cm_inr": paise_to_float(unit_cm_paise) if unit_cm_paise is not None else None,
                    "category_wacm_paise": wacm_paise,
                    "category_wacm_inr": paise_to_float(wacm_paise) if wacm_paise is not None else None,
                    "total_cm_paise": total_cm_paise,
                    "total_cm_inr": paise_to_float(total_cm_paise) if total_cm_paise is not None else None,
                    "quadrant": quadrant,
                    "owner_label": owner_label,
                    "cost_sensitivity_stable": sensitivity_stable,
                    "active_days": len(st["active_days"]),
                    "by_channel": ch_breakdown,
                }
            )

    menu_matrix_out.sort(key=lambda x: -(x["total_cm_paise"] if x["total_cm_paise"] is not None else x["net_sales_paise"]))

    # Open-days-only Hourly & Day-Group Demand
    hourly_out: list[dict[str, Any]] = []
    if has_timestamps:
        open_dates_by_group: dict[str, set[date]] = defaultdict(set)
        bucket_orders: dict[tuple[str, int], int] = defaultdict(int)
        bucket_net: dict[tuple[str, int], int] = defaultdict(int)

        for o in channel_orders:
            grp = _day_group(o.business_date)
            open_dates_by_group[grp].add(o.business_date)
            if o.order_hour is not None:
                bucket_orders[(grp, o.order_hour)] += 1
                bucket_net[(grp, o.order_hour)] += o.net_sales_paise

        total_30d_net = sum(o.net_sales_paise for o in channel_orders) or 1
        hours_seen = sorted({h for _, h in bucket_orders.keys()})
        for grp in ("Mon-Thu", "Fri", "Sat-Sun"):
            open_cnt = len(open_dates_by_group.get(grp, set()))
            if open_cnt == 0:
                continue
            for hr in hours_seen:
                cnt = bucket_orders.get((grp, hr), 0)
                net = bucket_net.get((grp, hr), 0)
                hourly_out.append(
                    {
                        "day_group": grp,
                        "hour": hr,
                        "hour_label": f"{hr:02d}:00",
                        "open_days": open_cnt,
                        "total_orders": cnt,
                        "avg_orders_per_open_hour": round(cnt / open_cnt, 2),
                        "avg_net_sales_per_open_hour_inr": paise_to_float(int(round(net / open_cnt))),
                        "share_of_net_sales_pct": round(net / total_30d_net * 100.0, 2),
                    }
                )

    # Co-purchase attachment check across current vs prior week (e.g., Cold Coffee -> Brownie)
    co_purchases_out: list[dict[str, Any]] = []
    if has_bill_ids:
        def pair_stats(d_start: date, d_end: date) -> tuple[dict[str, int], dict[tuple[str, str], int]]:
            base_counts: dict[str, int] = defaultdict(int)
            pair_counts: dict[tuple[str, str], int] = defaultdict(int)
            for o in fulfilled_orders:
                if not (d_start <= o.business_date <= d_end):
                    continue
                if o.channel not in ("dine_in", "takeaway"):
                    continue
                names = sorted({oi.raw_item_name.strip() for oi in items_by_order.get(o.id, []) if not oi.is_combo_component})
                for n in names:
                    base_counts[n] += 1
                for i in range(len(names)):
                    for j in range(len(names)):
                        if i != j:
                            pair_counts[(names[i], names[j])] += 1
            return base_counts, pair_counts

        curr_base, curr_pairs = pair_stats(period_start, period_end)
        prev_base, prev_pairs = pair_stats(compare_start, compare_end)
        for (anchor, attach), prev_cnt in prev_pairs.items():
            if prev_base[anchor] >= 15 and curr_base[anchor] >= 15 and prev_cnt >= 3:
                prev_rate = round(prev_cnt / prev_base[anchor] * 100.0, 1)
                curr_cnt = curr_pairs.get((anchor, attach), 0)
                curr_rate = round(curr_cnt / curr_base[anchor] * 100.0, 1)
                co_purchases_out.append(
                    {
                        "anchor_item": anchor,
                        "attached_item": attach,
                        "prev_eligible_bills": prev_base[anchor],
                        "prev_attached_bills": prev_cnt,
                        "prev_rate_pct": prev_rate,
                        "curr_eligible_bills": curr_base[anchor],
                        "curr_attached_bills": curr_cnt,
                        "curr_rate_pct": curr_rate,
                        "rate_delta_pp": round(curr_rate - prev_rate, 1),
                    }
                )
        co_purchases_out.sort(key=lambda x: x["rate_delta_pp"])

    # Daily series (last 28 days for compact trend view)
    series_start = max(all_dates[0], period_end - timedelta(days=27))
    daily_net_by_date: dict[date, int] = defaultdict(int)
    daily_bills_by_date: dict[date, int] = defaultdict(int)
    for o in fulfilled_orders:
        if series_start <= o.business_date <= period_end:
            daily_net_by_date[o.business_date] += o.net_sales_paise
            daily_bills_by_date[o.business_date] += 1

    ctrl_by_date = {c.business_date: c for c in daily_controls}
    daily_series = []
    cur = series_start
    while cur <= period_end:
        ctrl = ctrl_by_date.get(cur)
        net_p = daily_net_by_date.get(cur, 0)
        bills = daily_bills_by_date.get(cur, 0) if has_bill_ids else None
        if outlet_wide and cur not in order_dates and ctrl and ctrl.open_status != "closed" and not orders:
            net_p = ctrl.net_sales_paise or 0
            bills = ctrl.fulfilled_bills
        daily_series.append(
            {
                "date": cur.isoformat(),
                "weekday": cur.strftime("%a"),
                "open_status": ctrl.open_status if ctrl else ("open" if net_p > 0 else "unknown"),
                "net_sales_inr": paise_to_float(net_p),
                "fulfilled_bills": bills,
                "note": ctrl.notes if ctrl else "",
            }
        )
        cur += timedelta(days=1)

    unlocked = []
    if feedback_count > 0:
        unlocked.append("feedback")
    if has_orders or daily_controls:
        unlocked.append("sales_trends")
    if has_items:
        unlocked.append("item_mix")
    if has_bill_ids:
        unlocked.append("aov_and_baskets")
    if has_timestamps:
        unlocked.append("hourly_demand")
    if has_channels:
        unlocked.append("channel_economics")
    if has_costs:
        unlocked.append("direct_contribution")
    if data_tier == "tier_4b":
        unlocked.append("estimated_operating_profit")

    reconciliation = compute_reconciliation_report(db, outlet_id=outlet.id, date_start=menu_window_start, date_end=period_end)

    return {
        "data_tier": data_tier,
        "period": {
            "start": period_start.isoformat(),
            "end": period_end.isoformat(),
            "compare_start": compare_start.isoformat(),
            "compare_end": compare_end.isoformat(),
            "menu_window_start": menu_window_start.isoformat(),
            "channel_filter": channel_filter or "all",
        },
        "completeness": {
            "trading_days": len(all_dates),
            "has_orders": has_orders,
            "has_items": has_items,
            "has_bill_ids": has_bill_ids,
            "has_timestamps": has_timestamps,
            "has_channels": has_channels,
            "has_costs": has_costs,
            "cost_coverage_pct": cost_cov,
            "costed_items_count": sum(1 for m in menu_matrix_out if m["is_costed"]),
            "total_active_items_count": len(menu_matrix_out),
            "feedback_count": feedback_count,
            "unlocked_capabilities": unlocked,
            "calendar_notes": [
                {"start": n.start_date.isoformat(), "end": n.end_date.isoformat(), "type": n.note_type, "label": n.label}
                for n in notes
            ],
        },
        "reconciliation": reconciliation,
        "waterfall": {
            "current": {
                **current_summary,
                "gross_revenue_inr": paise_to_float(current_summary["gross_revenue_paise"]),
                "discounts_inr": paise_to_float(current_summary["discounts_paise"]),
                "net_sales_inr": paise_to_float(current_summary["net_sales_paise"]),
                "refund_adjustments_inr": paise_to_float(current_summary["refund_adjustments_paise"]),
                "commissions_inr": paise_to_float(current_summary["commissions_paise"]),
                "realised_revenue_inr": paise_to_float(current_summary["realised_revenue_paise"]),
                "covered_direct_cost_inr": paise_to_float(current_summary["covered_direct_cost_paise"]),
                "covered_direct_contribution_inr": paise_to_float(current_summary["covered_direct_contribution_paise"]),
                "aov_inr": paise_to_float(current_summary["aov_paise"]) if current_summary["aov_paise"] is not None else None,
                "median_order_inr": paise_to_float(current_summary["median_order_paise"]) if current_summary["median_order_paise"] is not None else None,
                "estimated_operating_profit_paise": est_operating_profit_paise,
                "estimated_operating_profit_inr": paise_to_float(est_operating_profit_paise) if est_operating_profit_paise is not None else None,
            },
            "prior": {
                **prior_summary,
                "net_sales_inr": paise_to_float(prior_summary["net_sales_paise"]),
                "realised_revenue_inr": paise_to_float(prior_summary["realised_revenue_paise"]),
                "aov_inr": paise_to_float(prior_summary["aov_paise"]) if prior_summary["aov_paise"] is not None else None,
            },
            "month_30d": {
                **month_summary,
                "net_sales_inr": paise_to_float(month_summary["net_sales_paise"]),
                "realised_revenue_inr": paise_to_float(month_summary["realised_revenue_paise"]),
                "covered_direct_contribution_inr": paise_to_float(month_summary["covered_direct_contribution_paise"]),
            },
        },
        "comparison": {
            "net_sales_delta_paise": current_summary["net_sales_paise"] - prior_summary["net_sales_paise"],
            "net_sales_delta_inr": paise_to_float(current_summary["net_sales_paise"] - prior_summary["net_sales_paise"]),
            "net_sales_delta_pct": net_delta_pct,
            "volume_effect_paise": decomp["volume_effect_paise"],
            "volume_effect_inr": paise_to_float(decomp["volume_effect_paise"]) if decomp["volume_effect_paise"] is not None else None,
            "aov_effect_paise": decomp["aov_effect_paise"],
            "aov_effect_inr": paise_to_float(decomp["aov_effect_paise"]) if decomp["aov_effect_paise"] is not None else None,
        },
        "channels": channels_out,
        "menu_matrix": menu_matrix_out,
        "hourly_demand": hourly_out,
        "co_purchases": co_purchases_out[:8],
        "daily_series": daily_series,
    }
