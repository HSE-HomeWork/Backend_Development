"""Ручки для relay-я и воркеров."""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import asyncpg

from app.schemas.events import OutboxEvent


@dataclass(frozen=True)
class OutboxPostgresStorage:
    """Прямые обращения к БД."""

    pool: asyncpg.Pool

    @asynccontextmanager
    async def transaction(
        self,
    ) -> AsyncGenerator[asyncpg.Connection]:
        """Открываем транзакцию."""
        async with (
            self.pool.acquire() as connection,
            connection.transaction(),
        ):
            yield connection

    async def select_unpublished_for_update(
        self,
        connection: asyncpg.Connection,
        limit: int,
    ) -> list[OutboxEvent]:
        """Вытянуть готовые задачи."""
        query = """
            SELECT id, topic, key, payload
            FROM outbox
            WHERE published_at IS NULL
            ORDER BY id
            LIMIT $1
            FOR UPDATE SKIP LOCKED
        """

        rows = await connection.fetch(query, limit)

        events = []
        for row in rows:
            payload = row["payload"]

            if isinstance(payload, str):
                payload = json.loads(payload)

            events.append(
                OutboxEvent(
                    id=row["id"],
                    topic=row["topic"],
                    key=row["key"],
                    payload=payload,
                )
            )

        return events

    async def mark_published(
        self,
        connection: asyncpg.Connection,
        ids: list[int],
    ) -> None:
        """Отмечаем события опубликованными."""
        if not ids:
            return

        query = """
            UPDATE outbox
            SET published_at = NOW()
            WHERE id = ANY($1::BIGINT[])
        """

        await connection.execute(query, ids)


@dataclass(frozen=True)
class OutboxRepository:
    """Верхнеуровневая работа с Outbox."""

    storage: OutboxPostgresStorage

    @asynccontextmanager
    async def transaction(
        self,
    ) -> AsyncGenerator[asyncpg.Connection]:
        """Открываем транзакцию."""
        async with self.storage.transaction() as connection:
            yield connection

    async def select_unpublished_for_update(
        self,
        connection: asyncpg.Connection,
        limit: int,
    ) -> list[OutboxEvent]:
        """Вытянуть готовые задачи списком."""
        return await self.storage.select_unpublished_for_update(
            connection=connection,
            limit=limit,
        )

    async def mark_published(
        self,
        connection: asyncpg.Connection,
        ids: list[int],
    ) -> None:
        """Отмечаем события опубликованными."""
        await self.storage.mark_published(
            connection=connection,
            ids=ids,
        )
