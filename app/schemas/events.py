"""Контракты событий модерации."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.constants import MAX_POSTGRES_ID

EventIdentifier = Annotated[
    int, Field(strict=True, gt=0, le=MAX_POSTGRES_ID)
]


class TaskEventIdentity(BaseModel):
    """Идентификаторы события, задачи и объявления."""

    event_id: UUID
    task_id: EventIdentifier
    item_id: EventIdentifier


class TaskRequestEvent(TaskEventIdentity):
    """Запрос на модерацию объявления."""

    created_at: datetime
    trace_id: str | None = None
