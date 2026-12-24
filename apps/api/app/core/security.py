"""Authentication, JWT sessions, PII column detection, and PII text scrubbing."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from passlib.context import CryptContext

from app.core.config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Columns dropped in-memory during parsing before database persistence
_PII_COLUMN_KEYWORDS = (
    "customer_name",
    "cust_name",
    "guest_name",
    "buyer_name",
    "phone",
    "mobile",
    "contact_no",
    "whatsapp",
    "email",
    "e-mail",
    "address",
    "delivery_address",
    "street",
    "pincode",
    "gstin",
    "customer_gst",
    "pan",
    "aadhaar",
    "aadhar",
    "card_number",
    "upi_id",
    "vpa",
    "bank_account",
    "ifsc",
)

_INDIAN_PHONE_RE = re.compile(r"(?:\+91[\-\s]?)?[6-9]\d{4}[\-\s]?\d{5}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_UPI_RE = re.compile(r"\b[a-zA-Z0-9.\-_]{2,}@[a-zA-Z]{2,}\b")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_access_token(user_id: str, email: str, tenant_id: str | None = None) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "tid": tenant_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def is_pii_column(column_name: str) -> bool:
    """Return True if a spreadsheet header likely contains customer or payment PII."""
    normalized = re.sub(r"[^a-z0-9]+", "_", str(column_name).strip().lower()).strip("_")
    if normalized in ("customer", "guest", "name", "contact"):
        return True
    return any(keyword in normalized for keyword in _PII_COLUMN_KEYWORDS)


def scrub_pii_text(text: str | None) -> str:
    """Mask phone numbers, email addresses, and UPI IDs in free-text customer feedback."""
    if not text:
        return ""
    cleaned = _EMAIL_RE.sub("[redacted-email]", str(text))
    cleaned = _INDIAN_PHONE_RE.sub("[redacted-phone]", cleaned)
    cleaned = _UPI_RE.sub("[redacted-handle]", cleaned)
    return cleaned.strip()
