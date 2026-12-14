"""Закрытие объявления через HTTP."""

import pytest
from asyncpg import Pool
from fastapi import status
from httpx import AsyncClient

from app.repository.cache import PredictionCache


async def _warm_cache(client: AsyncClient, item_id: int) -> int:
    response = await client.post(
        "/async_predict", json={"item_id": item_id}
    )
    task_id: int = response.json()["task_id"]
    result = await client.get(f"/moderation_result/{task_id}")
    result.raise_for_status()
    prediction = await client.get(
        "/simple_predict", params={"item_id": item_id}
    )
    prediction.raise_for_status()
    return task_id


@pytest.mark.integration
async def test_close_clears_all_results(
    client: AsyncClient,
    item_id: int,
    cache: PredictionCache,
) -> None:
    """Удаляет все ключи без ожидания TTL."""
    first = await _warm_cache(client, item_id)
    second = await _warm_cache(client, item_id)
    keys = (
        f"moderation:item:{item_id}",
        f"moderation:task:{first}",
        f"moderation:task:{second}",
    )
    assert await cache.client.exists(*keys) == len(keys)
    response = await client.post(
        "/close", json={"item_id": item_id}
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert await cache.client.exists(*keys) == 0


@pytest.mark.integration
async def test_close_is_idempotent(
    client: AsyncClient, pool: Pool, item_id: int
) -> None:
    """Повторное закрытие сохраняет итоговое состояние."""
    await _warm_cache(client, item_id)
    body = {"item_id": item_id}
    first = await client.post("/close", json=body)
    repeated = await client.post("/close", json=body)
    assert (
        first.status_code
        == repeated.status_code
        == status.HTTP_204_NO_CONTENT
    )
    row = await pool.fetchrow(
        """
        SELECT is_closed, count(task_id)
        FROM announcements a LEFT JOIN moderation_results m
        ON a.id = m.item_id WHERE a.id = $1 GROUP BY a.id
        """,
        item_id,
    )
    assert tuple(row) == (True, 0)


@pytest.mark.integration
async def test_closed_item_cannot_be_predicted(
    client: AsyncClient, item_id: int
) -> None:
    """Закрытое объявление нельзя оценить повторно."""
    body = {"item_id": item_id}
    task_id = await _warm_cache(client, item_id)
    response = await client.post("/close", json=body)
    response.raise_for_status()
    responses = (
        await client.get(f"/moderation_result/{task_id}"),
        await client.get("/simple_predict", params=body),
        await client.post("/async_predict", json=body),
    )
    assert {reply.status_code for reply in responses} == {
        status.HTTP_404_NOT_FOUND
    }


@pytest.mark.integration
@pytest.mark.parametrize(
    ("item_id", "expected"), [(0, 400), (999, 404)]
)
async def test_close_invalid_or_missing(
    client: AsyncClient, item_id: int, expected: int
) -> None:
    """Различает ошибки валидации и поиска."""
    response = await client.post(
        "/close", json={"item_id": item_id}
    )
    assert response.status_code == expected
