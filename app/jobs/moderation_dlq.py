"""Публикация ошибок модерации в DLQ."""

import asyncio
import base64
import json
import logging
from datetime import UTC, datetime
from math import isfinite

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]
from aiokafka.structs import ConsumerRecord  # type: ignore[import-untyped]

from app.jobs.moderation_retry import ModerationFailure
from app.jobs.worker_metrics import DLQ
from app.models.constants import MODERATION_DLQ_TOPIC

DLQ_REQUEST_TIMEOUT_MS = 5_000
DLQ_TIMEOUT_S = 12

logger = logging.getLogger(__name__)


async def publish_failure(
    producer: AIOKafkaProducer,
    message: ConsumerRecord[bytes | None, bytes | None],
    failure: ModerationFailure,
) -> None:
    """Публикует исходное сообщение и контекст ошибки."""
    await asyncio.wait_for(
        producer.send_and_wait(
            MODERATION_DLQ_TOPIC,
            key=message.key,
            value={
                "payload": _original_payload(message.value),
                "error_type": type(failure.error).__name__,
                "error_message": str(failure.error),
                "attempts": failure.attempts,
                "failed_at": datetime.now(UTC).isoformat(),
                "topic": message.topic,
                "partition": message.partition,
                "offset": message.offset,
            },
        ),
        timeout=DLQ_TIMEOUT_S,
    )
    DLQ.inc()
    logger.warning(
        "Сообщение отправлено в DLQ: %s[%s], offset %s",
        message.topic,
        message.partition,
        message.offset,
    )


def _original_payload(payload: bytes | None) -> object:
    if payload is None:
        return None
    try:
        return json.loads(
            payload,
            parse_constant=_finite_float,
            parse_float=_finite_float,
        )
    except (ValueError, RecursionError):
        return {
            "encoding": "base64",
            "data": base64.b64encode(payload).decode("ascii"),
        }


def _finite_float(value: str) -> float:
    parsed = float(value)
    if not isfinite(parsed):
        raise ValueError
    return parsed
