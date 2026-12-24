"""Lean 6-Rule Deterministic Diagnostic Signal Engine + 1-Primary-Decision Selector.

Design rules:
- Pure deterministic Python logic; zero LLM math.
- Resolves data/reconciliation blockers first before ranking business opportunities.
- Produces ONE primary reversible experiment + up to TWO supporting observations per week.
- Includes explicit claim-level confidence (Verified / Indicative / Insufficient),
  sensitivity-bounded ₹ impact scenarios (including displacement/discount checks),
  and clear separation of verified facts vs. testable hypotheses.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from app.core.money import format_inr


@dataclass
class CandidateSignal:
    signal_code: str
    score: int  # deterministic ranking priority
    confidence: str  # Verified | Indicative | Insufficient
    confidence_reason: str
    headline: str
    what_happened: str
    hypothesis: str
    first_check: str
    suggested_experiment: str
    impact_summary: str | None
    impact_min_paise: int | None
    impact_max_paise: int | None
    measurement_plan: str
    review_date: date
    evidence: dict[str, Any] = field(default_factory=dict)


def detect_diagnostic_signals(
    analytics: dict[str, Any],
    feedback_summary: dict[str, Any],
) -> list[CandidateSignal]:
    """Run the lean 6-rule diagnostic registry + unlock prompts over verified analytics."""
    period = analytics.get("period")
    if not period:
        return []

    period_end = date.fromisoformat(period["end"])
    review_date = period_end + timedelta(days=14)
    completeness = analytics["completeness"]
    reconciliation = analytics["reconciliation"]
    trading_days = completeness.get("trading_days", 0)
    cost_cov = completeness.get("cost_coverage_pct", 0.0)
    channels = analytics.get("channels", [])
    menu_matrix = analytics.get("menu_matrix", [])
    hourly = analytics.get("hourly_demand", [])
    co_purchases = analytics.get("co_purchases", [])
    waterfall = analytics.get("waterfall", {})
    comparison = analytics.get("comparison", {})

    signals: list[CandidateSignal] = []

    # Rule 0 (Data Safety Gate): Unexplained reconciliation variance takes top priority
    if reconciliation.get("overall_status") == "variance_needs_review":
        var_paise = reconciliation["total_abs_variance_paise"]
        var_days = reconciliation["days_with_variance"]
        signals.append(
            CandidateSignal(
                signal_code="RECONCILIATION_VARIANCE",
                score=100,
                confidence="Verified",
                confidence_reason="Direct comparison between uploaded item lines and daily close totals.",
                headline=f"Check {var_days} day(s) where sales exports differ from close totals",
                what_happened=(
                    f"Across {var_days} trading day(s), uploaded item lines differ from your daily close totals "
                    f"by {format_inr(var_paise)} in total."
                ),
                hypothesis="Possible missing register export, tax-inclusive mismatch, or unrecorded bill discount/cancellation.",
                first_check="Compare one affected date's POS close receipt against the uploaded CSV rows in Uploads.",
                suggested_experiment="Confirm tax basis and re-upload the complete day export before acting on margin rankings.",
                impact_summary=None,
                impact_min_paise=None,
                impact_max_paise=None,
                measurement_plan="Re-check daily reconciliation status until variance is within ₹1.",
                review_date=period_end + timedelta(days=3),
                evidence={"variance_days": reconciliation.get("variance_days_detail", [])[:5]},
            )
        )

    # Rule 1: CHANNEL_MARGIN_BLEED (Aggregator discounts + commission squeezing item/channel contribution)
    worst_bleed = None
    for item in menu_matrix:
        if not item["is_costed"]:
            continue
        by_ch = item.get("by_channel", {})
        dine_cm = (by_ch.get("dine_in") or {}).get("unit_cm_paise")
        for ch_name in ("zomato", "swiggy"):
            ch_data = by_ch.get(ch_name)
            if not ch_data or ch_data["qty"] < 10 or ch_data["unit_cm_paise"] is None:
                continue
            ch_cm = ch_data["unit_cm_paise"]
            ch_disc = ch_data["discount_pct"]
            severe = ch_cm <= 0 or (dine_cm and dine_cm > 0 and ch_cm < dine_cm * 0.45 and ch_disc >= 15.0)
            if severe:
                gap_paise = (dine_cm - ch_cm) * ch_data["qty"] if dine_cm else abs(ch_cm) * ch_data["qty"]
                if worst_bleed is None or gap_paise > worst_bleed["gap_paise"]:
                    worst_bleed = {
                        "item": item,
                        "channel": ch_name,
                        "ch_data": ch_data,
                        "dine_cm": dine_cm,
                        "gap_paise": gap_paise,
                    }

    if worst_bleed:
        it = worst_bleed["item"]
        ch_name = worst_bleed["channel"].title()
        cd = worst_bleed["ch_data"]
        qty = cd["qty"]
        ch_cm = cd["unit_cm_paise"]
        dine_cm = worst_bleed["dine_cm"]
        # Sensitivity-bounded impact: raising delivery price by ₹15 or trimming café discount by ~8%
        # Scenario A (0% vol drop): qty * ₹15; Scenario B (15% vol drop): int(qty * 0.85) * (ch_cm + 1500) - qty * ch_cm
        gain_no_drop = qty * 1500
        gain_15pct_drop = int(round(qty * 0.85)) * (ch_cm + 1500) - qty * ch_cm
        low_imp = min(gain_no_drop, gain_15pct_drop)
        high_imp = max(gain_no_drop, gain_15pct_drop)

        ch_obj = next((c for c in channels if c["channel"] == worst_bleed["channel"]), {})
        comm_est = ch_obj.get("commission_is_estimated", True)
        conf = "Verified" if (trading_days >= 42 and not comm_est and it["cost_sensitivity_stable"]) else "Indicative"
        conf_reason = (
            f"Based on {qty} {ch_name} units over 30 days"
            + (" (uses configured channel commission %)." if comm_est else " with recorded commissions.")
        )

        dine_text = f" vs {format_inr(dine_cm)}/unit on dine-in" if dine_cm is not None else ""
        signals.append(
            CandidateSignal(
                signal_code="CHANNEL_MARGIN_BLEED",
                score=90,
                confidence=conf,
                confidence_reason=conf_reason,
                headline=f"Review {ch_name} discounting on {it['item_name']}",
                what_happened=(
                    f"Over the last 30 days, {it['item_name']} sold {qty} units on {ch_name} with an average "
                    f"{cd['discount_pct']}% discount, leaving {format_inr(ch_cm)}/unit in direct contribution{dine_text}."
                ),
                hypothesis=(
                    "Café-funded aggregator discounts stacked with platform commission and delivery packaging "
                    "are absorbing most of the item's unit margin."
                ),
                first_check=f"Verify on your {ch_name} partner portal whether the café funded the full {cd['discount_pct']}% discount and confirm packaging cost.",
                suggested_experiment=(
                    f"Cap café-funded {ch_name} discounts on {it['item_name']} (or test a ₹15 higher delivery menu price) "
                    f"for two weeks while keeping dine-in pricing unchanged."
                ),
                impact_summary=(
                    f"Possible upside of {format_inr(low_imp)} to {format_inr(high_imp)} per 30 days "
                    f"if unit realised price improves by ₹15 with 0% to 15% order drop."
                ),
                impact_min_paise=low_imp,
                impact_max_paise=high_imp,
                measurement_plan=f"Track {ch_name} total contribution and unit volume for {it['item_name']} over the next 14 days.",
                review_date=review_date,
                evidence={
                    "item_name": it["item_name"],
                    "channel": worst_bleed["channel"],
                    "qty_30d": qty,
                    "discount_pct": cd["discount_pct"],
                    "channel_unit_cm_inr": cd["unit_cm_inr"],
                    "dine_in_unit_cm_inr": (it["by_channel"].get("dine_in") or {}).get("unit_cm_inr"),
                    "scenarios": [
                        {"label": "₹15 net price recovery, no volume drop", "delta_inr": round(gain_no_drop / 100, 2)},
                        {"label": "₹15 net price recovery, 15% volume drop", "delta_inr": round(gain_15pct_drop / 100, 2)},
                    ],
                },
            )
        )

    # Rule 2: CO_PURCHASE_ATTACHMENT_DROP (e.g., Cold Coffee + Brownie counter prompt test)
    if co_purchases:
        top_drop = co_purchases[0]
        if top_drop["rate_delta_pp"] <= -3.0:
            attach_item = next(
                (m for m in menu_matrix if m["item_name"].lower() == top_drop["attached_item"].lower()),
                None,
            )
            unit_cm = attach_item["unit_cm_paise"] if (attach_item and attach_item["unit_cm_paise"]) else None
            impact_str = None
            imp_min = None
            imp_max = None
            scenarios = []
            if unit_cm and unit_cm > 0:
                extra_units = 4
                no_disp = extra_units * unit_cm
                half_disp = max(0, no_disp - 2 * int(unit_cm * 0.8))
                imp_min, imp_max = half_disp, no_disp
                impact_str = (
                    f"Possible upside of {format_inr(half_disp)} to {format_inr(no_disp)} per 100 eligible bills "
                    f"if 4 extra {top_drop['attached_item']} sell at {format_inr(unit_cm)} contribution each "
                    f"(accounting for possible snack substitution)."
                )
                scenarios = [
                    {"label": "Prompt, no response", "delta_inr": 0},
                    {"label": f"4 extra {top_drop['attached_item']}, no substitution", "delta_inr": round(no_disp / 100, 2)},
                    {"label": "4 extra, 2 other snacks displaced", "delta_inr": round(half_disp / 100, 2)},
                ]

            signals.append(
                CandidateSignal(
                    signal_code="ATTACHMENT_DROP_TEST",
                    score=84,
                    confidence="Indicative",
                    confidence_reason="Two-week comparison on small bill counts; availability/stockouts are not logged in POS.",
                    headline=f"Try offering {top_drop['attached_item']} with {top_drop['anchor_item']} at the usual price",
                    what_happened=(
                        f"In the prior week, {top_drop['prev_attached_bills']} of {top_drop['prev_eligible_bills']} "
                        f"counter {top_drop['anchor_item']} bills ({top_drop['prev_rate_pct']}%) included {top_drop['attached_item']}. "
                        f"This week it was {top_drop['curr_attached_bills']} of {top_drop['curr_eligible_bills']} ({top_drop['curr_rate_pct']}%)."
                    ),
                    hypothesis=f"{top_drop['attached_item']} may have run out during afternoon shifts or stopped being visibly prompted at the counter.",
                    first_check=f"Check whether {top_drop['attached_item']} was consistently in stock during afternoon and evening shifts.",
                    suggested_experiment=(
                        f"If stock is available, test a brief counter prompt offering {top_drop['attached_item']} with "
                        f"{top_drop['anchor_item']} at the regular price on matched weekday shifts for two weeks (avoid discounting first)."
                    ),
                    impact_summary=impact_str,
                    impact_min_paise=imp_min,
                    impact_max_paise=imp_max,
                    measurement_plan=f"Measure total basket contribution per eligible {top_drop['anchor_item']} bill, other snack sales, and queue time.",
                    review_date=review_date,
                    evidence={**top_drop, "scenarios": scenarios},
                )
            )

    # Rule 3: POPULAR_LOW_MARGIN_ITEM (Plowhorse squeeze across all channels)
    plowhorses = [
        m for m in menu_matrix
        if m["quadrant"] == "plowhorse" and m["qty_sold"] >= 20 and m["unit_cm_paise"] is not None
    ]
    if plowhorses:
        ph = max(plowhorses, key=lambda x: x["qty_sold"])
        wacm = ph["category_wacm_paise"] or 0
        # ₹10 price/cost improvement across 30-day qty with 0% to 10% volume drop
        gain_high = ph["qty_sold"] * 1000
        gain_low = int(round(ph["qty_sold"] * 0.90)) * (ph["unit_cm_paise"] + 1000) - ph["qty_sold"] * ph["unit_cm_paise"]
        low_i, high_i = min(gain_low, gain_high), max(gain_low, gain_high)
        signals.append(
            CandidateSignal(
                signal_code="POPULAR_LOW_MARGIN_ITEM",
                score=78,
                confidence="Verified" if (ph["cost_sensitivity_stable"] and trading_days >= 42) else "Indicative",
                confidence_reason=(
                    f"{ph['qty_sold']} units sold in 30 days; "
                    + ("quadrant stays stable across low/high cost bounds." if ph["cost_sensitivity_stable"] else "sensitive to estimated ingredient cost range.")
                ),
                headline=f"Check recipe cost and portion control on {ph['item_name']}",
                what_happened=(
                    f"{ph['item_name']} is a high-volume item ({ph['qty_sold']} units, {ph['category_mix_pct']}% of {ph['category']}), "
                    f"but earns {format_inr(ph['unit_cm_paise'])}/unit vs the {ph['category']} average of {format_inr(wacm)}/unit."
                ),
                hypothesis="Ingredient/cheese portion drift, packaging overhead, or frequent discounting is compressing unit contribution.",
                first_check="Weigh one prepared serving and verify supplier ingredient cost before considering any menu price change.",
                suggested_experiment=f"Standardize portioning or test a ₹10 price adjustment on {ph['item_name']} over two weeks.",
                impact_summary=f"Possible upside of {format_inr(low_i)} to {format_inr(high_i)} per 30 days from ₹10/unit margin improvement (assuming 0%–10% volume drop).",
                impact_min_paise=low_i,
                impact_max_paise=high_i,
                measurement_plan=f"Track total {ph['category']} contribution and {ph['item_name']} weekly unit count.",
                review_date=review_date,
                evidence={
                    "item_name": ph["item_name"],
                    "qty_30d": ph["qty_sold"],
                    "unit_cm_inr": ph["unit_cm_inr"],
                    "category_wacm_inr": ph["category_wacm_inr"],
                    "cost_sensitivity_stable": ph["cost_sensitivity_stable"],
                },
            )
        )

    # Rule 4: HIDDEN_GEM_OPPORTUNITY (High-margin Puzzle item)
    puzzles = [
        m for m in menu_matrix
        if m["quadrant"] == "puzzle" and m["active_days"] >= 14 and m["unit_cm_paise"] is not None
    ]
    if puzzles:
        praised_names = {p["item_name"].lower(): p["positive_mentions"] for p in feedback_summary.get("praised_items", [])}
        gem = max(puzzles, key=lambda x: (praised_names.get(x["item_name"].lower(), 0) * 5000) + (x["unit_cm_paise"] or 0))
        low_i = 8 * gem["unit_cm_paise"]   # +2 units/week over 4 weeks
        high_i = 20 * gem["unit_cm_paise"]  # +5 units/week over 4 weeks
        praise_cnt = praised_names.get(gem["item_name"].lower(), 0)
        praise_note = f" and was praised in {praise_cnt} recent customer comment(s)" if praise_cnt else ""
        signals.append(
            CandidateSignal(
                signal_code="HIDDEN_GEM_OPPORTUNITY",
                score=72 if praise_cnt else 65,
                confidence="Verified" if gem["cost_sensitivity_stable"] else "Indicative",
                confidence_reason=f"Active on {gem['active_days']} trading days with unit contribution above {gem['category']} average.",
                headline=f"Test better visibility for high-margin {gem['item_name']}",
                what_happened=(
                    f"{gem['item_name']} earns {format_inr(gem['unit_cm_paise'])}/unit (above the {gem['category']} average of "
                    f"{format_inr(gem['category_wacm_paise'] or 0)}/unit){praise_note}, yet accounts for only {gem['category_mix_pct']}% of {gem['category']} units ({gem['qty_sold']} sold in 30 days)."
                ),
                hypothesis="Customers may rarely notice the item on the menu board or counter display.",
                first_check=f"Confirm ingredients for {gem['item_name']} are readily stocked without increasing waste.",
                suggested_experiment=f"Highlight {gem['item_name']} on the counter board or staff suggestion list during weekend evenings for two weeks.",
                impact_summary=f"Possible upside of {format_inr(low_i)} to {format_inr(high_i)} per 30 days if sales rise by 2–5 units/week with no displacement.",
                impact_min_paise=low_i,
                impact_max_paise=high_i,
                measurement_plan=f"Track weekly units of {gem['item_name']} and overall {gem['category']} contribution.",
                review_date=review_date,
                evidence={
                    "item_name": gem["item_name"],
                    "qty_30d": gem["qty_sold"],
                    "unit_cm_inr": gem["unit_cm_inr"],
                    "category_wacm_inr": gem["category_wacm_inr"],
                    "praise_mentions": praise_cnt,
                },
            )
        )

    # Rule 5: SUSTAINED_SALES_SHIFT (Matched-week Net Sales movement > 12% with Volume vs AOV decomposition)
    delta_pct = comparison.get("net_sales_delta_pct")
    if delta_pct is not None and abs(delta_pct) >= 12.0:
        delta_paise = comparison["net_sales_delta_paise"]
        vol_eff = comparison.get("volume_effect_paise")
        aov_eff = comparison.get("aov_effect_paise")
        direction = "fell" if delta_paise < 0 else "rose"
        decomp_str = ""
        if vol_eff is not None and aov_eff is not None:
            decomp_str = (
                f" Arithmetically, bill volume accounted for {format_inr(vol_eff, signed=True)} "
                f"and average bill value accounted for {format_inr(aov_eff, signed=True)}."
            )
        signals.append(
            CandidateSignal(
                signal_code="SUSTAINED_SALES_SHIFT",
                score=75 if delta_paise < 0 else 58,
                confidence="Verified" if trading_days >= 28 else "Indicative",
                confidence_reason="Matched 7-day open-day comparison; external factors (weather/holidays) must be checked.",
                headline=f"Matched weekly net sales {direction} {abs(delta_pct)}% ({format_inr(delta_paise, signed=True)})",
                what_happened=(
                    f"Net sales {direction} from {format_inr(waterfall['prior']['net_sales_paise'])} "
                    f"({period['compare_start']} to {period['compare_end']}) to "
                    f"{format_inr(waterfall['current']['net_sales_paise'])} ({period['start']} to {period['end']}).{decomp_str}"
                ),
                hypothesis="Could reflect weather/rain, local holiday shifts, stockouts, or channel promo changes rather than a permanent demand change.",
                first_check="Check your calendar notes for rain, closures, or paused Swiggy/Zomato promotions during the week.",
                suggested_experiment="Log any one-off events and review next week's matched window before changing prices or hours.",
                impact_summary=f"Observed weekly net sales variance: {format_inr(delta_paise, signed=True)} (not extrapolated).",
                impact_min_paise=None,
                impact_max_paise=None,
                measurement_plan="Re-check matched weekday sales and fulfilled bill count over the next 7 days.",
                review_date=period_end + timedelta(days=7),
                evidence={
                    "current_net_inr": waterfall["current"]["net_sales_inr"],
                    "prior_net_inr": waterfall["prior"]["net_sales_inr"],
                    "delta_pct": delta_pct,
                    "volume_effect_inr": comparison.get("volume_effect_inr"),
                    "aov_effect_inr": comparison.get("aov_effect_inr"),
                },
            )
        )

    # Rule 6: RECURRING_CUSTOMER_ISSUE (>= 3 first-party mentions in 60 days) OR LOW_UTILIZATION_WINDOW
    recurring = feedback_summary.get("recurring_complaints", [])
    if recurring:
        top_issue = recurring[0]
        asp_label = top_issue["aspect"].replace("_", " ")
        signals.append(
            CandidateSignal(
                signal_code="RECURRING_CUSTOMER_ISSUE",
                score=80,
                confidence="Indicative",
                confidence_reason=f"{top_issue['negative_count']} of {top_issue['recent_eligible_responses']} recent first-party responses mention this; feedback is self-selected.",
                headline=f"Investigate recurring customer feedback on {asp_label}",
                what_happened=(
                    f"{top_issue['negative_count']} of {top_issue['recent_eligible_responses']} recent customer responses "
                    f"flagged {asp_label} issues."
                ),
                hypothesis="Operational bottleneck during peak periods or inconsistent prep/packaging handoff.",
                first_check="Read the linked verbatim customer comments and check whether incidents cluster on specific shifts.",
                suggested_experiment=f"Run a focused 2-week operational check targeting {asp_label} during busy shifts and log new mentions.",
                impact_summary=None,
                impact_min_paise=None,
                impact_max_paise=None,
                measurement_plan=f"Track count of new {asp_label} mentions over the next 14 days.",
                review_date=review_date,
                evidence={"aspect": top_issue["aspect"], "quotes": top_issue["negative_quotes"][:3]},
            )
        )

    # Low-utilization window (only if timestamps exist and sufficient open days)
    if hourly:
        weekday_quiet = [
            h for h in hourly
            if h["day_group"] == "Mon-Thu" and h["open_days"] >= 10 and h["avg_orders_per_open_hour"] < 1.5
        ]
        if len(weekday_quiet) >= 2:
            hrs = sorted(h["hour"] for h in weekday_quiet)[:2]
            avg_rev = sum(h["avg_net_sales_per_open_hour_inr"] for h in weekday_quiet[:2]) / 2.0
            signals.append(
                CandidateSignal(
                    signal_code="LOW_UTILIZATION_WINDOW",
                    score=52,
                    confidence="Indicative",
                    confidence_reason=f"Observed across {weekday_quiet[0]['open_days']} open Mon–Thu days; avoidable shift costs are not yet entered.",
                    headline=f"Review quiet Mon–Thu window ({hrs[0]:02d}:00–{hrs[-1] + 1:02d}:00)",
                    what_happened=(
                        f"Between {hrs[0]:02d}:00 and {hrs[-1] + 1:02d}:00 on Mon–Thu, the café averages under 1.5 orders/hour "
                        f"(around ₹{int(round(avg_rev))}/hour in net sales)."
                    ),
                    hypothesis="Low morning walk-in demand in the neighbourhood; fixed rent continues regardless of opening hours.",
                    first_check="Check whether any staff wages or utility costs are genuinely avoidable during these hours before altering timings.",
                    suggested_experiment="Use quiet morning hours for batch prep or test a simple weekday coffee prompt rather than cutting hours blindly.",
                    impact_summary=None,
                    impact_min_paise=None,
                    impact_max_paise=None,
                    measurement_plan="Compare Mon–Thu morning orders and prep readiness over two weeks.",
                    review_date=review_date,
                    evidence={"quiet_hours": weekday_quiet[:3]},
                )
            )

    # Data Unlock prompt when cost coverage is still low (< 70%)
    if completeness.get("has_items") and cost_cov < 70.0:
        uncosted_top = [m["item_name"] for m in menu_matrix if not m["is_costed"]][:3]
        signals.append(
            CandidateSignal(
                signal_code="DATA_UNLOCK_COSTS",
                score=86 if cost_cov == 0 else 60,
                confidence="Insufficient",
                confidence_reason=f"Direct costs currently cover {cost_cov}% of net sales (target: 70%+).",
                headline=f"Add direct costs for top items ({', '.join(uncosted_top) or 'bestsellers'}) to unlock profit advice",
                what_happened=f"Your sales data is loaded, but only {cost_cov}% of net sales currently have ingredient and packaging costs.",
                hypothesis="Without item-level direct costs, popular low-margin items and channel margin bleeds remain hidden.",
                first_check="Estimate ingredient + packaging cost for your top 5–10 selling items in Sales & Menu.",
                suggested_experiment="Enter approximate low/base/high costs for the top uncosted items to unlock the Menu Profit Matrix.",
                impact_summary=None,
                impact_min_paise=None,
                impact_max_paise=None,
                measurement_plan="Reach at least 70% cost coverage of eligible net sales.",
                review_date=period_end + timedelta(days=7),
                evidence={"cost_coverage_pct": cost_cov, "top_uncosted_items": uncosted_top},
            )
        )

    signals.sort(key=lambda s: -s.score)
    return signals
