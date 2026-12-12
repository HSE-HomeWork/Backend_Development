"""Создание и закрытие Kafka producer."""

import json
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]

from settings import get_settings

DEFAULT_REQUEST_TIMEOUT_MS = 40_000


def _serialize_value(value: dict[str, object]) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def _serialize_key(key: str | bytes | None) -> bytes | None:
    return key.encode("utf-8") if isinstance(key, str) else key


@asynccontextmanager
async def get_kafka_producer(
    *,
    idempotent: bool = True,
    request_timeout_ms: int = DEFAULT_REQUEST_TIMEOUT_MS,
) -> AsyncGenerator[AIOKafkaProducer]:
    """Создаём продюссер для Kafka."""
    producer = AIOKafkaProducer(
        bootstrap_servers=get_settings().kafka_bootstrap,
        value_serializer=_serialize_value,
        key_serializer=_serialize_key,
        acks="all",
        enable_idempotence=idempotent,
        request_timeout_ms=request_timeout_ms,
    )
    async with AsyncExitStack() as stack:
        stack.push_async_callback(producer.stop)
        await producer.start()
        yield producer
