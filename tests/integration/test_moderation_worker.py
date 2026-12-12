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
from app.repository import announcements, exceptions, moderation
from app.service import moderation as moderation_service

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
    pool: asyncpg.Pool, item_id: int
) -> SimpleNamespace:
    """Ставит задачу и получает сообщение из outbox."""
    event_id = uuid4()
    task_id = await moderation.ModerationRepository(
        pool=pool
    ).create_task(item_id, event_id)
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
    worker = moderation_handler.ModerationHandler(
        repository=moderation.ModerationRepository(pool=pool),
        announcements=announcement_repository,
        producer=AsyncMock(),
    )

    await worker.process_message(queued_task)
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
