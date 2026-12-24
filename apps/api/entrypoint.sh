#!/usr/bin/env sh
set -eu

# Run Alembic migrations using the privileged migration role (table owner)
# before launching the API server or worker as the NOBYPASSRLS runtime role.
if [ "${RUN_MIGRATIONS:-true}" = "true" ] && [ "${1:-}" = "uvicorn" ]; then
  echo "Running Alembic migrations..."
  alembic upgrade head
  if [ "${SEED_DEMO_ON_START:-true}" = "true" ]; then
    echo "Ensuring demo workspace is seeded..."
    python -m app.seed_demo
  fi
fi

exec "$@"
