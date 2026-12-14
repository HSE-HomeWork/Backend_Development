"""Тесты обработчика simple_predict."""

import json
from pathlib import Path
from typing import NamedTuple

import pytest
from asyncpg import Pool
from fastapi import status
from httpx import AsyncClient

from app.models import AnnouncementCreateModel
from app.repository.announcements import AnnonceRepository
from app.service import moderation, prediction_audit


class PredictionCase(NamedTuple):
    """Сценарий проверки предсказания."""

    verified: bool
    images_qty: int
    expected: bool


@pytest.mark.parametrize(
    "case",
    [
        PredictionCase(
            verified=True, images_qty=0, expected=True
        ),
        PredictionCase(
            verified=True, images_qty=3, expected=True
        ),
        PredictionCase(
            verified=False, images_qty=3, expected=True
        ),
        PredictionCase(
            verified=False, images_qty=0, expected=False
        ),
    ],
)
@pytest.mark.integration
async def test_simple_predict(
    client: AsyncClient,
    pool: Pool,
    announcement_repository: AnnonceRepository,
    announcement_data: AnnouncementCreateModel,
    case: PredictionCase,
) -> None:
    """Проверяет все комбинации предсказания."""
    await pool.execute(
        """
        UPDATE users
        SET is_verified = $1
        WHERE id = $2
        """,
        case.verified,
        announcement_data.user_id,
    )
    announcement = await announcement_repository.create(
        announcement_data.model_copy(
            update={"images_qty": case.images_qty},
        ),
    )

    response = await client.get(
        "/simple_predict",
        params={"item_id": announcement.id},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json() is case.expected


@pytest.mark.integration
async def test_simple_predict_not_found(
    client: AsyncClient,
) -> None:
    """Проверяет отсутствие объявления."""
    response = await client.get(
        "/simple_predict",
        params={"item_id": 999},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize(
    "item_id",
    ["abc", "-1", "0", "1.5", ""],
)
@pytest.mark.integration
async def test_invalid_item_id(
    client: AsyncClient,
    item_id: str,
) -> None:
    """Проверяет невалидный идентификатор."""
    response = await client.get(
        "/simple_predict",
        params={"item_id": item_id},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.integration
async def test_missing_item_id(
    client: AsyncClient,
) -> None:
    """Проверяет отсутствие идентификатора."""
    response = await client.get("/simple_predict")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.integration
async def test_simple_predict_audit(
    client: AsyncClient,
    item_id: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """После ответа появляется строка аудита по объявлению."""
    audit_path = tmp_path / "predictions.jsonl"
    monkeypatch.setattr(
        prediction_audit, "AUDIT_PATH", audit_path
    )

    response = await client.get(
        "/simple_predict", params={"item_id": item_id}
    )

    assert response.status_code == status.HTTP_200_OK
    entry = json.loads(audit_path.read_text(encoding="utf-8"))
    assert {
        "item_id": entry["item_id"],
        "result": entry["result"],
        "endpoint": entry["endpoint"],
    } == {
        "item_id": item_id,
        "result": response.json(),
        "endpoint": "/simple_predict",
    }


@pytest.mark.integration
async def test_close_during_prediction(
    client: AsyncClient,
    item_id: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Завершившаяся после закрытия модель не вернёт ключ."""
    body = {"item_id": item_id}

    async def close_during_delay(_seconds: float) -> None:
        response = await client.post("/close", json=body)
        response.raise_for_status()

    monkeypatch.setattr(moderation, "sleep", close_during_delay)
    first = await client.get("/simple_predict", params=body)
    second = await client.get("/simple_predict", params=body)
    assert (
        first.status_code
        == second.status_code
        == status.HTTP_404_NOT_FOUND
    )
