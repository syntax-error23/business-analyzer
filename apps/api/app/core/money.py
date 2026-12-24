"""Exact integer-paise & Decimal financial arithmetic for Indian Rupees (INR).

All internal financial storage and calculations operate in integer paise (1 INR = 100 paise)
or exact Decimal to eliminate floating-point rounding errors. Rounding happens strictly
at display or explicit deterministic allocation boundaries.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

PAISE_SCALE = Decimal("100")
_CURRENCY_CLEAN_RE = re.compile(r"[₹,\s]|INR", re.IGNORECASE)
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def rupees_to_paise(value: Any) -> int:
    """Convert numeric or formatted rupee input (e.g. '₹1,240.50', Decimal('160')) into exact integer paise."""
    if value is None or value == "":
        return 0
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid monetary amount")
    if isinstance(value, int):
        return value * 100
    if isinstance(value, Decimal):
        dec = value
    else:
        cleaned = _CURRENCY_CLEAN_RE.sub("", str(value).strip())
        if not cleaned or cleaned in ("-", ".", "nan", "None", "null"):
            return 0
        try:
            dec = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid monetary value: {value!r}") from exc
    return int((dec * PAISE_SCALE).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paise_to_rupees(paise: int) -> Decimal:
    """Return exact Decimal rupees from integer paise."""
    return (Decimal(paise) / PAISE_SCALE).quantize(Decimal("0.01"))


def paise_to_float(paise: int) -> float:
    """Return float rupees strictly for JSON API display convenience alongside exact paise."""
    return float(paise_to_rupees(paise))


def format_inr(paise: int, show_paise: bool = False, signed: bool = False) -> str:
    """Format integer paise using Indian numbering system (e.g., ₹1,42,500 or -₹1,100)."""
    sign = ""
    if paise < 0:
        sign = "-"
        paise = abs(paise)
    elif signed and paise > 0:
        sign = "+"

    rupees_int, rem_paise = divmod(paise, 100)
    if not show_paise and rem_paise >= 50:
        rupees_int += 1

    digits = str(rupees_int)
    if len(digits) > 3:
        last3 = digits[-3:]
        rest = digits[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        parts.reverse()
        grouped = ",".join(parts) + "," + last3
    else:
        grouped = digits

    if show_paise:
        return f"{sign}₹{grouped}.{rem_paise:02d}"
    return f"{sign}₹{grouped}"


def allocate_paise_proportionally(total_paise: int, weights: list[int]) -> list[int]:
    """Deterministically allocate integer paise across lines using Largest Remainder Method.

    Guarantees sum(result) == total_paise even when weights produce repeating decimals.
    Ties break deterministically by lowest index.
    Example (Bill 0042): total_paise=2400, weights=[16000, 8000] -> [1600, 800].
    """
    if not weights:
        return []
    if total_paise == 0:
        return [0] * len(weights)

    sign = -1 if total_paise < 0 else 1
    abs_total = abs(total_paise)
    weight_sum = sum(max(0, w) for w in weights)

    if weight_sum == 0:
        # Equal deterministic split fallback
        base, rem = divmod(abs_total, len(weights))
        out = [base + (1 if i < rem else 0) for i in range(len(weights))]
        return [sign * x for x in out]

    exact_shares: list[tuple[int, int, int]] = []  # (index, floor_val, remainder_numerator)
    allocated = [0] * len(weights)
    allocated_sum = 0

    for i, w in enumerate(weights):
        safe_w = max(0, w)
        numerator = abs_total * safe_w
        floor_val, rem_num = divmod(numerator, weight_sum)
        allocated[i] = floor_val
        allocated_sum += floor_val
        exact_shares.append((i, floor_val, rem_num))

    leftover = abs_total - allocated_sum
    if leftover > 0:
        # Sort by largest remainder descending, tie-break by earliest index ascending
        exact_shares.sort(key=lambda item: (-item[2], item[0]))
        for idx in range(leftover):
            allocated[exact_shares[idx][0]] += 1

    return [sign * x for x in allocated]


def decompose_sales_change(
    prev_bills: int,
    prev_net_paise: int,
    curr_bills: int,
    curr_net_paise: int,
) -> dict[str, int | None]:
    """Exact arithmetic decomposition of net sales change into Volume Effect + AOV Effect.

    Holding prior AOV fixed:
      volume_effect = (curr_bills - prev_bills) * prev_aov
      aov_effect    = total_change - volume_effect  (= curr_bills * (curr_aov - prev_aov))
    Guarantees volume_effect + aov_effect == curr_net_paise - prev_net_paise exactly.
    """
    total_change = curr_net_paise - prev_net_paise
    if prev_bills <= 0 or curr_bills <= 0:
        return {
            "total_change_paise": total_change,
            "volume_effect_paise": None,
            "aov_effect_paise": None,
        }
    prev_aov = Decimal(prev_net_paise) / Decimal(prev_bills)
    volume_effect = int(((curr_bills - prev_bills) * prev_aov).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    aov_effect = total_change - volume_effect
    return {
        "total_change_paise": total_change,
        "volume_effect_paise": volume_effect,
        "aov_effect_paise": aov_effect,
    }


def neutralize_csv_formula(value: str | None) -> str:
    """Neutralize spreadsheet formula injection characters for safe CSV/XLSX export."""
    if not value:
        return ""
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text
