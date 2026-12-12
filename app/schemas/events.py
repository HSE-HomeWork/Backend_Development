"""События."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class TaskRequestEvent(BaseModel):
    """Задача."""

    event_id: UUID
    task_id: int
    item_id: int
    created_at: datetime


class OutboxEvent(BaseModel):
    """Событие из Outbox."""

    id: int
    topic: str
    key: str
    payload: TaskRequestEvent
