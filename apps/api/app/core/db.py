"""Database engine, sessions, and transaction-local PostgreSQL Row-Level Security helpers."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

# Primary runtime engine uses the NOBYPASSRLS role (cafe_app)
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

# Separate owner engine strictly for migrations, seeding, and admin housekeeping
migration_engine = create_engine(
    settings.database_migration_url,
    pool_pre_ping=True,
    future=True,
)
MigrationSessionLocal = sessionmaker(bind=migration_engine, autoflush=False, autocommit=False, expire_on_commit=False)


def set_tenant_rls(db: Session, tenant_id: UUID | str) -> None:
    """Set PostgreSQL transaction-local tenant context via set_config(..., true).

    The third argument `true` makes the setting strictly transaction-local (equivalent to SET LOCAL),
    so pooled connections can NEVER leak tenant context across requests.
    """
    tid = str(UUID(str(tenant_id)))
    db.execute(text("SELECT set_config('app.current_tenant_id', :tid, true)"), {"tid": tid})


def get_db() -> Generator[Session, None, None]:
    """Yield a clean database session for unauthenticated or cross-lookup auth routes."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def tenant_session(tenant_id: UUID | str) -> Generator[Session, None, None]:
    """Context manager for background workers executing inside a tenant's RLS scope."""
    db = SessionLocal()
    try:
        set_tenant_rls(db, tenant_id)
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
