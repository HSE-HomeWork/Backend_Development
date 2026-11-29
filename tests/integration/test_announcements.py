"""Интеграционные тесты объявлений."""

import pytest

from app.models import AnnouncementCreateModel
from app.repository.announcements import AnnonceRepository
from app.repository.exceptions import (
    RecordNotFoundError,
    RecordRequirementNotFoundError,
)


async def test_create_announcement(
    announcement_repository: AnnonceRepository,
    announcement_data: AnnouncementCreateModel,
) -> None:
    """Проверяет создание объявления."""
    result = await announcement_repository.create(
        announcement_data,
    )

    assert result.id > 0
    assert result.user_id == announcement_data.user_id
    assert result.name == announcement_data.name
    assert result.description == announcement_data.description
    assert result.category == announcement_data.category
    assert result.images_qty == announcement_data.images_qty

    stored = await announcement_repository.read_by_id(
        result.id,
    )

    assert stored == result


async def test_announcement_not_found(
    announcement_repository: AnnonceRepository,
) -> None:
    """Проверяет отсутствие объявления."""
    with pytest.raises(RecordNotFoundError):
        await announcement_repository.read_by_id(999)


async def test_announcement_without_user(
    announcement_repository: AnnonceRepository,
    announcement_data: AnnouncementCreateModel,
) -> None:
    """Проверяет ограничение внешнего ключа."""
    data = announcement_data.model_copy(
        update={"user_id": 999},
    )

    with pytest.raises(RecordRequirementNotFoundError):
        await announcement_repository.create(data)


async def test_prediction_data(
    announcement_repository: AnnonceRepository,
    announcement_data: AnnouncementCreateModel,
) -> None:
    """Проверяет получение данных через JOIN."""
    announcement = await announcement_repository.create(
        announcement_data,
    )

    result = await announcement_repository.check_predictable(
        announcement.id,
    )

    assert result.is_verified is False
    assert result.images_qty == announcement.images_qty
