"""Публикация событий outbox в Kafka."""

import asyncio
import logging

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]
from aiokafka.errors import KafkaError  # type: ignore[import-untyped]

from app.db.connection_pq import workers_postgres_pool
from app.infra.kafka.producer import get_kafka_producer
from app.repository.outbox import OutboxRepository

BATCH_SIZE = 100
POLL_INTERVAL_S = 2.5
RECONNECT_INTERVAL_S = 2.5

logger = logging.getLogger("outbox_relay")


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
            await producer.send_and_wait(  # noqa: WPS476
                event.topic,
                key=event.key,
                value=event.payload.model_dump(mode="json"),
            )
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


async def main() -> None:
    """Запускаем цикл, который публикует события в Kafka."""
    async with workers_postgres_pool() as pool:
        repository = OutboxRepository(pool=pool)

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


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
