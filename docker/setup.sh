#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
test -f .env || cp .env.example .env

uv sync --locked
docker compose --project-directory . -f docker/compose.yaml up -d --wait
bash docker/redpanda/create_topics.sh

uv run --locked --no-sync --env-file .env bash -eu -c '
    export PGHOST="$POSTGRES_HOST" PGPORT="$POSTGRES_PORT"
    export PGDATABASE="$POSTGRES_DB" PGUSER="$POSTGRES_USER"
    export PGPASSWORD="$POSTGRES_PASSWORD"
    exec pgmigrate -d app/db -c connect_timeout=5 -t latest migrate
'
