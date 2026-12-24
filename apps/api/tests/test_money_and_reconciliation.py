"""Unit tests for integer-paise financial math, Bill 0042 reconciliation, cutoff dates, PII guards, and LLM grounding."""

from __future__ import annotations

from datetime import date

from app.core.llm import validate_grounded_numbers
from app.core.money import (
    allocate_paise_proportionally,
    decompose_sales_change,
    format_inr,
    neutralize_csv_formula,
    rupees_to_paise,
)
from app.core.security import is_pii_column, scrub_pii_text
from app.modules.ingestion.parser import apply_business_day_cutoff, suggest_column_mapping


def test_bill_0042_exact_paise_allocation_and_contribution() -> None:
    """Reproduce the Field Guide worked receipt (Bill 0042) to the exact paisa."""
    coffee_gross = rupees_to_paise("160")   # 16000
    brownie_gross = rupees_to_paise("80")   # 8000
    bill_discount = rupees_to_paise("24")   # 2400

    alloc = allocate_paise_proportionally(bill_discount, [coffee_gross, brownie_gross])
    assert alloc == [1600, 800]  # ₹16 coffee, ₹8 brownie
    assert sum(alloc) == bill_discount

    coffee_net = coffee_gross - alloc[0]    # 14400 (₹144)
    brownie_net = brownie_gross - alloc[1]  # 7200  (₹72)
    assert coffee_net + brownie_net == 21600  # ₹216 total net bill

    coffee_contrib = coffee_net - rupees_to_paise(55)   # 8900 (₹89)
    brownie_contrib = brownie_net - rupees_to_paise(30) # 4200 (₹42)
    assert coffee_contrib == 8900
    assert brownie_contrib == 4200
    assert coffee_contrib + brownie_contrib == 13100    # ₹131 total contribution


def test_largest_remainder_paise_allocation_no_drift() -> None:
    """Repeating-decimal splits must still sum exactly to total_paise."""
    alloc = allocate_paise_proportionally(100, [1, 1, 1])
    assert alloc == [34, 33, 33]
    assert sum(alloc) == 100


def test_sales_volume_aov_exact_decomposition() -> None:
    """Reproduce the attached review's worked arithmetic decomposition: 100×₹200 -> 90×₹210."""
    res = decompose_sales_change(
        prev_bills=100,
        prev_net_paise=2000000,   # ₹20,000
        curr_bills=90,
        curr_net_paise=1890000,   # ₹18,900
    )
    assert res["total_change_paise"] == -110000     # -₹1,100
    assert res["volume_effect_paise"] == -200000    # -₹2,000
    assert res["aov_effect_paise"] == 90000         # +₹900
    assert res["volume_effect_paise"] + res["aov_effect_paise"] == res["total_change_paise"]


def test_indian_rupee_formatting() -> None:
    assert format_inr(14250000) == "₹1,42,500"
    assert format_inr(-110000) == "-₹1,100"
    assert format_inr(21650, show_paise=True) == "₹216.50"
    assert format_inr(90000, signed=True) == "+₹900"


def test_business_day_cutoff_post_midnight() -> None:
    assert apply_business_day_cutoff(date(2026, 12, 8), "00:35", "04:00") == date(2026, 12, 7)
    assert apply_business_day_cutoff(date(2026, 12, 8), "09:15", "04:00") == date(2026, 12, 8)


def test_pii_column_drop_and_text_scrubbing() -> None:
    headers = ["Date", "Bill No", "Item", "Qty", "Price", "Customer Name", "Mobile Number", "Email", "UPI ID"]
    mapping, pii = suggest_column_mapping(headers)
    assert set(pii) == {"Customer Name", "Mobile Number", "Email", "UPI ID"}
    assert "business_date" in mapping
    assert is_pii_column("guest_phone")

    cleaned = scrub_pii_text("Call me at +91 9876543210 or mail test.user@gmail.com, paid via shubh@oksbi")
    assert "9876543210" not in cleaned
    assert "test.user@gmail.com" not in cleaned
    assert "shubh@oksbi" not in cleaned


def test_csv_formula_neutralization() -> None:
    assert neutralize_csv_formula("=HYPERLINK(\"http://evil\")").startswith("'")
    assert neutralize_csv_formula("+1+1").startswith("'")
    assert neutralize_csv_formula("Cold Coffee") == "Cold Coffee"


def test_llm_numeric_post_validator() -> None:
    ref = "Veg Grilled Sandwich sold 48 units at 24% discount, earning ₹18/unit vs ₹72/unit dine-in. Upside ₹2,400 to ₹3,600."
    ok_good, bad_good = validate_grounded_numbers(
        "Veg Grilled Sandwich had a 24% discount leaving ₹18/unit compared with ₹72/unit dine-in (upside ₹2,400–₹3,600).",
        ref,
    )
    assert ok_good and bad_good == []

    ok_hallucinated, bad_tokens = validate_grounded_numbers(
        "This item will earn ₹9,500 extra per month with a 40% jump.",
        ref,
    )
    assert not ok_hallucinated
    assert "₹9500" in bad_tokens
    assert "40%" in bad_tokens
