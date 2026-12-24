"""Idempotent demo workspace seeder for immediate end-to-end verification.

Seeds 'Roast & Crumb Kompally' (owner@roastandcrumb.in / PilotDemo123!) using the generated
56-day pilot Excel workbook (including worked Bill 0042) plus sample first-party feedback.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.core.db import SessionLocal, set_tenant_rls
from app.core.security import hash_password
from app.models.access import ConsentRecord, Outlet, Tenant, TenantMembership, User
from app.models.ingestion import DataUpload
from app.modules.diagnosis.service import generate_weekly_snapshot
from app.modules.feedback.extractor import ingest_feedback_batch
from app.modules.ingestion.parser import commit_upload
from app.modules.ingestion.reconciler import compute_reconciliation_report

DEMO_EMAIL = "owner@roastandcrumb.in"
DEMO_PASS = "PilotDemo123!"


def _find_sample_workbook() -> Path | None:
    p = Path("/app/pilot-kit/sample_kompally_56d.xlsx")
    if p.exists():
        return p
    parents = Path(__file__).resolve().parents
    if len(parents) > 3:
        local_p = parents[3] / "pilot-kit" / "sample_kompally_56d.xlsx"
        if local_p.exists():
            return local_p
    return None


def seed_demo_workspace() -> None:
    with SessionLocal() as db:
        existing_user = db.scalars(select(User).where(User.email == DEMO_EMAIL)).first()
        if existing_user:
            print(f"Demo user {DEMO_EMAIL} already exists — skipping seed.")
            return

        user = User(
            email=DEMO_EMAIL,
            full_name="Karthik Reddy",
            password_hash=hash_password(DEMO_PASS),
        )
        tenant = Tenant(
            name="Roast & Crumb",
            city="Hyderabad",
            neighborhood="Kompally",
            ai_processing_consented=False,
        )
        db.add_all([user, tenant])
        db.flush()

        db.add(TenantMembership(tenant_id=tenant.id, user_id=user.id, role="owner"))
        db.flush()

        set_tenant_rls(db, tenant.id)
        outlet = Outlet(
            tenant_id=tenant.id,
            name="Roast & Crumb — Kompally",
            business_day_cutoff="04:00",
            tax_basis="exclusive",
            gst_rate_bps=500,
        )
        db.add(outlet)
        db.add(
            ConsentRecord(
                tenant_id=tenant.id,
                consent_type="ai_processing",
                granted=False,
                recorded_by_user_id=user.id,
                notes="Default demo workspace (deterministic template mode)",
            )
        )
        db.flush()

        sample_path = _find_sample_workbook()
        if sample_path:
            content = sample_path.read_bytes()
            upload = DataUpload(
                tenant_id=tenant.id,
                outlet_id=outlet.id,
                filename=sample_path.name,
                file_sha256=hashlib.sha256(content).hexdigest(),
                source_type="pilot_workbook",
                status="processing",
            )
            db.add(upload)
            db.flush()
            commit_upload(
                db,
                tenant_id=tenant.id,
                outlet=outlet,
                upload=upload,
                filename=sample_path.name,
                content=content,
            )
            recon = compute_reconciliation_report(db, outlet_id=outlet.id)
            upload.reconciliation_summary_json = {
                "overall_status": recon["overall_status"],
                "summary": recon["summary"],
                "days_reconciled": recon["days_reconciled"],
                "days_with_variance": recon["days_with_variance"],
            }

        # Seed de-identified first-party feedback entries
        sample_feedback = [
            {"text": "Loved the Hazelnut Brownie and Cold Coffee! Cozy seating for evening catchups.", "rating": 5, "feedback_date": date(2026, 12, 19), "source": "first_party"},
            {"text": "Great Cold Coffee and Hazelnut Brownie, but Saturday evening wait time was almost 30 min.", "rating": 3, "feedback_date": date(2026, 12, 18), "source": "first_party"},
            {"text": "Too slow during weekend evening rush. Had to wait 25 mins for two coffees.", "rating": 2, "feedback_date": date(2026, 12, 14), "source": "first_party"},
            {"text": "Waiting time at 7 PM on Sunday was very long, though staff were polite.", "rating": 3, "feedback_date": date(2026, 12, 13), "source": "first_party"},
            {"text": "Iced Americano was rich and fresh, definitely worth it. Friendly staff!", "rating": 5, "feedback_date": date(2026, 12, 11), "source": "first_party"},
            {"text": "Delivery drink spilled slightly in the bag, sandwich arrived warm.", "rating": 3, "feedback_date": date(2026, 12, 10), "source": "first_party"},
        ]
        ingest_feedback_batch(
            db,
            tenant_id=tenant.id,
            outlet_id=outlet.id,
            items=sample_feedback,
            ai_consented=False,
        )

        generate_weekly_snapshot(db, tenant=tenant, outlet=outlet)
        db.commit()
        print(f"Seeded demo workspace for {DEMO_EMAIL} (outlet: {outlet.name}).")


if __name__ == "__main__":
    seed_demo_workspace()
