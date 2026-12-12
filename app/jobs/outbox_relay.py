"""Продюсер для записи в брокер."""

import asyncio
import logging

from aiokafka import AIOKafkaProducer  # type: ignore[import-untyped]
from aiokafka.errors import KafkaError  # type: ignore[import-untyped]

from app.db.connection_pq import workers_postgres_pool
from app.infra.kafka.producer import get_kafka_producer
from app.repository.outbox import (
    OutboxPostgresStorage,
    OutboxRepository,
)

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
            await producer.send_and_wait(
                event.topic,
                key=event.key,
                value=event.payload,
            )
            published_ids.append(event.id)

        await repository.mark_published(
            connection=connection,
            ids=published_ids,
        )

        return len(published_ids)


async def main() -> None:
    """Запускаем цикл, который публикует события в Kafka."""
    async with workers_postgres_pool() as pool:
        storage = OutboxPostgresStorage(pool=pool)
        repository = OutboxRepository(storage=storage)

        while True:
            try:
                async with get_kafka_producer() as producer:
                    logger.info("Relay запущен")

                    while True:
                        published = await publish_batch(
                            repository=repository,
                            producer=producer,
                            batch_size=BATCH_SIZE,
                        )

                        if published == 0:
                            await asyncio.sleep(POLL_INTERVAL_S)
                        else:
                            logger.info(
                                "Опубликовано событий: %s",
                                published,
                            )

            except KafkaError as error:
                logger.warning(
                    "Kafka недоступна (%s), повтор через %s с",
                    error,
                    RECONNECT_INTERVAL_S,
                )
                await asyncio.sleep(RECONNECT_INTERVAL_S)


if __name__ == "__main__":
    asyncio.run(main())
