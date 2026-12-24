"""Optional first-party customer feedback aspect extractor (deterministic + optional Gemini)."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.llm import llm_client
from app.core.security import scrub_pii_text
from app.models.decisions import CustomerFeedback, FeedbackAspect
from app.models.operations import MenuItem

ASPECT_KEYWORDS: dict[str, dict[str, tuple[str, ...]]] = {
    "wait_time_service": {
        "negative": ("slow", "wait", "waiting", "late", "delay", "took forever", "30 min", "40 min", "too long", "busy"),
        "positive": ("quick", "fast", "prompt", "timely", "on time"),
    },
    "taste_quality": {
        "negative": ("bland", "cold", "soggy", "burnt", "stale", "watery", "overcooked", "too sweet", "bad taste", "tasteless"),
        "positive": ("delicious", "amazing", "tasty", "fresh", "yummy", "rich", "creamy", "best", "loved", "great coffee"),
    },
    "pricing_value": {
        "negative": ("overpriced", "expensive", "costly", "pricey", "not worth", "small portion"),
        "positive": ("affordable", "worth", "reasonable", "value for money"),
    },
    "packaging_delivery": {
        "negative": ("spilled", "leaked", "packaging", "damaged", "missing item", "wrong order", "melted"),
        "positive": ("well packed", "good packaging", "neat packaging", "spill proof"),
    },
    "staff_behaviour": {
        "negative": ("rude", "unhelpful", "ignored", "attitude", "unfriendly"),
        "positive": ("friendly", "polite", "courteous", "warm staff", "helpful"),
    },
    "ambience_seating": {
        "negative": ("noisy", "cramped", "no seating", "hot", "ac not working", "uncomfortable"),
        "positive": ("cozy", "ambience", "vibe", "aesthetic", "peaceful", "good seating"),
    },
    "hygiene": {
        "negative": ("dirty", "unclean", "flies", "hygiene", "sticky table"),
        "positive": ("clean", "hygienic", "spotless"),
    },
}


def _extract_aspects_deterministic(clean_text: str, rating: int | None, menu_names: list[str]) -> list[dict[str, Any]]:
    lower = clean_text.lower()
    mentioned = None
    for name in sorted(menu_names, key=len, reverse=True):
        if len(name) >= 4 and name.lower() in lower:
            mentioned = name
            break

    found: list[dict[str, Any]] = []
    for aspect, kw_map in ASPECT_KEYWORDS.items():
        has_neg = any(k in lower for k in kw_map["negative"])
        has_pos = any(k in lower for k in kw_map["positive"])
        if has_neg and has_pos:
            sentiment = "mixed"
        elif has_neg:
            sentiment = "negative"
        elif has_pos:
            sentiment = "positive"
        else:
            continue
        found.append(
            {
                "aspect": aspect,
                "sentiment": sentiment,
                "mentioned_item": mentioned,
                "quote_span": clean_text[:240],
                "extractor_method": "deterministic",
            }
        )

    if not found and rating is not None:
        sentiment = "positive" if rating >= 4 else ("negative" if rating <= 2 else "neutral")
        found.append(
            {
                "aspect": "overall_experience",
                "sentiment": sentiment,
                "mentioned_item": mentioned,
                "quote_span": clean_text[:240],
                "extractor_method": "deterministic",
            }
        )
    return found


def ingest_feedback_batch(
    db: Session,
    *,
    tenant_id: UUID,
    outlet_id: UUID,
    items: list[dict[str, Any]],
    ai_consented: bool = False,
) -> dict[str, int]:
    """Scrub PII, deduplicate, extract structured aspects, and save first-party feedback."""
    menu_names = [m.canonical_name for m in db.scalars(select(MenuItem).where(MenuItem.outlet_id == outlet_id)).all()]
    existing_hashes = set(db.scalars(select(CustomerFeedback.text_sha256).where(CustomerFeedback.outlet_id == outlet_id)).all())

    imported = 0
    skipped = 0

    for item in items:
        raw_text = str(item.get("text") or "").strip()
        if not raw_text:
            continue
        clean = scrub_pii_text(raw_text)
        source = str(item.get("source") or "first_party").strip().lower()
        rating = item.get("rating")
        fdate = item.get("feedback_date")
        digest = hashlib.sha256(f"{source}|{fdate}|{clean.lower()}".encode("utf-8")).hexdigest()
        if digest in existing_hashes:
            skipped += 1
            continue

        fb = CustomerFeedback(
            tenant_id=tenant_id,
            outlet_id=outlet_id,
            source=source,
            rating=int(rating) if rating not in (None, "") else None,
            feedback_date=fdate,
            clean_text=clean,
            text_sha256=digest,
            language_hint=str(item.get("language_hint") or "en"),
        )
        db.add(fb)
        db.flush()
        existing_hashes.add(digest)

        # Optional Gemini aspect tagging when consented & configured
        aspects = None
        if ai_consented and llm_client.is_configured:
            llm_out = llm_client.generate_json(
                system_instruction=(
                    "Extract cafe customer feedback aspects as JSON: "
                    '{"aspects": [{"aspect": "wait_time_service|taste_quality|pricing_value|packaging_delivery|staff_behaviour|ambience_seating|hygiene|overall_experience", '
                    '"sentiment": "positive|negative|mixed|neutral", "mentioned_item": string|null, "quote_span": string}]}. '
                    "Use verbatim quote_span from the input text. Never invent facts."
                ),
                user_payload={"text": clean, "rating": fb.rating, "known_menu_items": menu_names[:40]},
                ai_consented=True,
            )
            if llm_out and isinstance(llm_out.get("aspects"), list) and llm_out["aspects"]:
                aspects = [
                    {
                        "aspect": str(a.get("aspect") or "overall_experience")[:48],
                        "sentiment": str(a.get("sentiment") or "neutral")[:16],
                        "mentioned_item": a.get("mentioned_item"),
                        "quote_span": str(a.get("quote_span") or clean)[:240],
                        "extractor_method": "gemini",
                    }
                    for a in llm_out["aspects"]
                ]

        if not aspects:
            aspects = _extract_aspects_deterministic(clean, fb.rating, menu_names)

        for a in aspects:
            db.add(
                FeedbackAspect(
                    tenant_id=tenant_id,
                    feedback_id=fb.id,
                    aspect=a["aspect"],
                    sentiment=a["sentiment"],
                    mentioned_item=a["mentioned_item"],
                    quote_span=a["quote_span"],
                    extractor_method=a["extractor_method"],
                )
            )
        imported += 1

    db.flush()
    return {"imported": imported, "skipped_duplicates": skipped}


def summarize_feedback(
    db: Session,
    *,
    outlet_id: UUID,
    as_of_date: date | None = None,
    recent_days: int = 60,
) -> dict[str, Any]:
    """Aggregate first-party feedback themes, item mentions, and verbatim evidence snippets."""
    all_fb = db.scalars(
        select(CustomerFeedback).where(CustomerFeedback.outlet_id == outlet_id).order_by(CustomerFeedback.feedback_date.desc())
    ).all()
    if not all_fb:
        return {
            "total_responses": 0,
            "recent_responses": 0,
            "avg_rating_recent": None,
            "aspect_summary": [],
            "recurring_complaints": [],
            "praised_items": [],
        }

    fb_by_id = {f.id: f for f in all_fb}
    aspects = db.scalars(
        select(FeedbackAspect).where(FeedbackAspect.feedback_id.in_(list(fb_by_id.keys())))
    ).all()

    ref_date = as_of_date or max((f.feedback_date for f in all_fb if f.feedback_date), default=date.today())
    cutoff = ref_date - timedelta(days=recent_days)

    recent_fb = [f for f in all_fb if f.feedback_date is None or f.feedback_date >= cutoff]
    recent_ids = {f.id for f in recent_fb}
    rated_recent = [f.rating for f in recent_fb if f.rating is not None]
    avg_rating = round(sum(rated_recent) / len(rated_recent), 2) if rated_recent else None

    aspect_counts: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"positive": 0, "negative": 0, "mixed": 0, "neutral": 0, "neg_quotes": [], "pos_quotes": []}
    )
    item_praise: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for asp in aspects:
        if asp.feedback_id not in recent_ids:
            continue
        fb = fb_by_id[asp.feedback_id]
        bucket = aspect_counts[asp.aspect]
        sent = asp.sentiment if asp.sentiment in ("positive", "negative", "mixed", "neutral") else "neutral"
        bucket[sent] += 1
        quote_obj = {
            "feedback_id": str(fb.id),
            "date": fb.feedback_date.isoformat() if fb.feedback_date else None,
            "rating": fb.rating,
            "source": fb.source,
            "quote": asp.quote_span,
        }
        if sent in ("negative", "mixed") and len(bucket["neg_quotes"]) < 5:
            bucket["neg_quotes"].append(quote_obj)
        if sent == "positive" and len(bucket["pos_quotes"]) < 5:
            bucket["pos_quotes"].append(quote_obj)
            if asp.mentioned_item:
                item_praise[asp.mentioned_item].append(quote_obj)

    aspect_summary = []
    recurring_complaints = []
    for asp_name, stats in sorted(aspect_counts.items(), key=lambda kv: -(kv[1]["negative"] + kv[1]["mixed"])):
        neg_total = stats["negative"] + stats["mixed"]
        entry = {
            "aspect": asp_name,
            "positive_count": stats["positive"],
            "negative_count": neg_total,
            "neutral_count": stats["neutral"],
            "recent_eligible_responses": len(recent_fb),
            "negative_quotes": stats["neg_quotes"],
            "positive_quotes": stats["pos_quotes"],
        }
        aspect_summary.append(entry)
        # Escalate only when >= 3 distinct recent responses mention an issue
        if neg_total >= 3 and asp_name != "overall_experience":
            recurring_complaints.append(entry)

    praised_items = [
        {"item_name": name, "positive_mentions": len(qs), "quotes": qs[:3]}
        for name, qs in sorted(item_praise.items(), key=lambda kv: -len(kv[1]))
        if len(qs) >= 2
    ]

    return {
        "total_responses": len(all_fb),
        "recent_responses": len(recent_fb),
        "recent_window_days": recent_days,
        "avg_rating_recent": avg_rating,
        "aspect_summary": aspect_summary,
        "recurring_complaints": recurring_complaints,
        "praised_items": praised_items,
    }
