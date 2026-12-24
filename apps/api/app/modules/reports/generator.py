"""Weekly PDF Brief generator (ReportLab) and privacy-safe reminder formatter."""

from __future__ import annotations

import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.money import format_inr


def build_privacy_safe_reminder(outlet_name: str, period_start: str, period_end: str, app_url: str = "http://localhost:3000") -> str:
    """Default reminder text: intentionally omits private ₹ figures so lock screens stay private."""
    return (
        f"Your weekly brief for {outlet_name} ({period_start} to {period_end}) is ready. "
        f"Review this week's recommended test and check last week's result here: {app_url}/"
    )


def build_opt_in_text_summary(
    outlet_name: str,
    analytics: dict[str, Any],
    actions: list[dict[str, Any]],
) -> str:
    """Optional full-text summary only copied explicitly by the owner (never sent automatically to groups)."""
    period = analytics.get("period") or {}
    wf = (analytics.get("waterfall") or {}).get("current") or {}
    comp = analytics.get("comparison") or {}
    delta_pct = comp.get("net_sales_delta_pct")
    delta_str = f" ({delta_pct:+.1f}% vs prior week)" if delta_pct is not None else ""

    lines = [
        f"Weekly Cafe Brief — {outlet_name} ({period.get('start', '')} to {period.get('end', '')})",
        f"Net Sales: {format_inr(wf.get('net_sales_paise', 0))}{delta_str} | "
        f"Realised: {format_inr(wf.get('realised_revenue_paise', 0))} | "
        f"Bills: {wf.get('fulfilled_bills') if wf.get('fulfilled_bills') is not None else 'Unavailable'}",
    ]
    if wf.get("cost_coverage_pct", 0) > 0:
        lines.append(
            f"Covered Direct Contribution: {format_inr(wf.get('covered_direct_contribution_paise', 0))} "
            f"({wf.get('cost_coverage_pct')}% of sales costed)"
        )
    lines.append("")

    primary = next((a for a in actions if a["slot"] == "primary"), None)
    if primary:
        lines.append(f"THIS WEEK'S PRIMARY TEST [{primary['confidence']}]:")
        lines.append(f"• {primary['headline']}")
        lines.append(f"  Fact: {primary['what_happened']}")
        lines.append(f"  First check: {primary['first_check']}")
        lines.append(f"  Test: {primary['suggested_experiment']}")
        if primary.get("impact_summary"):
            lines.append(f"  Possible upside: {primary['impact_summary']}")
        lines.append(f"  Review on: {primary.get('review_date', 'in 14 days')}")
    else:
        lines.append("THIS WEEK: Continue your current test — no urgent new shift detected.")

    obs = [a for a in actions if a["slot"] != "primary"][:2]
    if obs:
        lines.append("")
        lines.append("SUPPORTING OBSERVATIONS:")
        for o in obs:
            lines.append(f"• [{o['confidence']}] {o['headline']} — {o['what_happened']}")

    return "\n".join(lines)


