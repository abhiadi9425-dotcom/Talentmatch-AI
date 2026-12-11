#!/bin/sh
set -eu

: "${DATABASE_URL:?Set DATABASE_URL from the Neon project.}"
: "${PORT:?Set the Render service port.}"
export TALENTMATCH_SECURE_COOKIE=1
export TALENTMATCH_LOW_MEMORY=1
export OPENBLAS_NUM_THREADS=1

cd "$(dirname "$0")/.."
python -m alembic upgrade head
exec python -m uvicorn app.render_host:app --app-dir backend \
    --host 0.0.0.0 --port "$PORT" --workers 1 --no-proxy-headers --no-access-log
