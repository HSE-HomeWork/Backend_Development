"""Модель статуса задачи."""

from enum import StrEnum


class ModerationStatus(StrEnum):
    """Статусы задачи."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
