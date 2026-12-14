"""Проверки хранилища на настоящем Redis."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from asyncpg import Pool
from redis.exceptions import RedisError

from app.models.tasks import ModerationOutcome, ModerationStatus
from app.repository.cache import PredictionCache
from app.repository.moderation import ModerationRepository


@pytest.mark.integration
async def test_result_roundtrip_and_ttl(
    cache: PredictionCache,
) -> None:
    """Проверяет TTL и удаление ошибки по task_id."""
    outcome = ModerationOutcome(
        ModerationStatus.FAILED, error_message="Сбой модели"
    )
    await cache.write_result(7, outcome)
    assert await cache.read_result(7) == outcome
    ttl = await cache.client.ttl("moderation:task:7")
    assert 0 < ttl <= cache.ttl_seconds
    await cache.delete_result(7)
    assert await cache.read_result(7) is None


@pytest.mark.integration
async def test_delete_is_scoped_to_item(
    cache: PredictionCache,
) -> None:
    """Закрытие сохраняет данные другого объявления."""
    await cache.write_prediction(9, allowed=False)
    ttl = await cache.client.ttl("moderation:item:9")
    assert 0 < ttl <= cache.ttl_seconds
    await cache.delete_item(7, [9])
    assert await cache.read_prediction(9) is False


@pytest.mark.integration
async def test_close_rolls_back_on_redis_error(
    pool: Pool,
    item_id: int,
    cache: PredictionCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Сбой DEL откатывает закрытие и удаление задачи."""
    repository = ModerationRepository(pool, cache)
    task_id = await repository.create_task(item_id, uuid4())
    monkeypatch.setattr(
        cache.client, "delete", AsyncMock(side_effect=RedisError)
    )
    with pytest.raises(RedisError):
        await repository.close(item_id)

    row = await pool.fetchrow(
        """
        SELECT is_closed, task_id FROM announcements
        JOIN moderation_results ON item_id = id
        WHERE id = $1
        """,
        item_id,
    )
    assert tuple(row) == (False, task_id)
