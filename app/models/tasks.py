"""Модель статуса задачи."""

from dataclasses import dataclass
from enum import StrEnum


class ModerationStatus(StrEnum):
    """Статусы задачи."""

    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class ModerationOutcome:
    """Итог обработки задачи модерации."""

    status: ModerationStatus
    is_violation: bool | None = None
    error_message: str | None = None
