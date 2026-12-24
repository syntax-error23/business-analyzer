-- Create non-superuser, NOBYPASSRLS runtime role for strict PostgreSQL Row-Level Security.
-- Alembic migrations run as POSTGRES_SUPERUSER (table owner), while FastAPI and the worker
-- run exclusively as cafe_app with NOBYPASSRLS and FORCE ROW LEVEL SECURITY on every tenant table.

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'cafe_app') THEN
        CREATE ROLE cafe_app LOGIN PASSWORD 'change_me_app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE cafe_analyzer TO cafe_app;
GRANT USAGE ON SCHEMA public TO cafe_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO cafe_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO cafe_app;
