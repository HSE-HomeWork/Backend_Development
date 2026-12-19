"""Лимит модели под конкурентной нагрузкой."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_announcement_repository
from app.main import create_app
from app.repository.announcements import AnnonceRepository
from app.service import bulkhead, moderation
from settings import Settings
from tests.metrics import sample
from tests.unit.test_moderation import VALID_PAYLOAD


def _app() -> FastAPI:
    app = create_app()
    storage = AsyncMock()
    storage.check_predictable.return_value = {
        "is_verified": True,
        "images_qty": 1,
    }
    cache = AsyncMock()
    cache.read_prediction.side_effect = [None, False]
    app.dependency_overrides[get_announcement_repository] = (
        lambda: AnnonceRepository(storage, cache)
    )
    return app


async def test_busy_then_recover(
    monkeypatch: pytest.MonkeyPatch,
    model_settings: Settings,
) -> None:
    """Отказ во время работы модели и успех после отмены."""
    settings = model_settings.model_copy(
        update={
            "model_max_concurrency": 1,
            "model_queue_timeout_s": 0.01,
        }
    )
    monkeypatch.setattr(
        bulkhead, "get_settings", lambda: settings
    )
    entered = asyncio.Event()

    async def block(_delay: float) -> None:
        entered.set()
        await asyncio.sleep(10)

    async with AsyncClient(
        transport=ASGITransport(app=_app()),
        base_url="http://test",
    ) as client:
        with monkeypatch.context() as patch:
            patch.setattr(moderation, "sleep", block)
            await check_rejection(client, entered)
        response = await client.post(
            "/predict", json=VALID_PAYLOAD
        )
        assert response.is_success


async def check_rejection(
    client: AsyncClient, entered: asyncio.Event
) -> None:
    """Один слот занят, второй запрос получает Retry-After."""
    rejected = sample("model_rejected_total")
    active = sample("model_in_flight")
    async with asyncio.TaskGroup() as group:
        first = group.create_task(
            client.post("/predict", json=VALID_PAYLOAD)
        )
        await asyncio.wait_for(entered.wait(), 1)
        response = await client.get("/simple_predict?item_id=1")
        assert (
            response.status_code,
            response.headers["Retry-After"],
        ) == (503, "1")
        assert sample("model_in_flight") - active == 1
        response = await client.get("/simple_predict?item_id=2")
        assert response.json() is False
        first.cancel()
    assert sample("model_in_flight") == active
    assert sample("model_rejected_total") - rejected == 1
