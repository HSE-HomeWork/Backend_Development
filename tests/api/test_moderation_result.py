"""HTTP-контракт чтения результата модерации."""

from asyncio import timeout
from uuid import uuid4

import pytest
from asyncpg import Pool
from fastapi import status
from httpx import AsyncClient

from app.models.tasks import ModerationOutcome, ModerationStatus
from app.repository.cache import PredictionCache
from app.repository.moderation import ModerationRepository

RESULT_PATH = "/moderation_result"


@pytest.mark.parametrize(
    "outcome",
    [
        ModerationOutcome(ModerationStatus.PENDING),
        ModerationOutcome(
            ModerationStatus.COMPLETED, is_violation=False
        ),
        ModerationOutcome(
            ModerationStatus.FAILED,
            error_message="model timeout",
        ),
    ],
)
@pytest.mark.integration
async def test_moderation_result(
    client: AsyncClient,
    pool: Pool,
    item_id: int,
    outcome: ModerationOutcome,
    cache: PredictionCache,
) -> None:
    """Возвращает точный ответ для каждого статуса."""
    task_id = await ModerationRepository(
        pool=pool, cache=cache
    ).create_task(item_id, uuid4())
    await pool.execute(
        """
        UPDATE moderation_results
        SET status = $2, is_violation = $3, error_message = $4
        WHERE task_id = $1
        """,
        task_id,
        outcome.status,
        outcome.is_violation,
        outcome.error_message,
    )

    response = await client.get(f"{RESULT_PATH}/{task_id}")

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "task_id": task_id,
        "status": outcome.status,
        "is_violation": outcome.is_violation,
        "error_message": outcome.error_message,
    }


@pytest.mark.parametrize(
    ("task_id", "expected"),
    [
        ("999", status.HTTP_404_NOT_FOUND),
        ("0", status.HTTP_400_BAD_REQUEST),
        ("foo", status.HTTP_400_BAD_REQUEST),
        ("2147483648", status.HTTP_400_BAD_REQUEST),
    ],
)
@pytest.mark.integration
async def test_invalid_moderation_task(
    client: AsyncClient, task_id: str, expected: int
) -> None:
    """Различает отсутствие задачи и ошибку валидации."""
    response = await client.get(f"{RESULT_PATH}/{task_id}")
    assert response.status_code == expected


@pytest.mark.integration
async def test_exhausted_pool(
    client: AsyncClient, pool: Pool
) -> None:
    """При занятом пуле запрос завершается до освобождения."""
    async with pool.acquire(), pool.acquire(), timeout(2):
        response = await client.get(f"{RESULT_PATH}/1")
    assert (
        response.status_code
        == status.HTTP_503_SERVICE_UNAVAILABLE
    )
