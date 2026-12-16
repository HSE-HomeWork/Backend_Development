"""Поведение API при недоступности зависимостей."""

from unittest.mock import AsyncMock

import pytest
from fastapi import status
from httpx import AsyncClient
from redis.asyncio import Redis
from redis.exceptions import (
    ConnectionError as RedisConnectionError,
)

from tests.metrics import sample


@pytest.mark.integration
@pytest.mark.parametrize("operation", ["get", "set"])
async def test_redis_failure(
    client: AsyncClient,
    item_id: int,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    """Ошибка GET или SET не меняет ответ при промахе."""
    monkeypatch.setattr(
        Redis,
        operation,
        AsyncMock(side_effect=RedisConnectionError),
    )
    metric = "cache_requests_total"
    before = sample(metric, result="error")
    response = await client.get(
        "/simple_predict", params={"item_id": item_id}
    )
    assert response.status_code == status.HTTP_200_OK
    assert sample(metric, result="error") - before == 1
