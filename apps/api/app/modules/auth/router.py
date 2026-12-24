"""Authentication routes: register café workspace, login, logout, current session."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db, set_tenant_rls
from app.core.security import create_access_token, hash_password, verify_password
from app.models.access import ConsentRecord, Outlet, Tenant, TenantMembership, User
from app.modules.auth.deps import TenantContext, get_tenant_context, set_session_cookie

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    cafe_name: str = Field(min_length=2, max_length=140)
    neighborhood: str = Field(default="Kompally", max_length=100)
    city: str = Field(default="Hyderabad", max_length=80)
    ai_processing_consented: bool = False


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    access_token: str
    user_id: str
    email: str
    full_name: str
    tenant_id: str
    tenant_name: str
    outlet_id: str
    outlet_name: str
    role: str
    ai_processing_consented: bool


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    existing = db.scalars(select(User).where(User.email == payload.email.lower())).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    tenant = Tenant(
        name=payload.cafe_name.strip(),
        city=payload.city.strip(),
        neighborhood=payload.neighborhood.strip(),
        ai_processing_consented=payload.ai_processing_consented,
    )
    db.add_all([user, tenant])
    db.flush()

    membership = TenantMembership(tenant_id=tenant.id, user_id=user.id, role="owner")
    db.add(membership)
    db.flush()

    # Set RLS before inserting tenant-scoped outlet & consent rows
    set_tenant_rls(db, tenant.id)
    outlet = Outlet(tenant_id=tenant.id, name=f"{payload.cafe_name.strip()} — {payload.neighborhood.strip()}")
    consent = ConsentRecord(
        tenant_id=tenant.id,
        consent_type="ai_processing",
        granted=payload.ai_processing_consented,
        recorded_by_user_id=user.id,
        notes="Initial signup choice (off by default unless opted in)",
    )
    db.add_all([outlet, consent])
    db.commit()

    token = create_access_token(str(user.id), user.email, str(tenant.id))
    set_session_cookie(response, token)
    return AuthResponse(
        access_token=token,
        user_id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        tenant_id=str(tenant.id),
        tenant_name=tenant.name,
        outlet_id=str(outlet.id),
        outlet_name=outlet.name,
        role=membership.role,
        ai_processing_consented=tenant.ai_processing_consented,
    )


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    user = db.scalars(select(User).where(User.email == payload.email.lower())).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    membership = db.scalars(select(TenantMembership).where(TenantMembership.user_id == user.id)).first()
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No workspace assigned to this account")

    tenant = db.get(Tenant, membership.tenant_id)
    assert tenant is not None
    set_tenant_rls(db, tenant.id)
    outlet = db.scalars(select(Outlet).where(Outlet.tenant_id == tenant.id)).first()
    assert outlet is not None

    token = create_access_token(str(user.id), user.email, str(tenant.id))
    set_session_cookie(response, token)
    return AuthResponse(
        access_token=token,
        user_id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        tenant_id=str(tenant.id),
        tenant_name=tenant.name,
        outlet_id=str(outlet.id),
        outlet_name=outlet.name,
        role=membership.role,
        ai_processing_consented=tenant.ai_processing_consented,
    )


@router.post("/logout")
def logout(response: Response) -> dict[str, bool]:
    settings = get_settings()
    response.delete_cookie(key=settings.cookie_name, path="/")
    return {"ok": True}


@router.get("/me", response_model=AuthResponse)
def me(ctx: TenantContext = Depends(get_tenant_context)) -> AuthResponse:
    token = create_access_token(str(ctx.user.id), ctx.user.email, str(ctx.tenant.id))
    return AuthResponse(
        access_token=token,
        user_id=str(ctx.user.id),
        email=ctx.user.email,
        full_name=ctx.user.full_name,
        tenant_id=str(ctx.tenant.id),
        tenant_name=ctx.tenant.name,
        outlet_id=str(ctx.outlet.id),
        outlet_name=ctx.outlet.name,
        role=ctx.membership.role,
        ai_processing_consented=ctx.tenant.ai_processing_consented,
    )
