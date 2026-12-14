"""Сервисный слой для модерации."""

from asyncio import sleep
from random import uniform
from uuid import uuid4

from app.repository.announcements import (
    AnnonceRepository,
)
from app.repository.moderation import ModerationRepository


async def predict(verify: bool, image_number: int) -> bool:
    """Определяет, допустимо ли объявление."""
    await sleep(uniform(0.1, 6))  # noqa: S311
    return verify or image_number > 0


async def simple_predict(
    announce_id: int,
    repository: AnnonceRepository,
) -> bool:
    """Проверка объявления."""
    return await repository.predict(announce_id, predict)


async def async_predict(
    item_id: int, repository: ModerationRepository
) -> int:
    """Создание задачи для асинхронного предсказания."""
    return await repository.create_task(
        item_id=item_id, event_id=uuid4()
    )
