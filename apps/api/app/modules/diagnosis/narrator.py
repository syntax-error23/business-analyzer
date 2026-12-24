"""Template-first diagnosis narrator with optional consent-gated Gemini paraphrasing and strict numeric validator."""

from __future__ import annotations

import logging
from typing import Any

from app.core.llm import llm_client, validate_grounded_numbers
from app.modules.diagnosis.signals import CandidateSignal

logger = logging.getLogger(__name__)


def render_signal_narrative(signal: CandidateSignal, *, ai_consented: bool = False) -> tuple[dict[str, str], str]:
    """Return (narrative_fields_dict, narrator_mode) with zero-hallucination numeric verification."""
    template_fields = {
        "headline": signal.headline,
        "what_happened": signal.what_happened,
        "hypothesis": signal.hypothesis,
        "first_check": signal.first_check,
        "suggested_experiment": signal.suggested_experiment,
        "measurement_plan": signal.measurement_plan,
    }

    if not ai_consented or not llm_client.is_configured:
        return template_fields, "template"

    # Build strict reference string containing every deterministic number approved for output
    reference_blob = " ".join(
        str(v)
        for v in (
            signal.headline,
            signal.what_happened,
            signal.hypothesis,
            signal.first_check,
            signal.suggested_experiment,
            signal.impact_summary or "",
            signal.measurement_plan,
        )
    )

    llm_out = llm_client.generate_json(
        system_instruction=(
            "You are a concise, practical business analyst writing a 60-second weekly brief for an independent cafe owner in India. "
            "Rewrite the supplied verified signal into plain, warm, crisp English without hype or MBA jargon. "
            "Return JSON with exact keys: headline, what_happened, hypothesis, first_check, suggested_experiment, measurement_plan. "
            "STRICT RULES: "
            "1) NEVER invent, round differently, or introduce any new ₹ amount or % figure not present verbatim in the input. "
            "2) NEVER state a hypothesis as proven causation. "
            "3) Keep headline under 14 words."
        ),
        user_payload={
            "signal_code": signal.signal_code,
            "confidence": signal.confidence,
            "template": template_fields,
            "impact_summary": signal.impact_summary,
        },
        ai_consented=True,
    )

    if not llm_out:
        return template_fields, "template"

    required_keys = tuple(template_fields.keys())
    if not all(isinstance(llm_out.get(k), str) and llm_out[k].strip() for k in required_keys):
        return template_fields, "template"

    combined_candidate = " ".join(llm_out[k] for k in required_keys)
    ok, ungrounded = validate_grounded_numbers(combined_candidate, reference_blob)
    if not ok:
        logger.warning(
            "Rejecting Gemini output for %s due to ungrounded numeric tokens: %s",
            signal.signal_code,
            ungrounded,
        )
        return template_fields, "template_fallback"

    return {k: llm_out[k].strip() for k in required_keys}, "gemini_validated"
