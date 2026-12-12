"""Удаляет старые записи outbox и обработанных событий."""

import asyncio
from contextlib import AsyncExitStack

from asyncpg import Connection  # type: ignore[import-untyped]

from app.db.connection_pq import workers_postgres_pool

CLEANUP_LOCK_KEY = 4_001


async def cleanup(connection: Connection) -> bool:
    """Запускает очистку при свободном замке."""
    async with AsyncExitStack() as stack:
        locked = await connection.fetchval(
            "SELECT pg_try_advisory_lock($1)", CLEANUP_LOCK_KEY
        )
        if not locked:
            return False
        stack.push_async_callback(
            connection.fetchval,
            "SELECT pg_advisory_unlock($1)",
            CLEANUP_LOCK_KEY,
        )
        async with connection.transaction():
            await connection.execute(
                """
                DELETE FROM outbox
                WHERE published_at < NOW() - INTERVAL '24 hours';
                DELETE FROM processed_events
                WHERE processed_at < NOW() - INTERVAL '7 days';
                """
            )
    return True


async def main() -> None:
    """Выполняет один проход очистки."""
    async with (
        workers_postgres_pool() as pool,
        pool.acquire() as connection,
    ):
        await cleanup(connection)


if __name__ == "__main__":
    asyncio.run(main())
