"""Тут заводим продюссер."""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]

from settings import get_settings

settings = get_settings()


def _serialize_value(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, default=str
    ).encode("utf-8")


def _serialize_key(key: str | None) -> bytes | None:
    return None if key is None else key.encode("utf-8")


@asynccontextmanager
async def get_kafka_producer() -> AsyncGenerator[
    AIOKafkaProducer
]:
    """Создаём продюссер для Kafka."""
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap,
        value_serializer=_serialize_value,
        key_serializer=_serialize_key,
        acks="all",
        enable_idempotence=True,
    )
    await producer.start()
    try:
        yield producer
    finally:
        await producer.stop()
