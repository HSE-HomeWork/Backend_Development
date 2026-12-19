"""Поведение API при недоступности зависимостей."""

from unittest.mock import AsyncMock

import pytest
from fastapi import status
from httpx import AsyncClient
from redis.asyncio import Redis
from redis.exceptions import (
    ConnectionError as RedisConnectionError,
)

from app.service import moderation
from settings import Settings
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


@pytest.mark.integration
async def test_timeout_not_cached(
    client: AsyncClient,
    item_id: int,
    model_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """После таймаута повторный запрос заново вызывает модель."""
    params = {"item_id": item_id}
    settings = model_settings.model_copy(
        update={
            "model_delay_min_s": 0.05,
            "model_delay_max_s": 0.05,
            "model_timeout_s": 0.01,
        }
    )
    with monkeypatch.context() as patch:
        patch.setattr(
            moderation, "get_settings", lambda: settings
        )
        failed = await client.get(
            "/simple_predict", params=params
        )
    assert (
        failed.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    )
    before = sample("model_predictions_total", result="ok")
    await client.get("/simple_predict", params=params)
    assert (
        sample("model_predictions_total", result="ok") - before
        == 1
    )
