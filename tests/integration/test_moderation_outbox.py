"""Интеграционные проверки записи и отправки outbox."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from asyncpg import Pool, UniqueViolationError

from app.jobs.outbox_relay import publish_batch
from app.models.constants import MODERATION_REQUESTS_TOPIC
from app.repository.cache import PredictionCache
from app.repository.moderation import ModerationRepository
from app.repository.outbox import OutboxRepository
from app.schemas.events import TaskRequestEvent
from app.tracing import trace


@pytest.mark.integration
async def test_task_rolled_back_on_outbox_error(
    pool: Pool, item_id: int, cache: PredictionCache
) -> None:
    """При конфликте event_id вторая задача откатывается."""
    repository = ModerationRepository(pool=pool, cache=cache)
    event_id = uuid4()
    task_id = await repository.create_task(item_id, event_id)

    with pytest.raises(UniqueViolationError):
        await repository.create_task(item_id, event_id)

    rows = await pool.fetch(
        "SELECT task_id FROM moderation_results"
    )
    assert [row["task_id"] for row in rows] == [task_id]


@pytest.mark.integration
async def test_relay_publishes_pending_event(
    pool: Pool, item_id: int, cache: PredictionCache
) -> None:
    """Проверяет payload и пропуск опубликованного события."""
    event_id = uuid4()
    with trace("relay-test"):
        task_id = await ModerationRepository(
            pool=pool, cache=cache
        ).create_task(item_id, event_id)
    repository = OutboxRepository(pool=pool)
    producer = AsyncMock()

    assert await publish_batch(repository, producer) == 1
    row = await pool.fetchrow(
        """
        SELECT created_at, published_at
        FROM outbox
        WHERE event_id = $1
        """,
        event_id,
    )
    assert row is not None
    assert row["published_at"] is not None

    assert await publish_batch(repository, producer) == 0
    producer.send_and_wait.assert_awaited_once_with(
        MODERATION_REQUESTS_TOPIC,
        key=str(item_id),
        headers=[("trace_id", b"relay-test")],
        value=TaskRequestEvent(
            event_id=event_id,
            task_id=task_id,
            item_id=item_id,
            created_at=row["created_at"],
        ).model_dump(mode="json", exclude_none=True),
    )


@pytest.mark.integration
async def test_backlog_excludes_published(
    pool: Pool, item_id: int, cache: PredictionCache
) -> None:
    """После публикации обнуляются размер и возраст очереди."""
    await ModerationRepository(pool, cache).create_task(
        item_id, uuid4()
    )
    repository = OutboxRepository(pool)
    count, age = await repository.backlog()
    assert count == 1
    assert age > 0
    await publish_batch(repository, AsyncMock())
    assert await repository.backlog() == (0, 0)
