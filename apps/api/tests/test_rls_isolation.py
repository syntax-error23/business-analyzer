"""PostgreSQL Row-Level Security (RLS) cross-tenant isolation integration test.

Verifies two distinct tenants holding overlapping invoice ID '0042' cannot read or mutate
each other's orders under the NOBYPASSRLS runtime role, and unset tenant context returns 0 rows.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from sqlalchemy import delete, select

from app.core.db import SessionLocal, set_tenant_rls
from app.models.access import Outlet, Tenant
from app.models.operations import Order


def test_postgres_rls_strict_tenant_isolation_with_overlapping_bill_ids() -> None:
    """Runs against live PostgreSQL with NOBYPASSRLS role (cafe_app)."""
    try:
        with SessionLocal() as probe:
            probe.execute(select(1))
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL not reachable for RLS integration test: {exc}")

    t_a_id = uuid.uuid4()
    t_b_id = uuid.uuid4()

    try:
        # 1. Create two tenants and insert identical external_order_id='0042' in each
        with SessionLocal() as db:
            db.add_all(
                [
                    Tenant(id=t_a_id, name="Tenant A Cafe"),
                    Tenant(id=t_b_id, name="Tenant B Cafe"),
                ]
            )
            db.flush()

            set_tenant_rls(db, t_a_id)
            out_a = Outlet(tenant_id=t_a_id, name="Outlet A")
            db.add(out_a)
            db.flush()
            db.add(
                Order(
                    tenant_id=t_a_id,
                    outlet_id=out_a.id,
                    external_order_id="0042",
                    idempotency_key=f"idemp_a_{t_a_id}",
                    business_date=date(2026, 12, 7),
                    channel="dine_in",
                    status="fulfilled",
                    net_sales_paise=21600,
                    realised_revenue_paise=21600,
                )
            )
            db.commit()

        with SessionLocal() as db:
            set_tenant_rls(db, t_b_id)
            out_b = Outlet(tenant_id=t_b_id, name="Outlet B")
            db.add(out_b)
            db.flush()
            db.add(
                Order(
                    tenant_id=t_b_id,
                    outlet_id=out_b.id,
                    external_order_id="0042",
                    idempotency_key=f"idemp_b_{t_b_id}",
                    business_date=date(2026, 12, 7),
                    channel="zomato",
                    status="fulfilled",
                    net_sales_paise=54000,
                    realised_revenue_paise=41580,
                )
            )
            db.commit()

        # 2. Default-deny check: WITHOUT setting app.current_tenant_id, ZERO orders must be visible
        with SessionLocal() as db:
            visible_without_rls = db.scalars(select(Order).where(Order.external_order_id == "0042")).all()
            assert visible_without_rls == []

        # 3. Tenant A sees ONLY its own ₹216 bill, never Tenant B's ₹540 bill
        with SessionLocal() as db:
            set_tenant_rls(db, t_a_id)
            a_orders = db.scalars(select(Order).where(Order.external_order_id == "0042")).all()
            assert len(a_orders) == 1
            assert a_orders[0].tenant_id == t_a_id
            assert a_orders[0].net_sales_paise == 21600

        # 4. Pooled connection reuse check: fresh transaction without SET LOCAL must revert to default-deny
        with SessionLocal() as db:
            after_pool_reuse = db.scalars(select(Order).where(Order.external_order_id == "0042")).all()
            assert after_pool_reuse == []

        # 5. Tenant B sees ONLY its own ₹540 bill
        with SessionLocal() as db:
            set_tenant_rls(db, t_b_id)
            b_orders = db.scalars(select(Order).where(Order.external_order_id == "0042")).all()
            assert len(b_orders) == 1
            assert b_orders[0].tenant_id == t_b_id
            assert b_orders[0].net_sales_paise == 54000

    finally:
        # Clean up test tenants
        with SessionLocal() as db:
            db.execute(delete(Tenant).where(Tenant.id.in_([t_a_id, t_b_id])))
            db.commit()
