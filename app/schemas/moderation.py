"""HTTP-схемы модерации объявлений."""

from pydantic import BaseModel, Field

from app.models.constants import MAX_POSTGRES_ID
from app.models.tasks import ModerationStatus


class AnnoncePredict(BaseModel):
    """Данные для предсказания."""

    seller_id: int
    is_verified_seller: bool
    item_id: int
    name: str
    description: str
    category: int
    images_qty: int = Field(ge=0)


class AnnonceId(BaseModel):
    """Идентификатор объявления."""

    item_id: int = Field(gt=0, le=MAX_POSTGRES_ID)


class TaskDataResponse(BaseModel):
    """Результат постановки задачи на модерацию."""

    task_id: int
    status: ModerationStatus


class ModerationResultResponse(TaskDataResponse):
    """Текущее состояние и итог задачи модерации."""

    is_violation: bool | None
    error_message: str | None
