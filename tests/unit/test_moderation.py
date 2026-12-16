"""Тесты бизнес-логики и API модерации объявлений."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.main import app
from app.service import moderation as moderation_service
from settings import Settings
from tests.metrics import sample

Payload = dict[str, int | bool | str]

client = TestClient(app)


VALID_PAYLOAD: Payload = {
    "seller_id": 1,
    "is_verified_seller": False,
    "item_id": 100,
    "name": "Test",
    "description": "Description",
    "category": 1,
    "images_qty": 0,
}


@pytest.mark.parametrize(
    ("verify", "images", "expected"),
    [
        (True, 0, True),
        (True, 5, True),
        (False, 0, False),
        (False, 1, True),
    ],
)
def test_predict_service(
    verify: bool,
    images: int,
    expected: bool,
) -> None:
    """Проверяет результаты бизнес-логики модерации."""
    result = asyncio.run(
        moderation_service.predict(verify, images),
    )

    assert result is expected


@pytest.mark.parametrize(
    ("verify", "images", "expected"),
    [
        (True, 0, True),
        (False, 0, False),
        (False, 3, True),
    ],
)
def test_predict_endpoint(
    monkeypatch: pytest.MonkeyPatch,
    verify: bool,
    images: int,
    expected: bool,
) -> None:
    """Проверяет HTTP-ответ и вызов сервиса модерации."""
    mock = AsyncMock(return_value=expected)
    monkeypatch.setattr(moderation_service, "predict", mock)

    payload = {
        **VALID_PAYLOAD,
        "is_verified_seller": verify,
        "images_qty": images,
    }

    response = client.post("/predict", json=payload)

    assert response.status_code == status.HTTP_200_OK
    assert response.json() is expected
    mock.assert_awaited_once()


@pytest.mark.parametrize(
    "payload",
    [
        {**VALID_PAYLOAD, "images_qty": -1},
        {**VALID_PAYLOAD, "images_qty": "abc"},
        {
            key: value
            for key, value in VALID_PAYLOAD.items()
            if key != "category"
        },
    ],
)
def test_predict_validation(payload: Payload) -> None:
    """Проверяет валидацию входных данных API."""
    response = client.post("/predict", json=payload)

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_predict_service_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Проверяет обработку исключений бизнес-логики."""
    mock = AsyncMock(side_effect=RuntimeError("Internal error"))
    monkeypatch.setattr(moderation_service, "predict", mock)

    test_client = TestClient(
        app,
        raise_server_exceptions=False,
    )
    response = test_client.post("/predict", json=VALID_PAYLOAD)

    assert (
        response.status_code
        == status.HTTP_500_INTERNAL_SERVER_ERROR
    )


@pytest.mark.parametrize(
    ("result", "delay", "rate"),
    [("timeout", 0.05, 0), ("error", 0, 1)],
)
def test_model_unavailable(
    model_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    result: str,
    delay: float,
    rate: float,
) -> None:
    """Таймаут и сбой возвращают 503 и разные метрики."""
    settings = model_settings.model_copy(
        update={
            "model_delay_min_s": delay,
            "model_delay_max_s": delay,
            "model_failure_rate": rate,
            "model_timeout_s": 0.01,
        }
    )
    monkeypatch.setattr(
        moderation_service, "get_settings", lambda: settings
    )
    counter = "model_predictions_total"
    before = sample(counter, result=result)
    response = client.post("/predict", json=VALID_PAYLOAD)
    assert (
        response.status_code
        == status.HTTP_503_SERVICE_UNAVAILABLE
    )
    assert sample(counter, result=result) - before == 1
