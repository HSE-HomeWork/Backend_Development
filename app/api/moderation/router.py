"""Роутинг приложения пользователей."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    get_announcement_repository,
    get_moderation_repository,
)
from app.models.tasks import ModerationStatus
from app.repository.announcements import (
    AnnonceRepository,
)
from app.repository.moderation import ModerationRepository
from app.schemas import AnnonceId, AnnoncePredict
from app.schemas.moderation import TaskDataResponse
from app.service import moderation as moderation_service

router = APIRouter()


@router.post("/predict")
async def predict(user_in: AnnoncePredict) -> bool:
    """Предсказание для юзера."""
    return await moderation_service.predict(
        verify=user_in.is_verified_seller,
        image_number=user_in.images_qty,
    )


@router.get("/simple_predict")
async def simple_predict(
    params: Annotated[AnnonceId, Query()],
    repository: Annotated[
        AnnonceRepository,
        Depends(get_announcement_repository),
    ],
) -> bool:
    """Предсказание по id объвления."""
    return await moderation_service.simple_predict(
        announce_id=params.item_id,
        repository=repository,
    )


@router.post("/async_predict")
async def async_predict(
    params: AnnonceId,
    repository: Annotated[
        ModerationRepository,
        Depends(get_moderation_repository),
    ],
) -> TaskDataResponse:
    """Асинхронное создание задачи для предсказания."""
    task_id = await moderation_service.async_predict(
        item_id=params.item_id,
        repository=repository,
    )
    return TaskDataResponse(
        task_id=task_id,
        status=ModerationStatus.PENDING,
    )
