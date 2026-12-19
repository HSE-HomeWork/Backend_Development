"""Ретраи и подтверждение offset без Kafka и PostgreSQL."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiokafka import TopicPartition  # type: ignore[import-untyped]
from aiokafka.errors import KafkaConnectionError  # type: ignore[import-untyped]

from app.jobs import moderation_retry, moderation_worker
from app.jobs.moderation_handler import ModerationHandler
from app.models.constants import (
    MODERATION_DLQ_TOPIC,
    MODERATION_REQUESTS_TOPIC,
)
from app.service.moderation import ModelError
from tests.metrics import sample


@pytest.mark.parametrize(
    ("attempt", "expected"), [(0, 0.5), (1, 1.0), (10, 5.0)]
)
def test_backoff_range(attempt: int, expected: float) -> None:
    """Проверяет рост задержки, потолок и диапазон jitter."""
    delay = moderation_retry.backoff_delay(attempt)
    assert expected <= delay <= expected + 0.25


@pytest.mark.parametrize("error", [TimeoutError, ModelError])
async def test_retry_limit(
    monkeypatch: pytest.MonkeyPatch,
    error: type[Exception],
) -> None:
    """После трёх сбоев задача готова для DLQ."""
    monkeypatch.setattr(moderation_retry, "sleep", AsyncMock())
    operation = AsyncMock(side_effect=error)

    metric = "moderation_retries_total"
    before = sample(metric)
    failure = await moderation_retry.handle_with_retry(operation)

    assert sample(metric) - before == operation.await_count - 1
    assert failure is not None
    assert (failure.attempts, operation.await_count) == (3, 3)


@pytest.mark.parametrize(
    ("payload", "encoded", "dlq_ok"),
    [
        (b"\xff", "/w==", True),
        (b"1e400", "MWU0MDA=", True),
        (b"\xff", "/w==", False),
    ],
)
async def test_offset_depends_on_dlq(
    payload: bytes, encoded: str, *, dlq_ok: bool
) -> None:
    """Дожидается результата DLQ перед коммитом offset."""
    partition = TopicPartition(MODERATION_REQUESTS_TOPIC, 2)
    consumer = AsyncMock()
    consumer.getmany.side_effect = [
        {
            partition: [
                SimpleNamespace(
                    topic=partition.topic,
                    partition=partition.partition,
                    key=b"1",
                    value=payload,
                    offset=42,
                    headers=[],
                )
            ],
        }
    ]
    stop_requested = asyncio.Event()
    handler = ModerationHandler(
        repository=AsyncMock(),
        announcements=AsyncMock(),
        producer=AsyncMock(),
    )

    async def publish(
        topic: str, *, key: bytes, value: dict[str, object]
    ) -> None:
        assert (topic, key, value["payload"]) == (
            MODERATION_DLQ_TOPIC,
            b"1",
            {"encoding": "base64", "data": encoded},
        )
        consumer.commit.assert_not_awaited()
        if not dlq_ok:
            raise KafkaConnectionError
        stop_requested.set()

    handler.producer.send_and_wait.side_effect = publish

    before = sample("moderation_dlq_total")
    if dlq_ok:
        await moderation_worker.consume_messages(
            consumer, handler, stop_requested
        )
        consumer.commit.assert_awaited_once_with({partition: 43})
    else:
        with pytest.raises(KafkaConnectionError):
            await moderation_worker.consume_messages(
                consumer, handler, stop_requested
            )
        consumer.commit.assert_not_awaited()
    assert sample("moderation_dlq_total") - before == int(dlq_ok)
