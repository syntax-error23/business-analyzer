"""Initial multi-tenant schema with PostgreSQL Row-Level Security (RLS) on all business tables."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.models import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

RLS_TABLES = [
    "outlets",
    "consent_records",
    "upload_mappings",
    "data_uploads",
    "upload_row_errors",
    "daily_control_totals",
    "menu_items",
    "menu_item_aliases",
    "item_cost_snapshots",
    "orders",
    "order_items",
    "order_adjustments",
    "calendar_notes",
    "customer_feedback",
    "feedback_aspects",
    "analysis_snapshots",
    "action_recommendations",
    "weekly_reports",
]


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    # Ensure cafe_app role has table permissions (when created via init-roles.sql)
    op.execute(
        sa.text(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'cafe_app') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO cafe_app;
                    GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO cafe_app;
                END IF;
            END
            $$;
            """
        )
    )

    # Enforce strict default-deny PostgreSQL Row-Level Security on every tenant business table
    for table in RLS_TABLES:
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;"))
        op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};"))
        op.execute(
            sa.text(
                f"""
                CREATE POLICY tenant_isolation_{table} ON {table}
                USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid);
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
