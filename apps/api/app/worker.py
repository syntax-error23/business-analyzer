"""Lightweight PostgreSQL-backed background worker using SELECT ... FOR UPDATE SKIP LOCKED.

Executes all tenant business work inside a NOBYPASSRLS tenant_session(tenant_id) so worker jobs
obey the exact same Row-Level Security policies as HTTP API requests.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, text

from app.core.db import MigrationSessionLocal, tenant_session
from app.core.storage import storage
from app.models.access import Outlet, Tenant
from app.models.ingestion import BackgroundJob, DataUpload
from app.modules.diagnosis.service import generate_weekly_snapshot

logging.basicConfig(level=logging.INFO, format="%(asctime)s [worker] %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _claim_next_job() -> tuple[UUID, UUID, str, dict] | None:
    """Atomically claim one queued job using SKIP LOCKED."""
    with MigrationSessionLocal() as db:
        row = db.execute(
            text(
                """
                SELECT id, tenant_id, job_type, payload_json
                FROM background_jobs
                WHERE status = 'queued' AND run_after <= NOW() AND attempts < max_attempts
                ORDER BY created_at ASC
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            )
        ).first()
        if not row:
            return None
        db.execute(
            text(
                """
                UPDATE background_jobs
                SET status = 'running', attempts = attempts + 1, locked_at = NOW(), updated_at = NOW()
                WHERE id = :jid
                """
            ),
            {"jid": row.id},
        )
        db.commit()
        return row.id, row.tenant_id, row.job_type, row.payload_json or {}


def _complete_job(job_id: UUID, error: str | None = None) -> None:
    with MigrationSessionLocal() as db:
        if error is None:
            db.execute(
                text("UPDATE background_jobs SET status = 'completed', updated_at = NOW() WHERE id = :jid"),
                {"jid": job_id},
            )
        else:
            db.execute(
                text(
                    """
                    UPDATE background_jobs
                    SET status = CASE WHEN attempts >= max_attempts THEN 'failed' ELSE 'queued' END,
                        last_error = :err,
                        run_after = NOW() + INTERVAL '30 seconds',
                        updated_at = NOW()
                    WHERE id = :jid
                    """
                ),
                {"jid": job_id, "err": error[:1000]},
            )
        db.commit()


def _run_job(tenant_id: UUID, job_type: str, payload: dict) -> None:
    with tenant_session(tenant_id) as db:
        tenant = db.get(Tenant, tenant_id)
        if not tenant:
            return

        if job_type == "purge_expired_raw_files":
            cutoff = datetime.now(timezone.utc) - timedelta(days=tenant.raw_file_retention_days)
            uploads = db.scalars(
                select(DataUpload).where(
                    DataUpload.tenant_id == tenant_id,
                    DataUpload.raw_object_key.is_not(None),
                    DataUpload.created_at <= cutoff,
                )
            ).all()
            for u in uploads:
                storage.delete_object(tenant_id, u.raw_object_key)
                u.raw_object_key = None
                u.purged_at = datetime.now(timezone.utc)
            if uploads:
                logger.info("Purged %d expired raw upload(s) for tenant %s", len(uploads), tenant_id)

        elif job_type == "recompute_analysis":
            outlet_id = UUID(payload["outlet_id"])
            outlet = db.scalars(select(Outlet).where(Outlet.id == outlet_id)).first()
            if outlet:
                generate_weekly_snapshot(db, tenant=tenant, outlet=outlet)


def run_worker_forever(poll_seconds: float = 3.0) -> None:
    logger.info("Starting PostgreSQL SKIP LOCKED background worker...")
    while True:
        try:
            claimed = _claim_next_job()
            if not claimed:
                time.sleep(poll_seconds)
                continue
            job_id, tenant_id, job_type, payload = claimed
            logger.info("Executing job %s (%s) for tenant %s", job_id, job_type, tenant_id)
            try:
                _run_job(tenant_id, job_type, payload)
                _complete_job(job_id)
            except Exception as exc:
                logger.exception("Job %s failed: %s", job_id, exc)
                _complete_job(job_id, str(exc))
        except Exception as outer:
            logger.error("Worker loop error: %s", outer)
            time.sleep(poll_seconds)


if __name__ == "__main__":
    run_worker_forever()