def render_weekly_brief_pdf(
    outlet_name: str,
    analytics: dict[str, Any],
    actions: list[dict[str, Any]],
    previous_action: dict[str, Any] | None = None,
) -> bytes:
    """Render a crisp, single-owner 1–2 page receipt-style PDF brief using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    ink = colors.HexColor("#172C35")
    slate = colors.HexColor("#4B606B")
    teal = colors.HexColor("#00685D")
    pale_blue = colors.HexColor("#EAF3FA")
    amber = colors.HexColor("#854700")

    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=16, textColor=ink, spaceAfter=4)
    sub = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=9.5, textColor=slate, spaceAfter=10)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12, textColor=teal, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=10, textColor=ink, leading=14, spaceAfter=4)
    warn = ParagraphStyle("Warn", parent=styles["Normal"], fontSize=9.5, textColor=amber, leading=13, spaceAfter=6)

    period = analytics.get("period") or {}
    wf = (analytics.get("waterfall") or {}).get("current") or {}
    recon = analytics.get("reconciliation") or {}
    comp = analytics.get("completeness") or {}

    story = [
        Paragraph(f"Weekly Business Brief — {outlet_name}", h1),
        Paragraph(
            f"Period: {period.get('start', '-')} to {period.get('end', '-')}  |  "
            f"Compared with: {period.get('compare_start', '-')} to {period.get('compare_end', '-')}  |  "
            f"Data Tier: {analytics.get('data_tier', '').upper()}",
            sub,
        ),
    ]

    if previous_action:
        story.append(Paragraph("Previous Test Follow-Up", h2))
        story.append(
            Paragraph(
                f"<b>{previous_action['headline']}</b> — Status: {previous_action['status'].replace('_', ' ').title()} "
                f"(Review date: {previous_action.get('review_date') or 'N/A'})",
                body,
            )
        )
        if previous_action.get("owner_notes"):
            story.append(Paragraph(f"Owner note: {previous_action['owner_notes']}", sub))

    primary = next((a for a in actions if a["slot"] == "primary"), None)
    story.append(Paragraph("This Week's Primary Decision", h2))
    if primary:
        story.append(Paragraph(f"<b>{primary['headline']}</b>  <i>[{primary['confidence']}]</i>", body))
        story.append(Paragraph(f"<b>What happened:</b> {primary['what_happened']}", body))
        story.append(Paragraph(f"<b>Possible cause (hypothesis):</b> {primary['hypothesis']}", warn))
        story.append(Paragraph(f"<b>First check:</b> {primary['first_check']}", body))
        story.append(Paragraph(f"<b>Suggested test:</b> {primary['suggested_experiment']}", body))
        if primary.get("impact_summary"):
            story.append(Paragraph(f"<b>Possible upside:</b> {primary['impact_summary']}", body))
        story.append(Paragraph(f"<b>How to review ({primary.get('review_date') or '14 days'}):</b> {primary['measurement_plan']}", body))
    else:
        story.append(Paragraph("<b>Continue your current test.</b> No material new alert crossed thresholds this week.", body))

    story.append(Spacer(1, 6))
    story.append(Paragraph("Verified Financial Waterfall (Current Week)", h2))

    table_data = [
        ["Metric", "Amount (INR)", "Notes / Coverage"],
        ["Gross Revenue", format_inr(wf.get("gross_revenue_paise", 0)), "Before discounts and platform fees"],
        ["Net Sales (Ex-GST)", format_inr(wf.get("net_sales_paise", 0)), f"Discounts: {format_inr(wf.get('discounts_paise', 0))}"],
        ["Realised Revenue", format_inr(wf.get("realised_revenue_paise", 0)), f"Platform deductions: {format_inr(wf.get('commissions_paise', 0))}"],
        [
            "Covered Direct Contribution",
            format_inr(wf.get("covered_direct_contribution_paise", 0)) if wf.get("cost_coverage_pct", 0) > 0 else "Unavailable",
            f"{wf.get('cost_coverage_pct', 0)}% of net sales costed",
        ],
    ]
    tbl = Table(table_data, colWidths=[56 * mm, 36 * mm, 80 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), ink),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, pale_blue]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 6))

    obs = [a for a in actions if a["slot"] != "primary"][:2]
    if obs:
        story.append(Paragraph("Supporting Observations", h2))
        for o in obs:
            story.append(Paragraph(f"• <b>{o['headline']}</b> [{o['confidence']}]: {o['what_happened']}", body))

    story.append(Spacer(1, 6))
    story.append(Paragraph("Data Reconciliation & Coverage", h2))
    story.append(Paragraph(f"Reconciliation: {recon.get('summary', 'Not checked')}", sub))
    story.append(
        Paragraph(
            f"Trading days loaded: {comp.get('trading_days', 0)}  |  Costed items: "
            f"{comp.get('costed_items_count', 0)}/{comp.get('total_active_items_count', 0)}  |  "
            f"First-party feedback entries: {comp.get('feedback_count', 0)}",
            sub,
        )
    )

    doc.build(story)
    return buf.getvalue()
