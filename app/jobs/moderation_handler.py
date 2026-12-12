"""Обработка одного сообщения модерации."""

import logging
from dataclasses import dataclass
from functools import partial

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]
from aiokafka.structs import ConsumerRecord  # type: ignore[import-untyped]
from asyncpg import Connection  # type: ignore[import-untyped]
from pydantic import ValidationError

from app.jobs import moderation_dlq, moderation_retry
from app.models.tasks import ModerationOutcome, ModerationStatus
from app.repository import announcements, exceptions, moderation
from app.schemas.events import (
    TaskEventIdentity,
    TaskRequestEvent,
)
from app.service import moderation as moderation_service

INVALID_EVENT = "Некорректный формат события модерации"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModerationHandler:
    """Обрабатывает задачу модерации."""

    repository: moderation.ModerationRepository
    announcements: announcements.AnnonceRepository
    producer: AIOKafkaProducer

    async def process_message(
        self, message: ConsumerRecord[bytes | None, bytes | None]
    ) -> None:
        """Фиксирует результат или отправляет сообщение в DLQ."""
        payload = message.value or b""
        try:
            event = TaskRequestEvent.model_validate_json(payload)
        except ValidationError:
            invalid_event = moderation_retry.ModerationFailure(
                moderation_retry.PermanentModerationError(
                    INVALID_EVENT
                ),
                attempts=1,
            )
            await self._report_failure(
                message, invalid_event, _read_identity(payload)
            )
            return

        failure = await moderation_retry.handle_with_retry(
            partial(
                self.repository.process_event,
                event,
                partial(self._predict, event.item_id),
            )
        )
        if failure is not None:
            await self._report_failure(message, failure, event)

    async def _predict(
        self, item_id: int, connection: Connection
    ) -> ModerationOutcome:
        features = await self.announcements.check_predictable(
            item_id, connection=connection
        )
        allowed = await moderation_service.predict(
            verify=features.is_verified,
            image_number=features.images_qty,
        )
        return ModerationOutcome(
            ModerationStatus.COMPLETED, is_violation=not allowed
        )

    async def _report_failure(
        self,
        message: ConsumerRecord[bytes | None, bytes | None],
        failure: moderation_retry.ModerationFailure,
        event: TaskEventIdentity | None,
    ) -> None:
        if event is not None:
            try:
                await self.repository.process_event(
                    event,
                    partial(self._fail_task, message, failure),
                )
            except exceptions.RecordNotFoundError:
                logger.warning(
                    "Результат задачи %s недоступен",
                    event.task_id,
                )
            else:
                return

        await moderation_dlq.publish_failure(
            self.producer, message, failure
        )

    async def _fail_task(
        self,
        message: ConsumerRecord[bytes | None, bytes | None],
        failure: moderation_retry.ModerationFailure,
        _connection: Connection,
    ) -> ModerationOutcome:
        await moderation_dlq.publish_failure(
            self.producer, message, failure
        )
        return ModerationOutcome(
            ModerationStatus.FAILED,
            error_message=str(failure.error),
        )


def _read_identity(payload: bytes) -> TaskEventIdentity | None:
    try:
        return TaskEventIdentity.model_validate_json(payload)
    except ValidationError:
        return None
