"""Outlet close totals must not leak into a channel with no sales."""
from datetime import date

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal, set_tenant_rls
from app.models.access import Tenant, Outlet
from app.models.ingestion import DailyControlTotal
from app.modules.analytics.engine import compute_outlet_analytics


def test_daily_close_is_only_used_for_all_channels():
    with SessionLocal() as db:
        try:
            db.execute(select(1))
        except Exception as exc:
            pytest.skip(f"Live PostgreSQL not reachable for integration test: {exc}")
        tenant = Tenant(name="Summary-only test")
        db.add(tenant)
        db.flush()
        set_tenant_rls(db, tenant.id)
        outlet = Outlet(tenant_id=tenant.id, name="One outlet")
        db.add(outlet)
        db.flush()
        db.add(DailyControlTotal(
            tenant_id=tenant.id, outlet_id=outlet.id, business_date=date(2026, 12, 1),
            net_sales_paise=12300, fulfilled_bills=3, open_status="open",
        ))
        db.flush()
        overall = compute_outlet_analytics(db, outlet=outlet)
        assert overall["waterfall"]["current"]["net_sales_inr"] == 123
        assert overall["daily_series"][0]["fulfilled_bills"] == 3
        filtered = compute_outlet_analytics(db, outlet=outlet, channel_filter="swiggy")
        assert filtered["waterfall"]["current"]["net_sales_inr"] == 0
        assert filtered["daily_series"][0]["net_sales_inr"] == 0
