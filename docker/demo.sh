#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
api_url="${API_URL:-http://127.0.0.1:8000}"

item_id=$(docker compose --project-directory . -f docker/compose.yaml exec -T postgres sh -c \
    'psql -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
WITH seller AS (
    INSERT INTO users (first_name, last_name)
    VALUES ('Demo', 'Seller') RETURNING id
)
INSERT INTO announcements (user_id, name, category, images_qty)
SELECT id, 'Demo item', 1, 1 FROM seller
RETURNING id;
SQL
)

response=$(curl -fsS --url "$api_url/async_predict" \
    -H 'Content-Type: application/json' \
    -d "{\"item_id\":$item_id}")
printf '%s\n' "$response"

task_id=$(uv run --locked python -c \
    'import json, sys; print(json.load(sys.stdin)["task_id"])' \
    <<< "$response")
printf 'GET %s/moderation_result/%s\n' "$api_url" "$task_id"
