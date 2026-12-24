"""Same-basis daily reconciliation against outlet Daily Control Totals (POS close reports)."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.money import format_inr, paise_to_float
from app.models.ingestion import DailyControlTotal
from app.models.operations import Order, OrderAdjustment


def compute_reconciliation_report(
    db: Session,
    *,
    outlet_id: UUID,
    date_start: date | None = None,
    date_end: date | None = None,
) -> dict:
    """Compare fulfilled order net sales and bill counts against DailyControlTotal per trading day."""
    ctrl_stmt = select(DailyControlTotal).where(DailyControlTotal.outlet_id == outlet_id)
    ord_stmt = select(
        Order.business_date,
        func.count(Order.id).filter(Order.status == "fulfilled").label("fulfilled_bills"),
        func.coalesce(func.sum(Order.net_sales_paise).filter(Order.status == "fulfilled"), 0).label("fulfilled_net_paise"),
        func.count(Order.id).filter(Order.status != "fulfilled").label("excluded_bills"),
        func.coalesce(func.sum(Order.net_sales_paise).filter(Order.status != "fulfilled"), 0).label("excluded_net_paise"),
    ).where(Order.outlet_id == outlet_id).group_by(Order.business_date)

    if date_start:
        ctrl_stmt = ctrl_stmt.where(DailyControlTotal.business_date >= date_start)
        ord_stmt = ord_stmt.where(Order.business_date >= date_start)
    if date_end:
        ctrl_stmt = ctrl_stmt.where(DailyControlTotal.business_date <= date_end)
        ord_stmt = ord_stmt.where(Order.business_date <= date_end)

    controls = {c.business_date: c for c in db.scalars(ctrl_stmt).all()}
    order_days = {row.business_date: row for row in db.execute(ord_stmt).all()}

    adj_stmt = select(OrderAdjustment).where(OrderAdjustment.outlet_id == outlet_id)
    if date_start:
        adj_stmt = adj_stmt.where(OrderAdjustment.transaction_date >= date_start)
    if date_end:
        adj_stmt = adj_stmt.where(OrderAdjustment.transaction_date <= date_end)
    adjustments = db.scalars(adj_stmt).all()
    adj_total_paise = sum(a.amount_paise for a in adjustments)

    all_dates = sorted(set(controls.keys()) | set(order_days.keys()))
    days_reconciled = 0
    days_with_variance = 0
    days_missing_control = 0
    closed_days = 0
    total_abs_variance_paise = 0
    day_rows: list[dict] = []

    for d in all_dates:
        ctrl = controls.get(d)
        ord_row = order_days.get(d)

        if ctrl and ctrl.open_status == "closed":
            closed_days += 1
            if not ord_row or ord_row.fulfilled_bills == 0:
                days_reconciled += 1
                day_rows.append(
                    {
                        "business_date": d.isoformat(),
                        "open_status": "closed",
                        "control_net_sales_inr": 0.0,
                        "orders_net_sales_inr": 0.0,
                        "variance_paise": 0,
                        "variance_inr": 0.0,
                        "control_bills": 0,
                        "orders_bills": 0,
                        "excluded_bills": 0,
                        "status": "reconciled",
                        "notes": ctrl.notes or "Closed day",
                    }
                )
                continue

        orders_net = int(ord_row.fulfilled_net_paise) if ord_row else 0
        orders_bills = int(ord_row.fulfilled_bills) if ord_row else 0
        excluded_bills = int(ord_row.excluded_bills) if ord_row else 0

        if not ctrl or ctrl.net_sales_paise is None:
            days_missing_control += 1
            day_rows.append(
                {
                    "business_date": d.isoformat(),
                    "open_status": ctrl.open_status if ctrl else "unknown",
                    "control_net_sales_inr": None,
                    "orders_net_sales_inr": paise_to_float(orders_net),
                    "variance_paise": None,
                    "variance_inr": None,
                    "control_bills": ctrl.fulfilled_bills if ctrl else None,
                    "orders_bills": orders_bills,
                    "excluded_bills": excluded_bills,
                    "status": "no_control_total",
                    "notes": "Upload Daily close totals to verify reconciliation",
                }
            )
            continue

        variance = orders_net - ctrl.net_sales_paise
        bills_match = ctrl.fulfilled_bills is None or ctrl.fulfilled_bills == orders_bills
        # Tolerance: ₹1 (100 paise) for rounding
        is_ok = abs(variance) <= 100 and bills_match
        if is_ok:
            days_reconciled += 1
            day_status = "reconciled"
        else:
            days_with_variance += 1
            total_abs_variance_paise += abs(variance)
            day_status = "variance_needs_review"

        day_rows.append(
            {
                "business_date": d.isoformat(),
                "open_status": ctrl.open_status,
                "control_net_sales_inr": paise_to_float(ctrl.net_sales_paise),
                "orders_net_sales_inr": paise_to_float(orders_net),
                "variance_paise": variance,
                "variance_inr": paise_to_float(variance),
                "control_bills": ctrl.fulfilled_bills,
                "orders_bills": orders_bills,
                "excluded_bills": excluded_bills,
                "status": day_status,
                "notes": ctrl.notes or "",
            }
        )

    if days_with_variance > 0:
        overall_status = "variance_needs_review"
        summary = f"{days_with_variance} trading day(s) have an unexplained difference totalling {format_inr(total_abs_variance_paise)} against close totals."
    elif days_reconciled > 0 and days_missing_control == 0:
        overall_status = "verified"
        summary = f"All {days_reconciled} trading days reconcile within ₹1 against uploaded daily close totals."
    elif days_reconciled > 0:
        overall_status = "partial"
        summary = f"{days_reconciled} days verified; {days_missing_control} days are missing daily close totals."
    else:
        overall_status = "unverified"
        summary = "No daily close control totals uploaded yet; figures reflect parsed export totals only."

    return {
        "overall_status": overall_status,
        "summary": summary,
        "days_total": len(all_dates),
        "days_reconciled": days_reconciled,
        "days_with_variance": days_with_variance,
        "days_missing_control": days_missing_control,
        "closed_days": closed_days,
        "total_abs_variance_paise": total_abs_variance_paise,
        "linked_adjustments_count": len(adjustments),
        "linked_adjustments_inr": paise_to_float(adj_total_paise),
        "variance_days_detail": [r for r in day_rows if r["status"] == "variance_needs_review"][:10],
        "recent_days": day_rows[-14:],
    }
