"""Публикация событий outbox в Kafka."""

import asyncio
import logging

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]
from aiokafka.errors import KafkaError  # type: ignore[import-untyped]
from prometheus_client import Gauge, start_http_server

from app import tracing
from app.db.connection_pq import workers_postgres_pool
from app.infra.kafka.producer import get_kafka_producer
from app.repository.outbox import OutboxEvent, OutboxRepository

UNPUBLISHED = Gauge("outbox_unpublished", "Unpublished events")
OLDEST_AGE = Gauge(
    "outbox_oldest_unpublished_age_seconds",
    "Age of oldest unpublished event",
)
METRICS_PORT = 8002
BATCH_SIZE = 100
POLL_INTERVAL_S = 2.5
RECONNECT_INTERVAL_S = 2.5

logger = logging.getLogger("outbox_relay")


async def _publish(
    event: OutboxEvent, producer: AIOKafkaProducer
) -> None:
    with tracing.trace(event.payload.trace_id) as trace_id:
        await producer.send_and_wait(
            event.topic,
            key=event.key,
            headers=[(tracing.KAFKA_HEADER, trace_id.encode())],
            value=event.payload.model_dump(
                mode="json", exclude={"trace_id"}
            ),
        )
        logger.info(
            "Опубликована задача %s", event.payload.task_id
        )


async def publish_batch(
    repository: OutboxRepository,
    producer: AIOKafkaProducer,
    batch_size: int = BATCH_SIZE,
) -> int:
    """Публикует пачку сообщений и возвращает их количество."""
    async with repository.transaction() as connection:
        events = await repository.select_unpublished_for_update(
            connection=connection,
            limit=batch_size,
        )

        if not events:
            return 0

        published_ids = []

        for event in events:
            # Сохраняем порядок публикации событий одной пачки.
            await _publish(event, producer)  # noqa: WPS476
            published_ids.append(event.id)

        await repository.mark_published(
            connection=connection,
            ids=published_ids,
        )

        return len(published_ids)


async def _publish_forever(
    repository: OutboxRepository, producer: AIOKafkaProducer
) -> None:
    while True:
        published = await publish_batch(
            repository=repository, producer=producer
        )
        if published:
            logger.info("Опубликовано событий: %s", published)
        else:
            await asyncio.sleep(POLL_INTERVAL_S)


async def _observe_backlog(repository: OutboxRepository) -> None:
    while True:
        count, age = await repository.backlog()
        UNPUBLISHED.set(count)
        OLDEST_AGE.set(age)
        await asyncio.sleep(POLL_INTERVAL_S)


async def _run_relay(repository: OutboxRepository) -> None:
    while True:
        try:
            async with get_kafka_producer() as producer:
                logger.info("Relay запущен")
                await _publish_forever(repository, producer)
        except KafkaError as error:
            logger.warning(
                "Ошибка Kafka (%s), повтор через %s секунд",
                error,
                RECONNECT_INTERVAL_S,
            )
            await asyncio.sleep(RECONNECT_INTERVAL_S)


async def main() -> None:
    """Обновляет метрики даже при переподключении к Kafka."""
    async with (
        workers_postgres_pool() as pool,
        asyncio.TaskGroup() as group,
    ):
        repository = OutboxRepository(pool=pool)
        group.create_task(_observe_backlog(repository))
        group.create_task(_run_relay(repository))


if __name__ == "__main__":
    tracing.configure_logging()
    start_http_server(METRICS_PORT)
    asyncio.run(main())
