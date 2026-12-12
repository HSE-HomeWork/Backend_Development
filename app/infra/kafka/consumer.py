"""Подключение консьюмера задач модерации к Kafka."""

from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager

from aiokafka import AIOKafkaConsumer  # type: ignore[import-untyped]

from app.models.constants import MODERATION_REQUESTS_TOPIC
from settings import get_settings


@asynccontextmanager
async def get_moderation_consumer() -> AsyncGenerator[
    AIOKafkaConsumer
]:
    """Запускает консьюмер для задач модерации."""
    settings = get_settings()
    consumer = AIOKafkaConsumer(
        MODERATION_REQUESTS_TOPIC,
        bootstrap_servers=settings.kafka_bootstrap,
        group_id=settings.kafka_consumer_group,
        client_id=settings.kafka_client_id,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    async with AsyncExitStack() as stack:
        stack.push_async_callback(consumer.stop)
        await consumer.start()
        yield consumer
