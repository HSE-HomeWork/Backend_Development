"""Асинхронный клиент Redis."""

from asyncio import TaskGroup
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager

from redis.asyncio import Redis

from settings import get_settings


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
        port=settings.redis_port,
        max_connections=settings.redis_max_connections,
    ) as client:
        # Redis открывает соединения по требованию. Удерживаем
        # их до конца прогрева для получения разных соединений.
        async with (
            AsyncExitStack() as stack,
            TaskGroup() as group,
        ):
            for _ in range(settings.redis_min_connections):
                group.create_task(
                    stack.enter_async_context(client.client())
                )
        yield client
