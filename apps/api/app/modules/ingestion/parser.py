"""Safe, deterministic CSV & XLSX ingestion parser with PII dropping, zip-bomb/macro guards,
deterministic paise bill-discount allocation, business-day cutoff handling, and idempotent deduplication.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.money import allocate_paise_proportionally, paise_to_float, rupees_to_paise
from app.core.security import is_pii_column
from app.models.access import Outlet
from app.models.ingestion import DailyControlTotal, DataUpload, UploadRowError
from app.models.operations import ItemCostSnapshot, MenuItem, MenuItemAlias, Order, OrderAdjustment, OrderItem

_TOTAL_ROW_RE = re.compile(r"^(grand\s*total|sub\s*total|total|summary)$", re.IGNORECASE)

# Canonical column auto-mapping aliases for generic POS CSV/XLSX exports
_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "business_date": ("business_date", "date", "order_date", "bill_date", "invoice_date", "created_date", "trading_date"),
    "bill_id": ("bill_id", "order_id", "invoice_no", "invoice_number", "bill_no", "receipt_no", "order_no", "kot_no"),
    "line_id": ("line_id", "line_no", "item_seq", "sr_no"),
    "order_time": ("order_time", "time", "bill_time", "created_time", "timestamp", "order_timestamp"),
    "channel": ("channel", "order_type", "source", "platform", "order_source", "dine_type", "aggregator"),
    "item_name": ("item_name", "item", "product", "product_name", "menu_item", "dish", "description"),
    "size_variant": ("size_variant", "variant", "size", "portion"),
    "category": ("category", "item_category", "menu_category", "group", "department"),
    "qty": ("qty", "quantity", "units", "count", "item_qty"),
    "unit_price_inr": ("unit_price_inr", "unit_price", "price", "rate", "selling_price", "mrp", "item_price"),
    "line_discount_inr": ("line_discount_inr", "line_discount", "item_discount", "discount"),
    "bill_discount_inr": ("bill_discount_inr", "bill_discount", "order_discount", "total_discount"),
    "tax_inr": ("tax_inr", "tax", "gst", "total_tax"),
    "final_bill_inr": ("final_bill_inr", "final_bill", "bill_total", "order_total", "net_amount", "net_sales_inr", "net_sales"),
    "status": ("status", "order_status", "bill_status"),
    "discount_funded_by": ("discount_funded_by", "funded_by", "discount_owner"),
    "commission_inr": ("commission_inr", "commission", "platform_fee", "aggregator_commission"),
}

_CHANNEL_MAP = {
    "dine in": "dine_in",
    "dine-in": "dine_in",
    "dine_in": "dine_in",
    "dinein": "dine_in",
    "counter": "dine_in",
    "table": "dine_in",
    "walk-in": "dine_in",
    "walkin": "dine_in",
    "takeaway": "takeaway",
    "take away": "takeaway",
    "take-away": "takeaway",
    "parcel": "takeaway",
    "pickup": "takeaway",
    "pick up": "takeaway",
    "swiggy": "swiggy",
    "zomato": "zomato",
    "delivery": "other_delivery",
    "other_delivery": "other_delivery",
    "dunzo": "other_delivery",
    "magicpin": "other_delivery",
}

_STATUS_MAP = {
    "fulfilled": "fulfilled",
    "completed": "fulfilled",
    "success": "fulfilled",
    "paid": "fulfilled",
    "billed": "fulfilled",
    "settled": "fulfilled",
    "printed": "fulfilled",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "void": "void",
    "voided": "void",
    "refunded": "refunded",
    "complimentary": "cancelled",
}


def normalize_channel(val: Any) -> str:
    if val is None:
        return "unknown"
    key = str(val).strip().lower()
    if not key:
        return "unknown"
    if key in _CHANNEL_MAP:
        return _CHANNEL_MAP[key]
    for alias, canonical in _CHANNEL_MAP.items():
        if alias in key:
            return canonical
    return "unknown"


def normalize_status(val: Any) -> str:
    if val is None or str(val).strip() == "":
        return "fulfilled"
    key = str(val).strip().lower()
    return _STATUS_MAP.get(key, "fulfilled")


def normalize_item_key(name: str, size_variant: str = "Standard") -> str:
    clean_name = re.sub(r"\s+", " ", str(name or "").strip().lower())
    clean_var = re.sub(r"\s+", " ", str(size_variant or "standard").strip().lower())
    return f"{clean_name}::{clean_var}"


def parse_date_value(raw: Any) -> date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    for fmt in (
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d-%m-%y",
        "%d/%m/%y",
        "%d %b %Y",
        "%d-%b-%Y",
        "%m/%d/%Y",
    ):
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue
    return None


def parse_time_value(raw: Any) -> tuple[str | None, int | None]:
    """Return ('HH:MM', hour_int) or (None, None)."""
    if raw is None or raw == "":
        return None, None
    if isinstance(raw, datetime):
        return raw.strftime("%H:%M"), raw.hour
    if isinstance(raw, time):
        return raw.strftime("%H:%M"), raw.hour
    text = str(raw).strip()
    if not text:
        return None, None
    # Extract time part if full timestamp provided
    if " " in text or "T" in text:
        parts = re.split(r"[ T]", text)
        if len(parts) >= 2:
            text = parts[1]
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M:%S %p"):
        try:
            dt = datetime.strptime(text.upper(), fmt)
            return dt.strftime("%H:%M"), dt.hour
        except ValueError:
            continue
    return None, None


def apply_business_day_cutoff(raw_date: date, time_str: str | None, cutoff_str: str) -> date:
    """Assign past-midnight bills (e.g. 00:35 before 04:00 cutoff) to the previous business day."""
    if not time_str or not cutoff_str:
        return raw_date
    try:
        t_h, t_m = [int(x) for x in time_str.split(":")[:2]]
        c_h, c_m = [int(x) for x in cutoff_str.split(":")[:2]]
        if (t_h, t_m) < (c_h, c_m):
            return raw_date - timedelta(days=1)
    except Exception:
        pass
    return raw_date


def validate_safe_file(filename: str, content: bytes) -> str:
    """Validate extension, byte limits, and XLSX zip-bomb / macro / external-link guards."""
    settings = get_settings()
    if len(content) == 0:
        raise ValueError("Uploaded file is empty")
    if len(content) > settings.max_upload_bytes:
        raise ValueError(f"File exceeds {settings.max_upload_bytes // (1024 * 1024)} MB upload limit")

    lower = filename.lower()
    if lower.endswith(".csv"):
        return "csv"
    if lower.endswith(".xlsx"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                total_uncompressed = 0
                for info in zf.infolist():
                    name_lower = info.filename.lower()
                    if "vbaproject" in name_lower or name_lower.endswith(".bin") and "vba" in name_lower:
                        raise ValueError("Macro-enabled spreadsheets are rejected for security")
                    if "externallinks" in name_lower:
                        raise ValueError("Spreadsheets with external links are rejected for security")
                    total_uncompressed += info.file_size
                    if total_uncompressed > settings.max_expanded_xlsx_bytes:
                        raise ValueError("Spreadsheet expanded size exceeds safety limit")
        except zipfile.BadZipFile as exc:
            raise ValueError("Invalid or corrupted .xlsx file") from exc
        return "xlsx"
    raise ValueError("Only .csv and .xlsx files are supported")


def _clean_header(raw: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(raw or "").strip().lower()).strip("_")


def _detect_header_row(rows: list[list[Any]]) -> int:
    """Skip POS title/filter metadata banners (rows 0..8) and locate the real column header row."""
    all_aliases = {a for aliases in _COLUMN_ALIASES.values() for a in aliases}
    best_idx = 0
    best_score = -1
    for idx, row in enumerate(rows[:10]):
        non_empty = [c for c in row if c is not None and str(c).strip() != ""]
        if len(non_empty) < 2:
            continue
        cleaned = {_clean_header(c) for c in non_empty}
        score = len(cleaned & all_aliases) * 5 + len(non_empty)
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def suggest_column_mapping(headers: list[str]) -> tuple[dict[str, str], list[str]]:
    """Return (canonical_field -> raw_header, pii_columns_dropped)."""
    mapping: dict[str, str] = {}
    pii_dropped: list[str] = []
    cleaned_map: dict[str, str] = {}

    for h in headers:
        if not h or str(h).strip() == "":
            continue
        if is_pii_column(h):
            pii_dropped.append(str(h))
            continue
        cleaned_map[_clean_header(h)] = str(h)

    for canonical, aliases in _COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in cleaned_map:
                mapping[canonical] = cleaned_map[alias]
                break

    return mapping, pii_dropped


def _read_tabular_sheets(filename: str, content: bytes) -> tuple[str, dict[str, list[list[Any]]]]:
    """Read CSV or XLSX into raw row matrices preserving IDs as strings."""
    kind = validate_safe_file(filename, content)
    if kind == "csv":
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        rows = [row for row in reader if any(str(c).strip() for c in row)]
        return "csv", {"Sales": rows}

    wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    sheets: dict[str, list[list[Any]]] = {}
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        s_rows = []
        for row in ws.iter_rows(values_only=True):
            if any(c is not None and str(c).strip() != "" for c in row):
                s_rows.append(list(row))
        sheets[sheet_name] = s_rows
    wb.close()
    return "xlsx", sheets


@dataclass
class PreviewResult:
    source_type: str
    sheets_detected: list[str]
    headers: list[str]
    suggested_mapping: dict[str, str]
    pii_columns_dropped: list[str]
    sample_rows: list[dict[str, Any]]
    row_count_estimate: int
    warnings: list[str] = field(default_factory=list)


def preview_upload(filename: str, content: bytes) -> PreviewResult:
    """Inspect a CSV or XLSX file safely without mutating the database."""
    _, sheets = _read_tabular_sheets(filename, content)
    sheet_names = list(sheets.keys())
    lower_names = {s.lower(): s for s in sheet_names}

    is_pilot_workbook = "sales" in lower_names and ("daily" in lower_names or "costs" in lower_names or "setup" in lower_names)
    primary_sheet = lower_names.get("sales") or lower_names.get("daily") or sheet_names[0]
    rows = sheets.get(primary_sheet, [])
    if not rows:
        raise ValueError("No readable data rows found in uploaded file")

    header_idx = _detect_header_row(rows)
    raw_headers = [str(c).strip() if c is not None else "" for c in rows[header_idx]]
    mapping, pii_dropped = suggest_column_mapping(raw_headers)

    data_rows = rows[header_idx + 1 :]
    sample_dicts: list[dict[str, Any]] = []
    for r in data_rows[:8]:
        row_obj: dict[str, Any] = {}
        for col_i, h in enumerate(raw_headers):
            if not h or h in pii_dropped:
                continue
            val = r[col_i] if col_i < len(r) else ""
            row_obj[h] = str(val) if val is not None else ""
        sample_dicts.append(row_obj)

    warnings: list[str] = []
    if pii_dropped:
        warnings.append(f"Customer/payment PII columns will be dropped before storage: {', '.join(pii_dropped)}")
    if "business_date" not in mapping:
        warnings.append("Could not auto-detect a Date column — please confirm column mapping before committing.")
    if "item_name" not in mapping and "final_bill_inr" in mapping:
        source_type = "daily_summary"
        warnings.append("No Item Name column detected — file will be imported as Tier 1 Daily Summary.")
    elif is_pilot_workbook:
        source_type = "pilot_workbook"
    else:
        source_type = "pos_sales"

    if source_type != "daily_summary" and "bill_id" not in mapping:
        warnings.append("No Bill/Order ID detected — AOV and co-purchase analysis will remain locked (Tier 2).")
    if source_type != "daily_summary" and "order_time" not in mapping:
        warnings.append("No Order Time column detected — hourly demand analysis will remain locked.")

    return PreviewResult(
        source_type=source_type,
        sheets_detected=sheet_names,
        headers=[h for h in raw_headers if h and h not in pii_dropped],
        suggested_mapping=mapping,
        pii_columns_dropped=pii_dropped,
        sample_rows=sample_dicts,
        row_count_estimate=len(data_rows),
        warnings=warnings,
    )


def _sheet_to_dicts(rows: list[list[Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    if not rows:
        return [], []
    header_idx = _detect_header_row(rows)
    headers = [str(c).strip() if c is not None else "" for c in rows[header_idx]]
    pii_dropped = [h for h in headers if h and is_pii_column(h)]
    out: list[dict[str, Any]] = []
    for raw_idx, r in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        # Skip footer totals rows
        first_non_empty = next((str(c).strip() for c in r if c is not None and str(c).strip() != ""), "")
        if _TOTAL_ROW_RE.match(first_non_empty):
            continue
        item: dict[str, Any] = {"__row_num__": raw_idx}
        for i, h in enumerate(headers):
            if not h or h in pii_dropped:
                continue
            item[h] = r[i] if i < len(r) else None
        out.append(item)
    return out, pii_dropped


def _id_str(val: Any) -> str:
    """Preserve leading zeros on IDs like '0042'."""
    if val is None:
        return ""
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val).strip()


def commit_upload(
    db: Session,
    *,
    tenant_id: UUID,
    outlet: Outlet,
    upload: DataUpload,
    filename: str,
    content: bytes,
    column_map: dict[str, str] | None = None,
    tax_basis_override: str | None = None,
) -> dict[str, Any]:
    """Parse, validate, deduplicate, and commit CSV/XLSX into tenant-scoped tables."""
    _, sheets = _read_tabular_sheets(filename, content)
    lower_sheets = {k.lower(): k for k in sheets}

    tax_basis = tax_basis_override or outlet.tax_basis
    gst_rate = Decimal(outlet.gst_rate_bps) / Decimal("10000")  # e.g., 500 bps -> 0.05

    all_pii_dropped: set[str] = set()
    rows_total = 0
    rows_imported = 0
    rows_skipped_dupe = 0
    rows_errored = 0
    seen_dates: list[date] = []

    # 1. Optional Setup sheet updates (channel commission defaults & tax basis)
    if "setup" in lower_sheets:
        setup_rows, _ = _sheet_to_dicts(sheets[lower_sheets["setup"]])
        kv = {str(r.get("field") or "").strip().lower(): str(r.get("value") or "").strip() for r in setup_rows}
        if kv.get("business_day_cutoff") and re.match(r"^\d{2}:\d{2}$", kv["business_day_cutoff"]):
            outlet.business_day_cutoff = kv["business_day_cutoff"]
        if kv.get("tax_basis") in ("exclusive", "inclusive") and not tax_basis_override:
            outlet.tax_basis = kv["tax_basis"]
            tax_basis = kv["tax_basis"]
        ch_defaults = dict(outlet.channel_defaults_json or {})
        if kv.get("swiggy_commission_pct"):
            try:
                ch_defaults.setdefault("swiggy", {})["commission_pct"] = float(kv["swiggy_commission_pct"])
            except ValueError:
                pass
        if kv.get("zomato_commission_pct"):
            try:
                ch_defaults.setdefault("zomato", {})["commission_pct"] = float(kv["zomato_commission_pct"])
            except ValueError:
                pass
        outlet.channel_defaults_json = ch_defaults

    # 2. Optional Daily sheet (Control totals kept strictly separate from transaction lines)
    if "daily" in lower_sheets:
        daily_rows, pii = _sheet_to_dicts(sheets[lower_sheets["daily"]])
        all_pii_dropped.update(pii)
        for r in daily_rows:
            bdate = parse_date_value(r.get("business_date") or r.get("date"))
            if not bdate:
                continue
            seen_dates.append(bdate)
            open_status = str(r.get("open_status") or "open").strip().lower()
            if open_status not in ("open", "closed", "unknown"):
                open_status = "open"
            net_paise = rupees_to_paise(r.get("net_sales_inr") or r.get("net_sales")) if r.get("net_sales_inr") not in (None, "") or r.get("net_sales") not in (None, "") else None
            bills_raw = r.get("fulfilled_bills") or r.get("bills") or r.get("orders")
            bills_cnt = int(float(bills_raw)) if bills_raw not in (None, "") else None

            existing_ctrl = db.scalars(
                select(DailyControlTotal).where(
                    DailyControlTotal.outlet_id == outlet.id,
                    DailyControlTotal.business_date == bdate,
                )
            ).first()
            if existing_ctrl:
                existing_ctrl.open_status = open_status
                existing_ctrl.net_sales_paise = net_paise
                existing_ctrl.fulfilled_bills = bills_cnt
                existing_ctrl.open_time = str(r.get("open_time") or "").strip() or existing_ctrl.open_time
                existing_ctrl.close_time = str(r.get("close_time") or "").strip() or existing_ctrl.close_time
                existing_ctrl.notes = str(r.get("notes") or "").strip() or existing_ctrl.notes
                existing_ctrl.upload_id = upload.id
            else:
                db.add(
                    DailyControlTotal(
                        tenant_id=tenant_id,
                        outlet_id=outlet.id,
                        upload_id=upload.id,
                        business_date=bdate,
                        open_status=open_status,
                        net_sales_paise=net_paise,
                        fulfilled_bills=bills_cnt,
                        open_time=str(r.get("open_time") or "").strip() or None,
                        close_time=str(r.get("close_time") or "").strip() or None,
                        notes=str(r.get("notes") or "").strip() or None,
                    )
                )

    # Cache existing menu items & aliases for fast resolution
    existing_items = db.scalars(select(MenuItem).where(MenuItem.outlet_id == outlet.id)).all()
    menu_by_key: dict[str, MenuItem] = {normalize_item_key(m.canonical_name, m.size_variant): m for m in existing_items}
    aliases = db.scalars(select(MenuItemAlias).where(MenuItemAlias.outlet_id == outlet.id)).all()
    alias_to_item_id: dict[str, UUID] = {a.raw_name_normalized: a.menu_item_id for a in aliases}
    menu_by_id: dict[UUID, MenuItem] = {m.id: m for m in existing_items}

    def get_or_create_menu_item(raw_name: str, variant: str, category: str, price_paise: int, bdate: date) -> MenuItem:
        key = normalize_item_key(raw_name, variant)
        if key in alias_to_item_id and alias_to_item_id[key] in menu_by_id:
            return menu_by_id[alias_to_item_id[key]]
        if key in menu_by_key:
            mi = menu_by_key[key]
            if mi.first_seen_date is None or bdate < mi.first_seen_date:
                mi.first_seen_date = bdate
            return mi
        mi = MenuItem(
            tenant_id=tenant_id,
            outlet_id=outlet.id,
            canonical_name=raw_name.strip(),
            size_variant=(variant or "Standard").strip(),
            category=(category or "Uncategorised").strip(),
            standard_price_paise=price_paise,
            first_seen_date=bdate,
        )
        db.add(mi)
        db.flush()
        menu_by_key[key] = mi
        menu_by_id[mi.id] = mi
        return mi

    # 3. Sales sheet (or primary CSV/XLSX sheet)
    sales_sheet_name = lower_sheets.get("sales") or (None if "daily" in lower_sheets and len(sheets) == 1 else list(sheets.keys())[0])
    if sales_sheet_name and sales_sheet_name.lower() != "daily":
        sales_rows, pii = _sheet_to_dicts(sheets[sales_sheet_name])
        all_pii_dropped.update(pii)

        # Build column map
        raw_headers = [k for k in (sales_rows[0].keys() if sales_rows else []) if k != "__row_num__"]
        auto_map, _ = suggest_column_mapping(raw_headers)
        effective_map = {**auto_map, **(column_map or {})}

        def col(row: dict[str, Any], canonical: str) -> Any:
            mapped = effective_map.get(canonical)
            if mapped and mapped in row:
                return row[mapped]
            return row.get(canonical)

        # Group line rows into orders (or synthetic per-row order when bill_id is absent)
        grouped_orders: dict[str, list[dict[str, Any]]] = defaultdict(list)

        for idx, r in enumerate(sales_rows):
            rows_total += 1
            row_num = r["__row_num__"]
            raw_date = parse_date_value(col(r, "business_date"))
            if not raw_date:
                rows_errored += 1
                db.add(
                    UploadRowError(
                        tenant_id=tenant_id,
                        upload_id=upload.id,
                        sheet_name=sales_sheet_name,
                        row_number=row_num,
                        error_code="INVALID_DATE",
                        error_detail="Missing or unrecognized business/order date",
                        sanitized_preview=str(col(r, "item_name") or "")[:120],
                    )
                )
                continue

            time_str, hour_int = parse_time_value(col(r, "order_time"))
            bdate = apply_business_day_cutoff(raw_date, time_str, outlet.business_day_cutoff)
            seen_dates.append(bdate)

            item_name = str(col(r, "item_name") or "").strip()
            # Handle daily-summary-only CSV cleanly if no item_name column exists
            if not item_name and "item_name" not in effective_map:
                net_paise = rupees_to_paise(col(r, "final_bill_inr"))
                if tax_basis == "inclusive" and gst_rate > 0:
                    net_paise = int((Decimal(net_paise) / (Decimal("1") + gst_rate)).quantize(Decimal("1")))
                existing_ctrl = db.scalars(
                    select(DailyControlTotal).where(
                        DailyControlTotal.outlet_id == outlet.id,
                        DailyControlTotal.business_date == bdate,
                    )
                ).first()
                if existing_ctrl:
                    existing_ctrl.net_sales_paise = net_paise
                else:
                    db.add(
                        DailyControlTotal(
                            tenant_id=tenant_id,
                            outlet_id=outlet.id,
                            upload_id=upload.id,
                            business_date=bdate,
                            open_status="open",
                            net_sales_paise=net_paise,
                        )
                    )
                rows_imported += 1
                continue

            if not item_name:
                rows_errored += 1
                db.add(
                    UploadRowError(
                        tenant_id=tenant_id,
                        upload_id=upload.id,
                        sheet_name=sales_sheet_name,
                        row_number=row_num,
                        error_code="MISSING_ITEM",
                        error_detail="Item name is blank",
                    )
                )
                continue

            bill_id = _id_str(col(r, "bill_id"))
            channel = normalize_channel(col(r, "channel"))
            order_group_key = f"{bdate.isoformat()}|{channel}|{bill_id}" if bill_id else f"ROW|{bdate.isoformat()}|{channel}|{idx}"
            grouped_orders[order_group_key].append(
                {
                    "row_num": row_num,
                    "business_date": bdate,
                    "bill_id": bill_id or None,
                    "line_ref": _id_str(col(r, "line_id")) or str(len(grouped_orders[order_group_key]) + 1),
                    "order_time": time_str,
                    "order_hour": hour_int,
                    "channel": channel,
                    "item_name": item_name,
                    "size_variant": str(col(r, "size_variant") or "Standard").strip() or "Standard",
                    "category": str(col(r, "category") or "Uncategorised").strip() or "Uncategorised",
                    "qty_raw": col(r, "qty"),
                    "unit_price_raw": col(r, "unit_price_inr"),
                    "line_disc_raw": col(r, "line_discount_inr"),
                    "bill_disc_raw": col(r, "bill_discount_inr"),
                    "tax_raw": col(r, "tax_inr"),
                    "final_bill_raw": col(r, "final_bill_inr"),
                    "status": normalize_status(col(r, "status")),
                    "discount_funded_by": str(col(r, "discount_funded_by") or "cafe").strip().lower() or "cafe",
                    "commission_raw": col(r, "commission_inr"),
                }
            )

        # Load existing order idempotency keys for fast duplicate detection
        existing_order_keys = set(
            db.scalars(select(Order.idempotency_key).where(Order.outlet_id == outlet.id)).all()
        )
        channel_defaults = outlet.channel_defaults_json or {}

        for group_key, lines in grouped_orders.items():
            first = lines[0]
            bdate = first["business_date"]
            bill_id = first["bill_id"]
            channel = first["channel"]
            status = first["status"]

            # Compute deterministic order idempotency key
            if bill_id:
                raw_key = f"{tenant_id}|{outlet.id}|{bdate.isoformat()}|{channel}|{bill_id}"
            else:
                sig = "|".join(f"{ln['item_name']}:{ln['qty_raw']}:{ln['unit_price_raw']}" for ln in lines)
                raw_key = f"{tenant_id}|{outlet.id}|{bdate.isoformat()}|{first['order_time'] or ''}|{channel}|{sig}"
            order_idemp = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

            if order_idemp in existing_order_keys:
                rows_skipped_dupe += len(lines)
                continue

            # Parse line monetary values in exact paise
            parsed_lines: list[dict[str, Any]] = []
            order_gross_paise = 0
            sum_line_disc_paise = 0
            bill_disc_paise = 0
            tax_paise = 0
            explicit_comm_paise = 0
            has_explicit_comm = False

            line_parse_failed = False
            for ln in lines:
                try:
                    qty = int(round(float(ln["qty_raw"]))) if ln["qty_raw"] not in (None, "") else 1
                    if qty <= 0:
                        qty = 1
                    unit_price_paise = rupees_to_paise(ln["unit_price_raw"])
                    if unit_price_paise == 0 and ln["final_bill_raw"] not in (None, "") and len(lines) == 1:
                        unit_price_paise = rupees_to_paise(ln["final_bill_raw"]) // max(1, qty)
                    line_disc_paise = rupees_to_paise(ln["line_disc_raw"])
                    if ln["bill_disc_raw"] not in (None, ""):
                        bill_disc_paise += rupees_to_paise(ln["bill_disc_raw"])
                    if ln["tax_raw"] not in (None, ""):
                        tax_paise += rupees_to_paise(ln["tax_raw"])
                    if ln["commission_raw"] not in (None, ""):
                        c_val = rupees_to_paise(ln["commission_raw"])
                        if c_val > 0:
                            has_explicit_comm = True
                            explicit_comm_paise += c_val
                except ValueError as exc:
                    rows_errored += 1
                    db.add(
                        UploadRowError(
                            tenant_id=tenant_id,
                            upload_id=upload.id,
                            sheet_name=sales_sheet_name,
                            row_number=ln["row_num"],
                            error_code="INVALID_AMOUNT",
                            error_detail=str(exc),
                            sanitized_preview=ln["item_name"][:120],
                        )
                    )
                    line_parse_failed = True
                    break

                # Back out GST if uploaded prices are tax-inclusive
                if tax_basis == "inclusive" and gst_rate > 0:
                    divisor = Decimal("1") + gst_rate
                    unit_price_paise = int((Decimal(unit_price_paise) / divisor).quantize(Decimal("1")))
                    line_disc_paise = int((Decimal(line_disc_paise) / divisor).quantize(Decimal("1")))

                line_gross = unit_price_paise * qty
                pre_bill_disc_val = max(0, line_gross - line_disc_paise)
                order_gross_paise += line_gross
                sum_line_disc_paise += line_disc_paise
                parsed_lines.append(
                    {
                        **ln,
                        "qty": qty,
                        "unit_price_paise": unit_price_paise,
                        "line_disc_paise": line_disc_paise,
                        "pre_bill_disc_val": pre_bill_disc_val,
                    }
                )

            if line_parse_failed or not parsed_lines:
                continue

            if tax_basis == "inclusive" and gst_rate > 0 and bill_disc_paise > 0:
                bill_disc_paise = int((Decimal(bill_disc_paise) / (Decimal("1") + gst_rate)).quantize(Decimal("1")))

            # Deterministically allocate bill-level discount proportionally across lines (exact paise sum)
            weights = [pl["pre_bill_disc_val"] for pl in parsed_lines]
            alloc_bill_discs = allocate_paise_proportionally(bill_disc_paise, weights)

            line_net_values = [
                max(0, pl["pre_bill_disc_val"] - alloc_bill_discs[i]) for i, pl in enumerate(parsed_lines)
            ]
            order_net_sales_paise = sum(line_net_values)
            total_discount_paise = sum_line_disc_paise + bill_disc_paise

            # Channel commission (explicit or estimated from outlet channel_defaults)
            commission_is_estimated = False
            if status != "fulfilled":
                order_commission_paise = 0
            elif has_explicit_comm:
                order_commission_paise = explicit_comm_paise
            else:
                pct = float((channel_defaults.get(channel) or {}).get("commission_pct") or 0.0)
                if pct > 0:
                    order_commission_paise = int(
                        (Decimal(order_net_sales_paise) * Decimal(str(pct)) / Decimal("100")).quantize(Decimal("1"))
                    )
                    commission_is_estimated = True
                else:
                    order_commission_paise = 0

            alloc_comms = allocate_paise_proportionally(order_commission_paise, line_net_values)
            order_realised_paise = order_net_sales_paise - order_commission_paise

            order_row = Order(
                tenant_id=tenant_id,
                outlet_id=outlet.id,
                upload_id=upload.id,
                external_order_id=bill_id,
                idempotency_key=order_idemp,
                business_date=bdate,
                order_time=first["order_time"],
                order_hour=first["order_hour"],
                channel=channel,
                status=status,
                discount_funded_by=first["discount_funded_by"],
                gross_amount_paise=order_gross_paise,
                discount_amount_paise=total_discount_paise,
                tax_amount_paise=tax_paise,
                commission_amount_paise=order_commission_paise,
                commission_is_estimated=commission_is_estimated,
                net_sales_paise=order_net_sales_paise,
                realised_revenue_paise=order_realised_paise,
            )
            db.add(order_row)
            db.flush()
            existing_order_keys.add(order_idemp)

            for i, pl in enumerate(parsed_lines):
                mi = get_or_create_menu_item(
                    pl["item_name"],
                    pl["size_variant"],
                    pl["category"],
                    pl["unit_price_paise"],
                    bdate,
                )
                line_net = line_net_values[i]
                line_comm = alloc_comms[i]
                line_idemp = hashlib.sha256(
                    f"{order_idemp}|{pl['line_ref']}|{i}|{pl['item_name']}".encode("utf-8")
                ).hexdigest()
                db.add(
                    OrderItem(
                        tenant_id=tenant_id,
                        outlet_id=outlet.id,
                        order_id=order_row.id,
                        menu_item_id=mi.id,
                        idempotency_key=line_idemp,
                        line_ref=pl["line_ref"],
                        raw_item_name=pl["item_name"],
                        size_variant=pl["size_variant"],
                        category=mi.category,
                        qty=pl["qty"],
                        unit_list_price_paise=pl["unit_price_paise"],
                        line_discount_paise=pl["line_disc_paise"],
                        allocated_bill_discount_paise=alloc_bill_discs[i],
                        line_net_sales_paise=line_net,
                        allocated_commission_paise=line_comm,
                        line_realised_revenue_paise=line_net - line_comm,
                    )
                )
                rows_imported += 1

    # 4. Optional Costs sheet (effective-dated non-overlapping snapshots with low/high bounds)
    costs_imported = 0
    if "costs" in lower_sheets:
        cost_rows, pii = _sheet_to_dicts(sheets[lower_sheets["costs"]])
        all_pii_dropped.update(pii)
        for r in cost_rows:
            iname = str(r.get("item_name") or "").strip()
            if not iname:
                continue
            var = str(r.get("size_variant") or "Standard").strip() or "Standard"
            cat = str(r.get("category") or "Uncategorised").strip() or "Uncategorised"
            ch = str(r.get("channel") or "all").strip().lower() or "all"
            if ch != "all":
                ch = normalize_channel(ch)
            eff_from = parse_date_value(r.get("effective_from")) or date(2026, 1, 1)
            eff_to = parse_date_value(r.get("effective_to"))
            ing = rupees_to_paise(r.get("ingredient_cost_inr"))
            pkg = rupees_to_paise(r.get("packaging_cost_inr"))
            other = rupees_to_paise(r.get("other_variable_cost_inr"))
            low = rupees_to_paise(r.get("lower_total_cost_inr")) if r.get("lower_total_cost_inr") not in (None, "") else None
            high = rupees_to_paise(r.get("upper_total_cost_inr")) if r.get("upper_total_cost_inr") not in (None, "") else None

            mi = get_or_create_menu_item(iname, var, cat, 0, eff_from)
            # Close or replace matching effective_from snapshot to prevent overlapping intervals
            existing_cost = db.scalars(
                select(ItemCostSnapshot).where(
                    ItemCostSnapshot.outlet_id == outlet.id,
                    ItemCostSnapshot.menu_item_id == mi.id,
                    ItemCostSnapshot.channel == ch,
                    ItemCostSnapshot.effective_from == eff_from,
                )
            ).first()
            if existing_cost:
                existing_cost.effective_to = eff_to
                existing_cost.ingredient_cost_paise = ing
                existing_cost.packaging_cost_paise = pkg
                existing_cost.other_variable_cost_paise = other
                existing_cost.lower_total_cost_paise = low
                existing_cost.upper_total_cost_paise = high
                existing_cost.cost_source = str(r.get("cost_source") or "owner_estimate")
            else:
                db.add(
                    ItemCostSnapshot(
                        tenant_id=tenant_id,
                        outlet_id=outlet.id,
                        menu_item_id=mi.id,
                        channel=ch,
                        effective_from=eff_from,
                        effective_to=eff_to,
                        ingredient_cost_paise=ing,
                        packaging_cost_paise=pkg,
                        other_variable_cost_paise=other,
                        lower_total_cost_paise=low,
                        upper_total_cost_paise=high,
                        cost_source=str(r.get("cost_source") or "owner_estimate"),
                    )
                )
            costs_imported += 1

    # 5. Optional Adjustments sheet (linked refunds preserving prepared-unit ingredient usage)
    adjustments_imported = 0
    if "adjustments" in lower_sheets:
        adj_rows, pii = _sheet_to_dicts(sheets[lower_sheets["adjustments"]])
        all_pii_dropped.update(pii)
        for r in adj_rows:
            ref = _id_str(r.get("adjustment_id"))
            tdate = parse_date_value(r.get("transaction_date"))
            if not ref or not tdate:
                continue
            existing_adj = db.scalars(
                select(OrderAdjustment).where(
                    OrderAdjustment.outlet_id == outlet.id,
                    OrderAdjustment.adjustment_ref == ref,
                )
            ).first()
            if existing_adj:
                continue
            was_prep_raw = str(r.get("was_prepared") or "yes").strip().lower()
            db.add(
                OrderAdjustment(
                    tenant_id=tenant_id,
                    outlet_id=outlet.id,
                    adjustment_ref=ref,
                    transaction_date=tdate,
                    original_bill_id=_id_str(r.get("original_bill_id")) or None,
                    original_line_ref=_id_str(r.get("original_line_id")) or None,
                    amount_paise=rupees_to_paise(r.get("amount_inr")),
                    returned_qty=int(float(r.get("returned_qty") or 0)),
                    was_prepared=was_prep_raw in ("yes", "true", "1", "y"),
                    funded_by=str(r.get("funded_by") or "cafe").strip().lower(),
                    reason=str(r.get("reason") or "").strip() or None,
                )
            )
            adjustments_imported += 1

    upload.rows_total = rows_total
    upload.rows_imported = rows_imported
    upload.rows_skipped_dupe = rows_skipped_dupe
    upload.rows_errored = rows_errored
    upload.date_min = min(seen_dates) if seen_dates else None
    upload.date_max = max(seen_dates) if seen_dates else None
    upload.pii_columns_dropped_json = sorted(all_pii_dropped)
    upload.status = "warning" if rows_errored > 0 else "verified"
    db.flush()

    return {
        "upload_id": str(upload.id),
        "status": upload.status,
        "rows_total": rows_total,
        "rows_imported": rows_imported,
        "rows_skipped_dupe": rows_skipped_dupe,
        "rows_errored": rows_errored,
        "costs_imported": costs_imported,
        "adjustments_imported": adjustments_imported,
        "pii_columns_dropped": sorted(all_pii_dropped),
        "date_min": upload.date_min.isoformat() if upload.date_min else None,
        "date_max": upload.date_max.isoformat() if upload.date_max else None,
    }
