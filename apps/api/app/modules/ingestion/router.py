"""Data upload, column preview, reconciliation commit, template download, and history routes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.core.storage import storage
from app.models.ingestion import BackgroundJob, DataUpload, UploadMapping, UploadRowError
from app.modules.auth.deps import TenantContext, get_tenant_context
from app.modules.diagnosis.service import generate_weekly_snapshot
from app.modules.ingestion.parser import commit_upload, preview_upload
from app.modules.ingestion.reconciler import compute_reconciliation_report

router = APIRouter(prefix="/api/uploads", tags=["uploads"])


@router.post("/preview")
async def preview_file_endpoint(
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict:
    """Safely inspect uploaded CSV/XLSX without committing to DB; flags PII columns and missing fields."""
    content = await file.read()
    filename = file.filename or "upload.csv"
    try:
        res = preview_upload(filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Check if an identical file was already uploaded for this outlet
    digest = hashlib.sha256(content).hexdigest()
    prior_same = ctx.db.scalars(
        select(DataUpload).where(DataUpload.outlet_id == ctx.outlet.id, DataUpload.file_sha256 == digest)
    ).first()

    # Check if a saved mapping matches this header signature
    header_sig = hashlib.sha256("|".join(sorted(res.headers)).encode("utf-8")).hexdigest()
    saved_map = ctx.db.scalars(
        select(UploadMapping).where(
            UploadMapping.outlet_id == ctx.outlet.id,
            UploadMapping.header_signature == header_sig,
        )
    ).first()

    return {
        "filename": filename,
        "file_sha256": digest,
        "already_uploaded": prior_same is not None,
        "source_type": res.source_type,
        "sheets_detected": res.sheets_detected,
        "headers": res.headers,
        "suggested_mapping": saved_map.column_map_json if saved_map else res.suggested_mapping,
        "using_saved_mapping": saved_map is not None,
        "header_signature": header_sig,
        "pii_columns_dropped": res.pii_columns_dropped,
        "sample_rows": res.sample_rows,
        "row_count_estimate": res.row_count_estimate,
        "warnings": res.warnings,
        "default_tax_basis": saved_map.tax_basis if saved_map else ctx.outlet.tax_basis,
    }


@router.post("/commit")
async def commit_file_endpoint(
    file: UploadFile = File(...),
    column_map_json: str | None = Form(default=None),
    tax_basis: str | None = Form(default=None),
    save_mapping_name: str | None = Form(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict:
    """Store raw file privately, parse/scrub PII/dedupe/reconcile, and refresh immutable weekly snapshot."""
    content = await file.read()
    filename = file.filename or "upload.csv"
    digest = hashlib.sha256(content).hexdigest()

    try:
        prev = preview_upload(filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    col_map: dict[str, str] | None = None
    if column_map_json:
        try:
            col_map = json.loads(column_map_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="Invalid column_map_json") from exc

    upload = DataUpload(
        tenant_id=ctx.tenant.id,
        outlet_id=ctx.outlet.id,
        filename=filename,
        file_sha256=digest,
        source_type=prev.source_type,
        status="processing",
    )
    ctx.db.add(upload)
    ctx.db.flush()

    raw_key = f"uploads/{upload.id}_{filename.replace('/', '_')}"
    storage.save_bytes(ctx.tenant.id, raw_key, content)
    upload.raw_object_key = raw_key

    # Persist reusable column mapping when requested
    if save_mapping_name and col_map:
        header_sig = hashlib.sha256("|".join(sorted(prev.headers)).encode("utf-8")).hexdigest()
        existing_map = ctx.db.scalars(
            select(UploadMapping).where(
                UploadMapping.outlet_id == ctx.outlet.id,
                UploadMapping.header_signature == header_sig,
            )
        ).first()
        if existing_map:
            existing_map.column_map_json = col_map
            existing_map.tax_basis = tax_basis or ctx.outlet.tax_basis
        else:
            ctx.db.add(
                UploadMapping(
                    tenant_id=ctx.tenant.id,
                    outlet_id=ctx.outlet.id,
                    name=save_mapping_name.strip()[:120],
                    source_type=prev.source_type,
                    header_signature=header_sig,
                    tax_basis=tax_basis or ctx.outlet.tax_basis,
                    column_map_json=col_map,
                )
            )

    try:
        summary = commit_upload(
            ctx.db,
            tenant_id=ctx.tenant.id,
            outlet=ctx.outlet,
            upload=upload,
            filename=filename,
            content=content,
            column_map=col_map,
            tax_basis_override=tax_basis if tax_basis in ("exclusive", "inclusive") else None,
        )
        recon = compute_reconciliation_report(
            ctx.db,
            outlet_id=ctx.outlet.id,
            date_start=upload.date_min,
            date_end=upload.date_max,
        )
        upload.reconciliation_summary_json = {
            "overall_status": recon["overall_status"],
            "summary": recon["summary"],
            "days_reconciled": recon["days_reconciled"],
            "days_with_variance": recon["days_with_variance"],
        }

        # Purge raw file immediately if tenant retention == 0 days
        if ctx.tenant.raw_file_retention_days == 0:
            storage.delete_object(ctx.tenant.id, raw_key)
            upload.raw_object_key = None

        snapshot = generate_weekly_snapshot(ctx.db, tenant=ctx.tenant, outlet=ctx.outlet)
        # Also enqueue background raw-file retention sweep
        ctx.db.add(
            BackgroundJob(
                tenant_id=ctx.tenant.id,
                job_type="purge_expired_raw_files",
                payload_json={"outlet_id": str(ctx.outlet.id)},
            )
        )
        ctx.db.commit()
    except Exception as exc:
        ctx.db.rollback()
        raise HTTPException(status_code=400, detail=f"Import failed cleanly (last verified snapshot preserved): {exc}") from exc

    return {
        **summary,
        "reconciliation": upload.reconciliation_summary_json,
        "snapshot_version": snapshot.version_number if snapshot else None,
    }


@router.get("/history")
def list_uploads(ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    uploads = ctx.db.scalars(
        select(DataUpload)
        .where(DataUpload.outlet_id == ctx.outlet.id)
        .order_by(DataUpload.created_at.desc())
        .limit(20)
    ).all()
    errors = ctx.db.scalars(
        select(UploadRowError)
        .where(UploadRowError.tenant_id == ctx.tenant.id)
        .order_by(UploadRowError.created_at.desc())
        .limit(25)
    ).all()
    return {
        "uploads": [
            {
                "id": str(u.id),
                "filename": u.filename,
                "source_type": u.source_type,
                "status": u.status,
                "date_min": u.date_min.isoformat() if u.date_min else None,
                "date_max": u.date_max.isoformat() if u.date_max else None,
                "rows_total": u.rows_total,
                "rows_imported": u.rows_imported,
                "rows_skipped_dupe": u.rows_skipped_dupe,
                "rows_errored": u.rows_errored,
                "pii_columns_dropped": u.pii_columns_dropped_json,
                "reconciliation": u.reconciliation_summary_json,
                "created_at": u.created_at.isoformat(),
            }
            for u in uploads
        ],
        "recent_errors": [
            {
                "upload_id": str(e.upload_id),
                "sheet_name": e.sheet_name,
                "row_number": e.row_number,
                "error_code": e.error_code,
                "error_detail": e.error_detail,
            }
            for e in errors
        ],
    }


@router.get("/template")
def download_pilot_template() -> FileResponse:
    """Download the 5-sheet Kompally Café Pilot Excel Workbook."""
    candidates = [Path("/app/pilot-kit/kompally_cafe_pilot_workbook.xlsx")]
    parents = Path(__file__).resolve().parents
    if len(parents) > 5:
        candidates.append(parents[5] / "pilot-kit" / "kompally_cafe_pilot_workbook.xlsx")
    for path in candidates:
        if path.exists():
            return FileResponse(
                path=str(path),
                filename="kompally_cafe_pilot_workbook.xlsx",
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
    raise HTTPException(status_code=404, detail="Pilot Excel template not generated yet")
