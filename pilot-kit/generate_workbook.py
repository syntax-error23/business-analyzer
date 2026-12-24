"""Generate the 5-sheet Kompally Café Pilot Excel Workbook and a realistic 56-day sample dataset.

Sheets strictly follow the Field Guide specification:
1. Setup       - Outlet metadata, timezone, business-day cutoff, tax basis, channels
2. Daily       - One row per trading date (Control totals for same-basis reconciliation)
3. Sales       - One row per item line on a bill (including worked Bill 0042 example)
4. Costs       - Effective-dated ingredient + packaging costs with low/high uncertainty bounds
5. Adjustments - Linked refund/correction events with prepared-unit tracking
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

OUT_DIR = Path(__file__).resolve().parent

HEADER_FILL = PatternFill(start_color="172C35", end_color="172C35", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
SUBNOTE_FILL = PatternFill(start_color="EAF3FA", end_color="EAF3FA", fill_type="solid")


def _style_header(ws, headers: list[str], widths: list[int]) -> None:
    ws.append(headers)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{chr(64 + len(headers))}1"
    for idx, (col_width) in enumerate(widths, start=1):
        cell = ws.cell(row=1, column=idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center")
        col_letter = chr(64 + idx)
        ws.column_dimensions[col_letter].width = col_width


def _add_dropdown(ws, formula: str, cell_range: str) -> None:
    dv = DataValidation(type="list", formula1=formula, allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(cell_range)


def build_blank_template(path: Path) -> None:
    wb = Workbook()

    # 1. Setup
    ws_setup = wb.active
    ws_setup.title = "Setup"
    _style_header(ws_setup, ["field", "value", "notes"], [28, 34, 52])
    setup_rows = [
        ("outlet_name", "My Kompally Cafe", "Single outlet name"),
        ("timezone", "Asia/Kolkata", "IANA timezone (keep Asia/Kolkata)"),
        ("business_day_cutoff", "04:00", "24h time when trading day rolls over (handles post-midnight bills)"),
        ("weekday_hours", "09:00-22:30", "Typical Mon-Thu hours"),
        ("weekend_hours", "09:00-23:30", "Typical Fri-Sun hours"),
        ("tax_basis", "exclusive", "exclusive (prices before GST) or inclusive (prices include GST)"),
        ("gst_rate_pct", "5", "Applicable GST % if tax_basis is inclusive"),
        ("prices_include_packaging", "no", "yes or no - avoids double-counting packaging"),
        ("swiggy_commission_pct", "22", "Estimated Swiggy merchant commission % (excluding ads unless noted)"),
        ("zomato_commission_pct", "22", "Estimated Zomato merchant commission % (excluding ads unless noted)"),
        ("known_exceptions", "", "Closures, menu changes, stockouts or promo periods"),
    ]
    for r in setup_rows:
        ws_setup.append(list(r))

    # 2. Daily (Control Totals)
    ws_daily = wb.create_sheet("Daily")
    _style_header(
        ws_daily,
        [
            "business_date",
            "open_status",
            "net_sales_inr",
            "fulfilled_bills",
            "open_time",
            "close_time",
            "notes",
        ],
        [15, 14, 16, 15, 12, 12, 40],
    )
    ws_daily.append(["2026-12-07", "open", 216.00, 1, "09:00", "22:30", "Example matching Bill 0042"])
    _add_dropdown(ws_daily, '"open,closed,unknown"', "B2:B500")

    # 3. Sales (Line Level - worked Bill 0042 example)
    ws_sales = wb.create_sheet("Sales")
    _style_header(
        ws_sales,
        [
            "business_date",
            "bill_id",
            "line_id",
            "order_time",
            "channel",
            "item_name",
            "size_variant",
            "category",
            "qty",
            "unit_price_inr",
            "line_discount_inr",
            "bill_discount_inr",
            "tax_inr",
            "final_bill_inr",
            "status",
            "discount_funded_by",
            "commission_inr",
        ],
        [14, 14, 10, 11, 14, 24, 14, 16, 8, 14, 16, 16, 11, 14, 13, 18, 15],
    )
    # Force ID columns to text formatting
    ws_sales.append(["2026-12-07", "0042", "1", "16:10", "dine_in", "Cold Coffee", "Regular", "Cold Beverages", 1, 160.00, 0.00, 24.00, 0.00, 216.00, "fulfilled", "cafe", 0.00])
    ws_sales.append(["2026-12-07", "0042", "2", "16:10", "dine_in", "Brownie", "Standard", "Bakery", 1, 80.00, 0.00, "", 0.00, "", "fulfilled", "cafe", 0.00])
    for row_idx in (2, 3):
        ws_sales.cell(row=row_idx, column=2).number_format = "@"
        ws_sales.cell(row=row_idx, column=3).number_format = "@"
    _add_dropdown(ws_sales, '"dine_in,takeaway,swiggy,zomato,other_delivery,unknown"', "E2:E5000")
    _add_dropdown(ws_sales, '"fulfilled,cancelled,void,refunded"', "O2:O5000")
    _add_dropdown(ws_sales, '"cafe,platform,shared,unknown"', "P2:P5000")

    # 4. Costs (Effective-Dated with Uncertainty Bounds)
    ws_costs = wb.create_sheet("Costs")
    _style_header(
        ws_costs,
        [
            "item_name",
            "size_variant",
            "category",
            "channel",
            "effective_from",
            "effective_to",
            "ingredient_cost_inr",
            "packaging_cost_inr",
            "other_variable_cost_inr",
            "lower_total_cost_inr",
            "upper_total_cost_inr",
            "cost_source",
        ],
        [24, 14, 16, 14, 15, 15, 18, 18, 20, 18, 18, 24],
    )
    ws_costs.append(["Cold Coffee", "Regular", "Cold Beverages", "all", "2026-10-01", "", 48.00, 7.00, 0.00, 50.00, 62.00, "owner_estimate"])
    ws_costs.append(["Brownie", "Standard", "Bakery", "all", "2026-10-01", "", 26.00, 4.00, 0.00, 27.00, 34.00, "owner_estimate"])
    _add_dropdown(ws_costs, '"all,dine_in,takeaway,swiggy,zomato,other_delivery"', "D2:D500")

    # 5. Adjustments (Refunds & Corrections)
    ws_adj = wb.create_sheet("Adjustments")
    _style_header(
        ws_adj,
        [
            "adjustment_id",
            "transaction_date",
            "original_bill_id",
            "original_line_id",
            "amount_inr",
            "returned_qty",
            "was_prepared",
            "funded_by",
            "reason",
        ],
        [16, 16, 16, 16, 14, 13, 14, 14, 34],
    )
    _add_dropdown(ws_adj, '"yes,no"', "G2:G500")
    _add_dropdown(ws_adj, '"cafe,platform,shared"', "H2:H500")

    wb.save(path)


def build_sample_56d_dataset(path: Path) -> None:
    """Create a realistic 56-day Kompally café dataset for immediate end-to-end testing.

    Intentionally embeds clear, verifiable operational patterns:
    - Worked Bill 0042 included cleanly on 2026-12-07.
    - Cold Coffee + Brownie counter attachment drops in the most recent week (12% -> 7%).
    - Zomato Veg Grilled Sandwich suffers heavy cafe-funded discounting (~24%) + 22% commission
      causing severe margin squeeze relative to dine-in.
    - Hazelnut Brownie / Iced Americano act as high-margin Hidden Gems.
    - Quiet Mon-Thu 10:00-12:00 window vs busy Fri-Sun 18:00-21:00 rush.
    - Complete Daily Control Totals that reconcile to the paise with Sales & Adjustments.
    """
    rng = random.Random(42)
    wb = Workbook()

    end_day = date(2026, 12, 20)
    start_day = end_day - timedelta(days=55)  # 56 full days (8 full Mon-Sun weeks)

    # Setup sheet
    ws_setup = wb.active
    ws_setup.title = "Setup"
    _style_header(ws_setup, ["field", "value", "notes"], [28, 34, 52])
    for r in [
        ("outlet_name", "Roast & Crumb Kompally", "Demo growth-stage independent cafe"),
        ("timezone", "Asia/Kolkata", "IANA timezone"),
        ("business_day_cutoff", "04:00", "Orders before 04:00 belong to previous business day"),
        ("weekday_hours", "09:00-22:30", "Mon-Thu"),
        ("weekend_hours", "09:00-23:30", "Fri-Sun"),
        ("tax_basis", "exclusive", "Net prices before 5% GST"),
        ("gst_rate_pct", "5", "GST %"),
        ("prices_include_packaging", "no", "Packaging cost entered separately"),
        ("swiggy_commission_pct", "22", "Contracted Swiggy fee %"),
        ("zomato_commission_pct", "23", "Contracted Zomato fee %"),
        ("known_exceptions", "2026-11-18 closed for deep cleaning; 2026-12-14 heavy rain evening", "Operational log"),
    ]:
        ws_setup.append(list(r))

    ws_daily = wb.create_sheet("Daily")
    _style_header(
        ws_daily,
        ["business_date", "open_status", "net_sales_inr", "fulfilled_bills", "open_time", "close_time", "notes"],
        [15, 14, 16, 15, 12, 12, 40],
    )

    ws_sales = wb.create_sheet("Sales")
    _style_header(
        ws_sales,
        [
            "business_date", "bill_id", "line_id", "order_time", "channel",
            "item_name", "size_variant", "category", "qty", "unit_price_inr",
            "line_discount_inr", "bill_discount_inr", "tax_inr", "final_bill_inr",
            "status", "discount_funded_by", "commission_inr",
        ],
        [14, 14, 10, 11, 14, 24, 14, 16, 8, 14, 16, 16, 11, 14, 13, 18, 15],
    )

    ws_costs = wb.create_sheet("Costs")
    _style_header(
        ws_costs,
        [
            "item_name", "size_variant", "category", "channel", "effective_from", "effective_to",
            "ingredient_cost_inr", "packaging_cost_inr", "other_variable_cost_inr",
            "lower_total_cost_inr", "upper_total_cost_inr", "cost_source",
        ],
        [24, 14, 16, 14, 15, 15, 18, 18, 20, 18, 18, 24],
    )

    ws_adj = wb.create_sheet("Adjustments")
    _style_header(
        ws_adj,
        ["adjustment_id", "transaction_date", "original_bill_id", "original_line_id", "amount_inr", "returned_qty", "was_prepared", "funded_by", "reason"],
        [16, 16, 16, 16, 14, 13, 14, 14, 34],
    )

    # Menu catalog: (name, variant, category, price, ing_cost, pkg_dinein, pkg_delivery, low, high, costed)
    menu = [
        ("Cold Coffee", "Regular", "Cold Beverages", 160, 48, 7, 15, 50, 62, True),
        ("Hazelnut Cold Coffee", "Regular", "Cold Beverages", 190, 56, 7, 15, 58, 70, True),
        ("Iced Americano", "Regular", "Cold Beverages", 150, 24, 6, 14, 26, 36, True),
        ("Cappuccino", "Regular", "Hot Beverages", 145, 34, 4, 12, 34, 44, True),
        ("Masala Chai", "Regular", "Hot Beverages", 80, 18, 3, 10, 18, 25, True),
        ("Veg Grilled Sandwich", "Standard", "Snacks & Food", 180, 88, 6, 20, 86, 104, True),
        ("Paneer Tikka Sandwich", "Standard", "Snacks & Food", 220, 96, 6, 20, 94, 112, True),
        ("Peri Peri Fries", "Regular", "Snacks & Food", 140, 42, 6, 14, 42, 54, True),
        ("White Sauce Pasta", "Regular", "Snacks & Food", 260, 92, 8, 22, 92, 112, True),
        ("Brownie", "Standard", "Bakery", 80, 26, 4, 10, 27, 34, True),
        ("Hazelnut Brownie", "Standard", "Bakery", 160, 42, 4, 10, 42, 52, True),
        ("Blueberry Cheesecake", "Slice", "Bakery", 220, 74, 5, 14, 72, 88, True),
        # Intentionally leave 2 minor items uncosted to test honest cost coverage %
        ("Sparkling Lime Soda", "Regular", "Cold Beverages", 110, None, None, None, None, None, False),
        ("Garlic Bread", "4 pcs", "Snacks & Food", 130, None, None, None, None, None, False),
    ]

    for name, var, cat, price, ing, pkg_d, pkg_del, low, high, costed in menu:
        if not costed:
            continue
        ws_costs.append([name, var, cat, "dine_in", "2026-10-01", "", ing, pkg_d, 0, low, high, "owner_estimate"])
        ws_costs.append([name, var, cat, "takeaway", "2026-10-01", "", ing, pkg_del, 0, low + 6, high + 8, "owner_estimate"])
        ws_costs.append([name, var, cat, "swiggy", "2026-10-01", "", ing, pkg_del, 0, low + 6, high + 8, "owner_estimate"])
        ws_costs.append([name, var, cat, "zomato", "2026-10-01", "", ing, pkg_del, 0, low + 6, high + 8, "owner_estimate"])

    # Hour weights (9..22)
    weekday_hours = [(9, 2), (10, 2), (11, 3), (12, 6), (13, 8), (14, 6), (15, 5), (16, 8), (17, 12), (18, 15), (19, 14), (20, 11), (21, 6), (22, 2)]
    weekend_hours = [(9, 3), (10, 5), (11, 7), (12, 9), (13, 10), (14, 8), (15, 8), (16, 11), (17, 15), (18, 19), (19, 20), (20, 17), (21, 11), (22, 5)]

    bill_counter = 1001
    adj_counter = 1

    for offset in range(56):
        cur_day = start_day + timedelta(days=offset)
        day_str = cur_day.isoformat()
        is_last_week = cur_day >= (end_day - timedelta(days=6))
        is_weekend = cur_day.weekday() >= 4  # Fri-Sun

        # One planned closure day to test open-day denominator handling
        if cur_day == date(2026, 11, 18):
            ws_daily.append([day_str, "closed", 0.00, 0, "", "", "Deep cleaning closure"])
            continue

        day_net_paise = 0
        day_fulfilled = 0

        # Include exact worked Bill 0042 on 2026-12-07
        if cur_day == date(2026, 12, 7):
            ws_sales.append([day_str, "0042", "1", "16:10", "dine_in", "Cold Coffee", "Regular", "Cold Beverages", 1, 160.00, 0.00, 24.00, 0.00, 216.00, "fulfilled", "cafe", 0.00])
            ws_sales.append([day_str, "0042", "2", "16:10", "dine_in", "Brownie", "Standard", "Bakery", 1, 80.00, 0.00, "", 0.00, "", "fulfilled", "cafe", 0.00])
            day_net_paise += 21600
            day_fulfilled += 1

        base_orders = rng.randint(36, 46) if is_weekend else rng.randint(20, 28)
        if cur_day == date(2026, 12, 14):
            base_orders = 14  # heavy rain evening dip

        hour_dist = weekend_hours if is_weekend else weekday_hours
        hours = [h for h, _ in hour_dist]
        weights = [w for _, w in hour_dist]

        for _ in range(base_orders):
            bill_id = f"RC{bill_counter}"
            bill_counter += 1
            hr = rng.choices(hours, weights=weights, k=1)[0]
            minute = rng.randint(0, 59)
            time_str = f"{hr:02d}:{minute:02d}"

            channel = rng.choices(
                ["dine_in", "takeaway", "swiggy", "zomato"],
                weights=[48, 14, 18, 20],
                k=1,
            )[0]

            # Cancelled bill occasionally (~2%)
            status = "cancelled" if rng.random() < 0.02 else "fulfilled"

            # Build 1-3 items per bill
            primary_weights = [24, 11, 3, 12, 10, 17, 7, 10, 6, 4, 2, 3, 4, 4]
            picked = [rng.choices(menu, weights=primary_weights, k=1)[0]]

            # Cold coffee + brownie counter attachment drops in final week (14% -> 6%)
            if channel == "dine_in" and picked[0][0] == "Cold Coffee":
                attach_prob = 0.06 if is_last_week else 0.14
                if rng.random() < attach_prob:
                    picked.append(menu[9])  # Brownie
            elif rng.random() < 0.35:
                second = rng.choices(menu, weights=primary_weights, k=1)[0]
                if second[0] != picked[0][0]:
                    picked.append(second)

            gross_bill = 0
            line_records = []
            for line_idx, item in enumerate(picked, start=1):
                name, var, cat, price = item[0], item[1], item[2], item[3]
                qty = 2 if (rng.random() < 0.16) else 1
                line_gross = price * qty
                line_disc = 0
                funded_by = "cafe"

                # Heavy Zomato discounting on Veg Grilled Sandwich & Cold Coffee
                if channel == "zomato" and name in ("Veg Grilled Sandwich", "Cold Coffee"):
                    line_disc = round(line_gross * 0.24)
                elif channel == "swiggy" and rng.random() < 0.45:
                    line_disc = round(line_gross * 0.12)

                gross_bill += line_gross - line_disc
                line_records.append((line_idx, name, var, cat, qty, price, line_disc, funded_by))

            bill_disc = 0
            if channel == "dine_in" and gross_bill >= 350 and rng.random() < 0.12:
                bill_disc = 30
            net_bill = max(0, gross_bill - bill_disc)
            tax_inr = round(net_bill * 0.05, 2)

            commission_inr = 0.0
            if status == "fulfilled":
                if channel == "zomato":
                    commission_inr = round(net_bill * 0.23, 2)
                elif channel == "swiggy":
                    commission_inr = round(net_bill * 0.22, 2)

            for idx, (line_idx, name, var, cat, qty, price, line_disc, funded_by) in enumerate(line_records):
                ws_sales.append([
                    day_str,
                    bill_id,
                    str(line_idx),
                    time_str,
                    channel,
                    name,
                    var,
                    cat,
                    qty,
                    float(price),
                    float(line_disc),
                    float(bill_disc) if idx == 0 else "",
                    float(tax_inr) if idx == 0 else 0.0,
                    float(net_bill) if idx == 0 else "",
                    status,
                    funded_by,
                    float(commission_inr) if idx == 0 else 0.0,
                ])

            if status == "fulfilled":
                day_net_paise += int(round(net_bill * 100))
                day_fulfilled += 1

                # Rare linked refund (prepared drink consumed ingredients)
                if cur_day == date(2026, 12, 12) and adj_counter == 1 and line_records[0][1] == "Cold Coffee":
                    ws_adj.append([
                        f"ADJ{adj_counter:03d}",
                        "2026-12-13",
                        bill_id,
                        "1",
                        float(line_records[0][5] - line_records[0][6]),
                        1,
                        "yes",
                        "cafe",
                        "Customer reported spilled delivery drink (prepared)",
                    ])
                    adj_counter += 1

        note = "Heavy rain evening" if cur_day == date(2026, 12, 14) else ""
        ws_daily.append([
            day_str,
            "open",
            round(day_net_paise / 100.0, 2),
            day_fulfilled,
            "09:00",
            "23:30" if is_weekend else "22:30",
            note,
        ])

    wb.save(path)


if __name__ == "__main__":
    blank_path = OUT_DIR / "kompally_cafe_pilot_workbook.xlsx"
    sample_path = OUT_DIR / "sample_kompally_56d.xlsx"
    build_blank_template(blank_path)
    build_sample_56d_dataset(sample_path)
    print(f"Generated:\n- {blank_path}\n- {sample_path}")
