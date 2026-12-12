"""Сервисный слой для модерации."""

from uuid import uuid4

from app.repository.announcements import (
    AnnonceRepository,
)
from app.repository.moderation import ModerationRepository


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
    item_id: int, repository: ModerationRepository
) -> int:
    """Создание задачи для асинхронного предсказания."""
    return await repository.create_task(
        item_id=item_id, event_id=uuid4()
    )
