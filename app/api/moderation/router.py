"""Роутинг приложения пользователей."""

from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Path,
    Query,
    status,
)

from app.api.dependencies import (
    get_announcement_repository,
    get_model,
    get_moderation_repository,
)
from app.models.constants import MAX_POSTGRES_ID
from app.models.tasks import ModerationStatus
from app.repository.announcements import (
    AnnonceRepository,
)
from app.repository.moderation import ModerationRepository
from app.schemas import AnnonceId, AnnoncePredict
from app.schemas.moderation import (
    ModerationResultResponse,
    TaskDataResponse,
)
from app.service import moderation as moderation_service
from app.service.bulkhead import ModelGate
from app.service.prediction_audit import write_prediction

PREDICT_PATH = "/predict"
SIMPLE_PREDICT_PATH = "/simple_predict"

Model = Annotated[ModelGate, Depends(get_model)]
router = APIRouter()


@router.post(PREDICT_PATH)
async def predict(
    user_in: AnnoncePredict,
    background_tasks: BackgroundTasks,
    model: Model,
) -> bool:
    """Предсказание для юзера."""
    result = await model(
        verify=user_in.is_verified_seller,
        image_number=user_in.images_qty,
    )
    background_tasks.add_task(
        write_prediction,
        item_id=user_in.item_id,
        result=result,
        endpoint=PREDICT_PATH,
    )
    return result


@router.get(SIMPLE_PREDICT_PATH)
async def simple_predict(
    params: Annotated[AnnonceId, Query()],
    background_tasks: BackgroundTasks,
    model: Model,
    repository: Annotated[
        AnnonceRepository,
        Depends(get_announcement_repository),
    ],
) -> bool:
    """Предсказание по id объвления."""
    result = await repository.predict(params.item_id, model)
    background_tasks.add_task(
        write_prediction,
        item_id=params.item_id,
        result=result,
        endpoint=SIMPLE_PREDICT_PATH,
    )
    return result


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


@router.get("/moderation_result/{task_id}")
async def moderation_result(
    task_id: Annotated[int, Path(gt=0, le=MAX_POSTGRES_ID)],
    repository: Annotated[
        ModerationRepository,
        Depends(get_moderation_repository),
    ],
) -> ModerationResultResponse:
    """Возвращает текущее состояние задачи модерации."""
    outcome = await repository.get_result(task_id)
    return ModerationResultResponse(
        task_id=task_id,
        status=outcome.status,
        is_violation=outcome.is_violation,
        error_message=outcome.error_message,
    )


@router.post("/close", status_code=status.HTTP_204_NO_CONTENT)
async def close(
    params: AnnonceId,
    repository: Annotated[
        ModerationRepository,
        Depends(get_moderation_repository),
    ],
) -> None:
    """Закрывает объявление и удаляет результаты модерации."""
    await repository.close(params.item_id)
