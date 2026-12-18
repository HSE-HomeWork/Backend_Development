"""Чтение и публикация записей outbox."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import asyncpg

from app.db.connection_pq import ACQUIRE_TIMEOUT
from app.schemas.events import TaskRequestEvent


@dataclass(frozen=True)
class OutboxEvent:
    """Запись outbox, ожидающая публикации."""

    id: int
    topic: str
    key: str
    payload: TaskRequestEvent


@dataclass(frozen=True)
class OutboxRepository:
    """Хранилище записей outbox в PostgreSQL."""

    pool: asyncpg.Pool

    async def backlog(self) -> tuple[int, float]:
        """Число и возраст неопубликованных событий."""
        async with self.pool.acquire(
            timeout=ACQUIRE_TIMEOUT
        ) as connection:
            row = await connection.fetchrow(
                """
                SELECT COUNT(*),
                       EXTRACT(EPOCH FROM
                           NOW() - MIN(created_at))
                FROM outbox WHERE published_at IS NULL
                """
            )
        return row[0], float(row[1] or 0)

    @asynccontextmanager
    async def transaction(
        self,
    ) -> AsyncGenerator[asyncpg.Connection]:
        """Открываем транзакцию."""
        async with (
            self.pool.acquire(
                timeout=ACQUIRE_TIMEOUT
            ) as connection,
            connection.transaction(),
        ):
            yield connection

    async def select_unpublished_for_update(
        self,
        connection: asyncpg.Connection,
        limit: int,
    ) -> list[OutboxEvent]:
        """Вытянуть готовые задачи."""
        rows = await connection.fetch(
            """
            SELECT id, topic, key, payload
            FROM outbox
            WHERE published_at IS NULL
            ORDER BY id
            LIMIT $1
            FOR UPDATE SKIP LOCKED
            """,
            limit,
        )

        events = []
        for row in rows:
            payload = row["payload"]

            if isinstance(payload, str):
                event = TaskRequestEvent.model_validate_json(
                    payload
                )
            else:
                event = TaskRequestEvent.model_validate(payload)

            events.append(
                OutboxEvent(
                    id=row["id"],
                    topic=row["topic"],
                    key=row["key"],
                    payload=event,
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
