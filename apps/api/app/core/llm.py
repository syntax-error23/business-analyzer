"""Thin Google Gemini LLM adapter with deterministic fallback and strict numeric post-validator.

Key safety rules:
1. External AI processing is OFF by default per tenant unless explicitly consented AND GEMINI_API_KEY is set.
2. Financial calculations, totals, deltas, and impact bands are NEVER calculated by the LLM.
3. Every currency amount (₹...) and percentage (...%) emitted by the LLM is checked verbatim
   against the deterministic input payload; any ungrounded number triggers automatic template fallback.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_INR_TOKEN_RE = re.compile(r"₹\s?[\d,]+(?:\.\d+)?")
_PCT_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?%")


def extract_numeric_tokens(text: str) -> set[str]:
    """Extract normalized currency and percentage tokens from text for grounding checks."""
    tokens: set[str] = set()
    for m in _INR_TOKEN_RE.findall(text or ""):
        tokens.add(re.sub(r"[\s,]", "", m))
    for m in _PCT_TOKEN_RE.findall(text or ""):
        tokens.add(m.strip())
    return tokens


def validate_grounded_numbers(candidate_text: str, allowed_reference_text: str) -> tuple[bool, list[str]]:
    """Verify every ₹ and % figure in LLM output appears in the deterministic source payload."""
    found = extract_numeric_tokens(candidate_text)
    allowed = extract_numeric_tokens(allowed_reference_text)
    ungrounded = sorted(token for token in found if token not in allowed)
    return (len(ungrounded) == 0, ungrounded)


class LLMClient:
    """Optional Google Gemini wrapper with safe JSON schema output and fallback."""

    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.gemini_api_key.strip()
        self.model_name = settings.gemini_model

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def generate_json(
        self,
        *,
        system_instruction: str,
        user_payload: dict[str, Any],
        ai_consented: bool = False,
    ) -> dict[str, Any] | None:
        """Call Gemini strictly when API key is configured AND tenant consented to external AI.

        Returns parsed JSON dict on success, or None so the caller cleanly falls back to
        deterministic templates without blocking any workflow.
        """
        if not ai_consented or not self.is_configured:
            return None

        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=self.api_key)
            response = client.models.generate_content(
                model=self.model_name,
                contents=json.dumps(user_payload, ensure_ascii=False),
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            raw_text = (response.text or "").strip()
            if not raw_text:
                return None
            return json.loads(raw_text)
        except Exception as exc:
            logger.warning("Gemini call failed; falling back to deterministic template: %s", exc)
            return None


llm_client = LLMClient()
