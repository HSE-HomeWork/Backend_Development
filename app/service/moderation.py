"""Сервисный слой для модерации."""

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
