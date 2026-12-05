#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
docker compose exec -T postgres psql -U "${POSTGRES_USER:-caredocs}" -d "${POSTGRES_DB:-caredocs}" \
  -c "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"
