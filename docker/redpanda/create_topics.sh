#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
compose=(docker compose --project-directory . -f docker/compose.yaml)

create_topic() {
    local topic="$1" partitions="$2"
    if ! "${compose[@]}" exec -T redpanda rpk topic describe "$topic" >/dev/null 2>&1; then
        "${compose[@]}" exec -T redpanda rpk topic create "$topic" -p "$partitions"
    fi
}

create_topic moderation.requests 3
create_topic moderation.requests.dlq 1
