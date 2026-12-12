"""HTTP-схемы модерации объявлений."""

from pydantic import BaseModel, Field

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

    item_id: int = Field(gt=0)


class TaskDataResponse(BaseModel):
    """Результат постановки задачи на модерацию."""

    task_id: int
    status: ModerationStatus
