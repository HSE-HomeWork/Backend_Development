"""Обработка одного сообщения модерации."""

import logging
from dataclasses import dataclass
from functools import partial

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]
from aiokafka.structs import ConsumerRecord  # type: ignore[import-untyped]
from pydantic import ValidationError

from app.jobs import (
    moderation_dlq,
    moderation_retry,
    worker_metrics,
)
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
            partial(self._process, event)
        )
        if failure is not None:
            await self._report_failure(message, failure, event)

    async def _process(self, event: TaskEventIdentity) -> None:
        if not await self.repository.is_pending(event):
            worker_metrics.MESSAGES.labels("duplicate").inc()
            return
        features = await self.announcements.check_predictable(
            event.item_id
        )
        allowed = await moderation_service.predict(
            verify=features.is_verified,
            image_number=features.images_qty,
        )
        outcome = ModerationOutcome(
            ModerationStatus.COMPLETED, is_violation=not allowed
        )
        duration = await self.repository.process_event(
            event, outcome
        )
        worker_metrics.observe_outcome(outcome.status, duration)

    async def _report_failure(
        self,
        message: ConsumerRecord[bytes | None, bytes | None],
        failure: moderation_retry.ModerationFailure,
        event: TaskEventIdentity | None,
    ) -> None:
        publish = partial(
            moderation_dlq.publish_failure,
            self.producer,
            message,
            failure,
        )
        if event is not None:
            outcome = ModerationOutcome(
                ModerationStatus.FAILED,
                error_message=str(failure.error),
            )
            try:
                duration = await self.repository.process_event(
                    event, outcome, publish
                )
            except exceptions.RecordNotFoundError:
                logger.warning(
                    "Результат задачи %s недоступен",
                    event.task_id,
                )
            else:
                worker_metrics.observe_outcome(
                    outcome.status, duration
                )
                return

        await publish()
        worker_metrics.MESSAGES.labels("failed").inc()


def _read_identity(payload: bytes) -> TaskEventIdentity | None:
    try:
        return TaskEventIdentity.model_validate_json(payload)
    except ValidationError:
        return None
