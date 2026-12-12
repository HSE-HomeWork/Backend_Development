"""Контракты событий модерации."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class TaskRequestEvent(BaseModel):
    """Запрос на модерацию объявления."""

    event_id: UUID
    task_id: int
    item_id: int
    created_at: datetime
