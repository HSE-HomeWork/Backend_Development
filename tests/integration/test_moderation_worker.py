"""Модерация и повторная доставка на тестовом PostgreSQL."""

from types import SimpleNamespace
from typing import NamedTuple
from unittest.mock import AsyncMock
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio

from app.jobs import moderation_handler, moderation_retry
from app.models import constants, tasks
from app.repository import (
    announcements,
    cache,
    exceptions,
    moderation,
)
from app.service import moderation as moderation_service
from tests.metrics import sample

OUTCOME_QUERY = """
    SELECT status, is_violation, processed_at IS NOT NULL,
           EXISTS (
               SELECT 1 FROM processed_events WHERE event_id = $2
           )
    FROM moderation_results WHERE task_id = $1
"""


class Scenario(NamedTuple):
    """Результаты попыток и ожидаемый статус задачи."""

    attempts: tuple[Exception | bool, ...]
    status: tasks.ModerationStatus
    is_violation: bool | None


@pytest_asyncio.fixture
async def queued_task(
    pool: asyncpg.Pool,
    item_id: int,
    cache: cache.PredictionCache,
) -> SimpleNamespace:
    """Ставит задачу и получает сообщение из outbox."""
    event_id = uuid4()
    task_id = await moderation.ModerationRepository(
        pool=pool, cache=cache
    ).create_task(item_id, event_id)
    await cache.write_result(
        task_id,
        tasks.ModerationOutcome(tasks.ModerationStatus.PENDING),
    )
    payload = await pool.fetchval(
        "SELECT payload FROM outbox WHERE event_id = $1",
        event_id,
    )
    return SimpleNamespace(
        task_id=task_id,
        event_id=event_id,
        value=payload.encode(),
        topic=constants.MODERATION_REQUESTS_TOPIC,
        key=str(item_id).encode(),
        partition=0,
        offset=0,
    )


@pytest.mark.parametrize(
    "scenario",
    [
        Scenario(
            (TimeoutError(), TimeoutError(), False),
            tasks.ModerationStatus.COMPLETED,
            is_violation=True,
        ),
        Scenario(
            (exceptions.RecordNotFoundError(),),
            tasks.ModerationStatus.FAILED,
            None,
        ),
        Scenario(
            (TimeoutError(), TimeoutError(), TimeoutError()),
            tasks.ModerationStatus.FAILED,
            None,
        ),
    ],
    ids=[
        "success-after-retry",
        "permanent",
        "retries-exhausted",
    ],
)
@pytest.mark.integration
async def test_worker_outcome_on_redelivery(
    pool: asyncpg.Pool,
    announcement_repository: announcements.AnnonceRepository,
    queued_task: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    scenario: Scenario,
) -> None:
    """Фиксирует результат один раз при повторной доставке."""
    predict = AsyncMock(side_effect=scenario.attempts)
    monkeypatch.setattr(moderation_service, "predict", predict)
    monkeypatch.setattr(moderation_retry, "sleep", AsyncMock())
    cache = announcement_repository.cache
    worker = moderation_handler.ModerationHandler(
        repository=moderation.ModerationRepository(
            pool=pool, cache=cache
        ),
        announcements=announcement_repository,
        producer=AsyncMock(),
    )

    await worker.process_message(queued_task)
    assert await cache.read_result(queued_task.task_id) is None
    await worker.process_message(queued_task)

    result = await pool.fetchrow(
        OUTCOME_QUERY, queued_task.task_id, queued_task.event_id
    )
    assert result is not None
    assert tuple(result) == (
        scenario.status,
        scenario.is_violation,
        True,
        True,
    )
    assert predict.await_count == len(scenario.attempts)
    if scenario.status == tasks.ModerationStatus.FAILED:
        worker.producer.send_and_wait.assert_awaited_once()
    else:
        worker.producer.send_and_wait.assert_not_awaited()


@pytest.mark.integration
async def test_worker_skips_closed_item(
    pool: asyncpg.Pool,
    announcement_repository: announcements.AnnonceRepository,
    queued_task: SimpleNamespace,
    item_id: int,
) -> None:
    """Позднее событие закрытого объявления не попадает в DLQ."""
    repository = moderation.ModerationRepository(
        pool=pool, cache=announcement_repository.cache
    )
    worker = moderation_handler.ModerationHandler(
        repository=repository,
        announcements=announcement_repository,
        producer=AsyncMock(),
    )
    await repository.close(item_id)
    await worker.process_message(queued_task)
    worker.producer.send_and_wait.assert_not_awaited()
    with pytest.raises(exceptions.RecordNotFoundError):
        await repository.get_result(queued_task.task_id)


@pytest.mark.integration
async def test_worker_releases_pool_for_model(
    pool: asyncpg.Pool,
    announcement_repository: announcements.AnnonceRepository,
    queued_task: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Модель освобождает пул, E2E пишется один раз."""

    async def predict(
        *, verify: bool, image_number: int
    ) -> bool:
        assert pool.get_idle_size() == pool.get_size()
        return verify or image_number > 0

    monkeypatch.setattr(moderation_service, "predict", predict)
    worker = moderation_handler.ModerationHandler(
        repository=moderation.ModerationRepository(
            pool=pool, cache=announcement_repository.cache
        ),
        announcements=announcement_repository,
        producer=AsyncMock(),
    )
    metric = "moderation_task_e2e_seconds_count"
    before = sample(metric)
    await worker.process_message(queued_task)
    await worker.process_message(queued_task)
    assert sample(metric) - before == 1
