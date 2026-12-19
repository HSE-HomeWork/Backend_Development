"""HTTP-контракт постановки задачи модерации."""

import pytest
from asyncpg import Pool
from fastapi import status
from httpx import AsyncClient

from app.models.constants import MODERATION_REQUESTS_TOPIC
from app.models.tasks import ModerationStatus
from app.schemas.events import TaskRequestEvent

ASYNC_PREDICT_PATH = "/async_predict"


@pytest.mark.integration
async def test_async_predict_enqueues_task(
    client: AsyncClient, pool: Pool, item_id: int
) -> None:
    """Проверяет ответ и данные задачи и события в PostgreSQL."""
    response = await client.post(
        ASYNC_PREDICT_PATH, json={"item_id": item_id}
    )
    assert response.status_code == status.HTTP_200_OK

    row = await pool.fetchrow(
        """
        SELECT event_id, payload, topic, key,
               task_id, status, item_id,
               moderation_results.created_at
        FROM outbox CROSS JOIN moderation_results
        """
    )
    assert row is not None
    assert response.json() == {
        "task_id": row["task_id"],
        "status": ModerationStatus.PENDING,
    }
    assert (row["topic"], row["key"], row["status"]) == (
        MODERATION_REQUESTS_TOPIC,
        str(item_id),
        ModerationStatus.PENDING,
    )
    assert TaskRequestEvent.model_validate_json(
        row["payload"]
    ) == TaskRequestEvent(
        event_id=row["event_id"],
        task_id=row["task_id"],
        item_id=row["item_id"],
        created_at=row["created_at"],
        trace_id=response.headers["X-Request-ID"],
    )


@pytest.mark.integration
async def test_async_predict_unknown_item(
    client: AsyncClient,
) -> None:
    """Возвращает 404 для отсутствующего объявления."""
    response = await client.post(
        ASYNC_PREDICT_PATH, json={"item_id": 999}
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize(
    "body", [{}, {"item_id": 0}, {"item_id": "abc"}]
)
@pytest.mark.integration
async def test_async_predict_invalid_item(
    client: AsyncClient, body: dict[str, int | str]
) -> None:
    """Возвращает 400 при ошибке валидации item_id."""
    response = await client.post(ASYNC_PREDICT_PATH, json=body)
    assert response.status_code == status.HTTP_400_BAD_REQUEST
