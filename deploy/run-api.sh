#!/bin/sh
set -eu

: "${DATABASE_URL:?Set DATABASE_URL to the deployment PostgreSQL connection URL.}"
export TALENTMATCH_SECURE_COOKIE=1

cd "$(dirname "$0")/.."
# Caddy connects over IPv4 loopback on this host.
exec backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend \
    --host 127.0.0.1 --port "${TALENTMATCH_API_PORT:-8000}" \
    --proxy-headers --forwarded-allow-ips 127.0.0.1 --no-access-log
