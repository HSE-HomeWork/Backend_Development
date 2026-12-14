"""Проверки кэширования без PostgreSQL и Redis."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.tasks import ModerationOutcome, ModerationStatus
from app.repository.announcements import AnnonceRepository
from app.repository.cache import PredictionCache
from app.repository.exceptions import RecordNotFoundError
from app.repository.moderation import ModerationRepository

COMPLETED = ModerationOutcome(
    ModerationStatus.COMPLETED, is_violation=False
)


async def test_cached_result_skips_database() -> None:
    """Попадание в кэш исключает обращение к PostgreSQL."""
    cache = AsyncMock(spec=PredictionCache)
    cache.read_result.return_value = COMPLETED
    pool = MagicMock()
    repository = ModerationRepository(pool, cache)

    assert await repository.get_result(42) == COMPLETED
    cache.read_result.assert_awaited_once_with(42)
    pool.acquire.assert_not_called()
    cache.write_result.assert_not_awaited()


@pytest.fixture
def cache_miss() -> tuple[MagicMock, AsyncMock, AsyncMock]:
    """Моделирует промах и открытие транзакции PostgreSQL."""
    cache = AsyncMock(spec=PredictionCache)
    cache.read_result.return_value = None
    pool = MagicMock()
    connection = (
        pool.acquire.return_value.__aenter__.return_value
    )
    connection.transaction = MagicMock()
    return pool, cache, connection


async def test_miss_populates_cache(
    cache_miss: tuple[MagicMock, AsyncMock, AsyncMock],
) -> None:
    """При промахе сохраняется результат из PostgreSQL."""
    pool, cache, connection = cache_miss
    connection.fetchrow = AsyncMock(
        return_value={
            "status": "completed",
            "is_violation": False,
            "error_message": None,
        }
    )
    repository = ModerationRepository(pool, cache)

    assert await repository.get_result(42) == COMPLETED
    cache.write_result.assert_awaited_once_with(42, COMPLETED)


async def test_missing_task_is_not_cached(
    cache_miss: tuple[MagicMock, AsyncMock, AsyncMock],
) -> None:
    """Отсутствующую задачу не пишем в кэш."""
    pool, cache, connection = cache_miss
    connection.fetchrow = AsyncMock(return_value=None)

    with pytest.raises(RecordNotFoundError):
        await ModerationRepository(pool, cache).get_result(42)
    cache.write_result.assert_not_awaited()


async def test_cached_false_skips_model() -> None:
    """Отрицательное решение тоже считается попаданием."""
    cache = AsyncMock(spec=PredictionCache)
    cache.read_prediction.return_value = False
    storage = AsyncMock()
    model = AsyncMock()
    repository = AnnonceRepository(storage, cache)

    assert await repository.predict(7, model) is False
    cache.read_prediction.assert_awaited_once_with(7)
    storage.check_predictable.assert_not_awaited()
    model.assert_not_awaited()
