"""Сервисный слой для модерации."""

from uuid import uuid4

from app.models.tasks import TaskDataResponse
from app.repository.announcements import (
    AnnonceRepository,
)


async def predict(verify: bool, image_number: int) -> bool:
    """Определяет, допустимо ли объявление."""
    return verify or image_number > 0


async def simple_predict(
    announce_id: int,
    repository: AnnonceRepository,
) -> bool:
    """Проверка объявления."""
    result = await repository.check_predictable(
        announce_id=announce_id
    )
    return await predict(
        verify=result.is_verified,
        image_number=result.images_qty,
    )


async def async_predict(
    item_id: int, repository: AnnonceRepository
) -> TaskDataResponse:
    """Создание задачи для асинхронного предсказания."""
    return await repository.async_create_task(
        item_id=item_id, event_id=uuid4()
    )
