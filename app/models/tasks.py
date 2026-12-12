"""Модель статуса задачи."""

from enum import StrEnum

from pydantic import BaseModel


class ModerationStatus(StrEnum):
    """Статусы задачи."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskDataResponse(BaseModel):
    """Признаки объявления для модерации."""

    task_id: int
    status: ModerationStatus
