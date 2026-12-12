"""Периодическая проверка очереди модерации."""

import asyncio
import fcntl
import json
from datetime import UTC, datetime
from pathlib import Path

from asyncpg import PostgresError  # type: ignore[import-untyped]

from app.db.connection_pq import workers_postgres_pool

MONITOR_LOG = Path("logs/moderation_monitor.log")
ALERT_AGE_SECONDS = 600
METRICS_QUERY = """
    SELECT
        pending_count, pending_age_seconds,
        unpublished_count, unpublished_age_seconds,
        (SELECT COUNT(*) FROM moderation_results
         WHERE status = 'failed'
           AND processed_at >= NOW() - INTERVAL '1 hour')
           AS failed_last_hour
    FROM (
        SELECT COUNT(*) AS pending_count,
               EXTRACT(EPOCH FROM NOW() - MIN(created_at))
                   ::double precision AS pending_age_seconds
        FROM moderation_results WHERE status = 'pending'
    ) AS pending
    CROSS JOIN (
        SELECT COUNT(*) AS unpublished_count,
               EXTRACT(EPOCH FROM NOW() - MIN(created_at))
                   ::double precision AS unpublished_age_seconds
        FROM outbox WHERE published_at IS NULL
    ) AS unpublished
"""


async def collect_metrics() -> dict[str, object]:
    """Собирает состояние очередей одним запросом PostgreSQL."""
    try:
        async with workers_postgres_pool() as pool:
            row = await pool.fetchrow(METRICS_QUERY)
    except (OSError, PostgresError) as error:
        return {"ok": False, "error": str(error)}

    return {
        **dict(row),
        "ok": True,
        "alert": (row["pending_age_seconds"] or 0)
        > ALERT_AGE_SECONDS,
    }


def main() -> None:
    """Сохраняет одну строку мониторинга за запуск."""
    MONITOR_LOG.parent.mkdir(parents=True, exist_ok=True)
    with MONITOR_LOG.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return

        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            **asyncio.run(collect_metrics()),
        }
        with MONITOR_LOG.open("a", encoding="utf-8") as log:
            log.write(f"{json.dumps(entry)}\n")


if __name__ == "__main__":
    main()
