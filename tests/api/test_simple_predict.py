"""Тесты обработчика simple_predict."""

from typing import NamedTuple

import pytest
from asyncpg import Pool
from fastapi import status
from httpx import AsyncClient

from app.models import AnnouncementCreateModel
from app.repository.announcements import AnnonceRepository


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
async def test_simple_predict(
    client: AsyncClient,
    pool: Pool,
    announcement_repository: AnnonceRepository,
    announcement_data: AnnouncementCreateModel,
    case: tuple[bool, int, bool],
) -> None:
    """Проверяет все комбинации предсказания."""
    verified, images_qty, expected = case

    await pool.execute(
        """
        UPDATE users
        SET is_verified = $1
        WHERE id = $2
        """,
        verified,
        announcement_data.user_id,
    )

    data = announcement_data.model_copy(
        update={"images_qty": images_qty},
    )

    announcement = await announcement_repository.create(data)

    response = await client.get(
        "/simple_predict",
        params={"item_id": announcement.id},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json() is expected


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
async def test_invalid_item_id(
    client: AsyncClient,
    item_id: str,
) -> None:
    """Проверяет невалидный идентификатор."""
    response = await client.get(
        "/simple_predict",
        params={"item_id": item_id},
    )

    assert (
        response.status_code
        == status.HTTP_422_UNPROCESSABLE_CONTENT
    )


async def test_missing_item_id(
    client: AsyncClient,
) -> None:
    """Проверяет отсутствие идентификатора."""
    response = await client.get("/simple_predict")

    assert (
        response.status_code
        == status.HTTP_422_UNPROCESSABLE_CONTENT
    )
