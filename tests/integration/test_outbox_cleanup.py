"""Retention outbox и конкурирующие запуски очистки."""

from uuid import uuid4

import pytest
from asyncpg import Pool

from app.jobs.outbox_cleanup import CLEANUP_LOCK_KEY, cleanup


@pytest.mark.integration
async def test_cleanup_skips_locked_run(pool: Pool) -> None:
    """Замок другой сессии блокирует очистку без ожидания."""
    async with (
        pool.acquire() as owner,
        owner.transaction(),
        pool.acquire() as runner,
    ):
        await owner.fetchval(
            "SELECT pg_advisory_xact_lock($1)", CLEANUP_LOCK_KEY
        )
        assert await cleanup(runner) is False


@pytest.mark.integration
async def test_cleanup_deletes_expired_rows(pool: Pool) -> None:
    """Оставляет свежие и неопубликованные записи."""
    recent_id = uuid4()
    await pool.execute(
        """
        INSERT INTO outbox (
            event_id, topic, key, payload, published_at
        )
        VALUES
            (gen_random_uuid(), 'topic', 'old', '{}',
             NOW() - INTERVAL '25 hours'),
            (gen_random_uuid(), 'topic', 'recent', '{}',
             NOW() - INTERVAL '23 hours'),
            (gen_random_uuid(), 'topic', 'pending', '{}', NULL)
        """
    )
    await pool.execute(
        """
        INSERT INTO processed_events (event_id, processed_at)
        VALUES (gen_random_uuid(), NOW() - INTERVAL '8 days'),
               ($1, NOW() - INTERVAL '6 days')
        """,
        recent_id,
    )
    async with pool.acquire() as runner:
        assert await cleanup(runner) is True

    assert await pool.fetchval(
        "SELECT array_agg(key ORDER BY key) FROM outbox"
    ) == ["pending", "recent"]
    assert await pool.fetchval(
        "SELECT array_agg(event_id) FROM processed_events"
    ) == [recent_id]
