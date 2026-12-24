"""Orchestrates immutable snapshot creation, 1-primary-decision selection, narration, and PDF rendering."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.storage import storage
from app.models.access import Outlet, Tenant
from app.models.decisions import ActionRecommendation, AnalysisSnapshot, WeeklyReport
from app.modules.analytics.engine import compute_outlet_analytics
from app.modules.diagnosis.narrator import render_signal_narrative
from app.modules.diagnosis.signals import detect_diagnostic_signals
from app.modules.feedback.extractor import summarize_feedback
from app.modules.reports.generator import (
    build_opt_in_text_summary,
    build_privacy_safe_reminder,
    render_weekly_brief_pdf,
)


def _serialize_action(a: ActionRecommendation) -> dict[str, Any]:
    return {
        "id": str(a.id),
        "signal_code": a.signal_code,
        "slot": a.slot,
        "priority_rank": a.priority_rank,
        "confidence": a.confidence,
        "confidence_reason": a.confidence_reason,
        "headline": a.headline,
        "what_happened": a.what_happened,
        "hypothesis": a.hypothesis,
        "first_check": a.first_check,
        "suggested_experiment": a.suggested_experiment,
        "impact_summary": a.impact_summary,
        "impact_min_inr": round(a.impact_min_paise / 100.0, 2) if a.impact_min_paise is not None else None,
        "impact_max_inr": round(a.impact_max_paise / 100.0, 2) if a.impact_max_paise is not None else None,
        "measurement_plan": a.measurement_plan,
        "review_date": a.review_date.isoformat() if a.review_date else None,
        "evidence": a.evidence_json,
        "narrator_mode": a.narrator_mode,
        "status": a.status,
        "owner_notes": a.owner_notes,
    }


def generate_weekly_snapshot(
    db: Session,
    *,
    tenant: Tenant,
    outlet: Outlet,
    window_days: int = 7,
) -> AnalysisSnapshot | None:
    """Compute verified analytics, publish a new immutable snapshot, select 1 primary decision, and render PDF."""
    analytics = compute_outlet_analytics(db, outlet=outlet, window_days=window_days)
    period = analytics.get("period")
    if not period:
        return None

    period_end = date.fromisoformat(period["end"])
    period_start = date.fromisoformat(period["start"])
    compare_start = date.fromisoformat(period["compare_start"])
    compare_end = date.fromisoformat(period["compare_end"])

    fb_summary = summarize_feedback(db, outlet_id=outlet.id, as_of_date=period_end)
    analytics["feedback_summary"] = fb_summary

    # Next immutable version number
    max_ver = db.scalar(
        select(func.coalesce(func.max(AnalysisSnapshot.version_number), 0)).where(
            AnalysisSnapshot.outlet_id == outlet.id
        )
    ) or 0

    snapshot = AnalysisSnapshot(
        tenant_id=tenant.id,
        outlet_id=outlet.id,
        version_number=max_ver + 1,
        period_start=period_start,
        period_end=period_end,
        compare_start=compare_start,
        compare_end=compare_end,
        data_tier=analytics["data_tier"],
        formula_version="v1.0",
        completeness_json=analytics["completeness"],
        reconciliation_json=analytics["reconciliation"],
        metrics_json=analytics,
    )
    db.add(snapshot)
    db.flush()

    # Check if there is a previous active/tried action for follow-up display
    prev_action = db.scalars(
        select(ActionRecommendation)
        .where(
            ActionRecommendation.outlet_id == outlet.id,
            ActionRecommendation.slot == "primary",
            ActionRecommendation.status.in_(("started", "tried", "inconclusive", "keep")),
        )
        .order_by(ActionRecommendation.updated_at.desc())
    ).first()

    candidates = detect_diagnostic_signals(analytics, fb_summary)

    # Select ONE primary action + up to TWO supporting observations (suppressing duplicates of active test)
    created_actions: list[ActionRecommendation] = []
    primary_assigned = False
    obs_count = 0

    for rank_idx, sig in enumerate(candidates, start=1):
        if not primary_assigned:
            slot = "primary"
            primary_assigned = True
        elif obs_count < 2:
            slot = "observation"
            obs_count += 1
        else:
            break

        narrative, narrator_mode = render_signal_narrative(sig, ai_consented=tenant.ai_processing_consented)
        rec = ActionRecommendation(
            tenant_id=tenant.id,
            outlet_id=outlet.id,
            snapshot_id=snapshot.id,
            signal_code=sig.signal_code,
            slot=slot,
            priority_rank=rank_idx,
            confidence=sig.confidence,
            confidence_reason=sig.confidence_reason,
            headline=narrative["headline"],
            what_happened=narrative["what_happened"],
            hypothesis=narrative["hypothesis"],
            first_check=narrative["first_check"],
            suggested_experiment=narrative["suggested_experiment"],
            impact_summary=sig.impact_summary,
            impact_min_paise=sig.impact_min_paise,
            impact_max_paise=sig.impact_max_paise,
            measurement_plan=narrative["measurement_plan"],
            review_date=sig.review_date,
            evidence_json=sig.evidence,
            narrator_mode=narrator_mode,
            status="pending",
        )
        db.add(rec)
        created_actions.append(rec)

    db.flush()

    serialized_actions = [_serialize_action(a) for a in created_actions]
    prev_serialized = _serialize_action(prev_action) if prev_action else None

    pdf_bytes = render_weekly_brief_pdf(
        outlet_name=outlet.name,
        analytics=analytics,
        actions=serialized_actions,
        previous_action=prev_serialized,
    )
    pdf_key = f"reports/brief_{outlet.id}_{period_end.isoformat()}_v{snapshot.version_number}.pdf"
    storage.save_bytes(tenant.id, pdf_key, pdf_bytes)

    report = WeeklyReport(
        tenant_id=tenant.id,
        outlet_id=outlet.id,
        snapshot_id=snapshot.id,
        period_start=period_start,
        period_end=period_end,
        pdf_object_key=pdf_key,
        reminder_text=build_privacy_safe_reminder(outlet.name, period_start.isoformat(), period_end.isoformat()),
        opt_in_summary_text=build_opt_in_text_summary(outlet.name, analytics, serialized_actions),
    )
    db.add(report)
    db.flush()
    return snapshot
