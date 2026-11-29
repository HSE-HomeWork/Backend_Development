"""Роутинг приложения пользователей."""

from typing import Annotated

from app.api.dependencies import get_announcement_repository
from fastapi import APIRouter, Depends, Query
from app.repository.announcements import (
    AnnonceRepository,
)

from app.schemas import AnnonceId, AnnoncePredict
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
