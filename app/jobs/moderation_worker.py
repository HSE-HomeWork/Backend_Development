"""Запуск воркера модерации и подтверждение Kafka offset."""

import asyncio
import contextlib
import logging
import signal
from collections.abc import Iterator

import aiokafka  # type: ignore[import-untyped]
from aiokafka.errors import (  # type: ignore[import-untyped]
    CommitFailedError,
    IllegalStateError,
)

from app import tracing
from app.db.connection_pq import workers_postgres_pool
from app.infra.kafka import consumer, producer
from app.jobs import (
    moderation_dlq,
    moderation_handler,
    worker_metrics,
)
from app.repository import announcements, cache, moderation

POLL_TIMEOUT_MS = 500

logger = logging.getLogger("moderation_worker")


async def consume_messages(
    kafka_consumer: aiokafka.AIOKafkaConsumer,
    handler: moderation_handler.ModerationHandler,
    stop_requested: asyncio.Event,
) -> None:
    """Подтверждает обработанное сообщение."""
    while not stop_requested.is_set():
        records = await kafka_consumer.getmany(
            timeout_ms=POLL_TIMEOUT_MS, max_records=1
        )
        if not records or stop_requested.is_set():
            continue
        partition, messages = next(iter(records.items()))
        message = messages[0]
        with tracing.trace(_read_trace(message.headers)):
            await handler.process_message(message)
            logger.info(
                "Обработано сообщение %s", message.offset
            )
            await _commit_offset(
                kafka_consumer, partition, message.offset
            )


def _read_trace(
    headers: list[tuple[str, bytes | None]],
) -> str | None:
    raw = dict(headers).get(tracing.KAFKA_HEADER)
    return raw.decode("ascii", errors="replace") if raw else None


async def _commit_offset(
    kafka_consumer: aiokafka.AIOKafkaConsumer,
    partition: aiokafka.TopicPartition,
    offset: int,
) -> None:
    try:
        await kafka_consumer.commit({partition: offset + 1})
    except (CommitFailedError, IllegalStateError):
        # После rebalance возможна повторная доставка.
        logger.warning(
            "Rebalance помешал подтвердить %s, offset %s",
            partition,
            offset,
        )


@contextlib.contextmanager
def _stop_on_signal() -> Iterator[asyncio.Event]:
    loop = asyncio.get_running_loop()
    stop_requested = asyncio.Event()
    with contextlib.ExitStack() as stack:
        for signum in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(signum, stop_requested.set)
            stack.callback(loop.remove_signal_handler, signum)
        yield stop_requested


async def main() -> None:
    """Запускает воркер до получения SIGTERM или SIGINT."""
    with _stop_on_signal() as stop_requested:
        async with (
            workers_postgres_pool() as pool,
            cache.prediction_cache() as storage,
            producer.get_kafka_producer(
                idempotent=False,
                request_timeout_ms=moderation_dlq.DLQ_REQUEST_TIMEOUT_MS,
            ) as kafka_producer,
            consumer.get_moderation_consumer() as kafka_consumer,
        ):
            await consume_messages(
                kafka_consumer,
                moderation_handler.ModerationHandler(
                    repository=moderation.ModerationRepository(
                        pool=pool, cache=storage
                    ),
                    announcements=announcements.AnnonceRepository(
                        cache=storage,
                        announce_storage=announcements.AnnoncePostgresStorage(
                            pool=pool
                        ),
                    ),
                    producer=kafka_producer,
                ),
                stop_requested,
            )


if __name__ == "__main__":
    tracing.configure_logging()
    worker_metrics.start_server()
    asyncio.run(main())
