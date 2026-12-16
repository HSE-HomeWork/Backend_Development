"""Асинхронный клиент Redis."""

import logging
from asyncio import TaskGroup
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

from settings import get_settings

logger = logging.getLogger(__name__)
SOCKET_TIMEOUT = 0.15


@asynccontextmanager
async def get_redis_client() -> AsyncGenerator[Redis]:
    """Открывает клиент Redis и закрывает пул при выходе."""
    settings = get_settings()
    if (
        settings.redis_min_connections
        > settings.redis_max_connections
    ):
        msg = "REDIS_MIN_CONNECTIONS > REDIS_MAX_CONNECTIONS"
        raise ValueError(msg)

    async with Redis(
        host=settings.redis_host,
        socket_connect_timeout=SOCKET_TIMEOUT,
        socket_timeout=SOCKET_TIMEOUT,
        retry=Retry(NoBackoff(), retries=0),
        port=settings.redis_port,
        max_connections=settings.redis_max_connections,
    ) as client:
        # Redis открывает соединения по требованию. Удерживаем
        # их до конца прогрева для получения разных соединений.
        try:
            async with (
                AsyncExitStack() as stack,
                TaskGroup() as group,
            ):
                for _ in range(settings.redis_min_connections):
                    group.create_task(
                        stack.enter_async_context(
                            client.client()
                        )
                    )
        except* RedisError:
            logger.warning("Redis недоступен при прогреве")
        yield client
