"""FastAPI dependencies enforcing authentication, tenant membership, and transaction-local RLS."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db, set_tenant_rls
from app.core.security import decode_access_token
from app.models.access import Outlet, Tenant, TenantMembership, User


@dataclass
class TenantContext:
    user: User
    tenant: Tenant
    outlet: Outlet
    membership: TenantMembership
    db: Session


def _extract_token(
    authorization: str | None = Header(default=None),
    cga_session: str | None = Cookie(default=None),
) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    if cga_session:
        return cga_session
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")


def get_tenant_context(
    token: str = Depends(_extract_token),
    x_outlet_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> TenantContext:
    """Resolve user, verify tenant membership, set transaction-local RLS, and load active outlet."""
    try:
        payload = decode_access_token(token)
        user_id = UUID(payload["sub"])
        tid_str = payload.get("tid")
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session") from exc

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive")

    membership_stmt = select(TenantMembership).where(TenantMembership.user_id == user.id)
    if tid_str:
        membership_stmt = membership_stmt.where(TenantMembership.tenant_id == UUID(tid_str))
    membership = db.scalars(membership_stmt).first()
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No active café workspace membership")

    tenant = db.get(Tenant, membership.tenant_id)
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")

    # Enforce PostgreSQL Row-Level Security for this transaction BEFORE querying any business table
    set_tenant_rls(db, tenant.id)

    outlet_stmt = select(Outlet).where(Outlet.tenant_id == tenant.id)
    if x_outlet_id:
        try:
            outlet_stmt = outlet_stmt.where(Outlet.id == UUID(x_outlet_id))
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid outlet ID") from exc
    outlet = db.scalars(outlet_stmt).first()
    if not outlet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outlet not found in workspace")

    return TenantContext(user=user, tenant=tenant, outlet=outlet, membership=membership, db=db)


def set_session_cookie(response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
    )
