"""Хранение задач модерации."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from asyncpg import Connection, Pool

from app.models.constants import MODERATION_REQUESTS_TOPIC
from app.models.tasks import ModerationOutcome, ModerationStatus
from app.repository.exceptions import RecordNotFoundError
from app.schemas.events import (
    TaskEventIdentity,
    TaskRequestEvent,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModerationRepository:
    """Записывает задачи модерации в PostgreSQL."""

    pool: Pool

    async def create_task(
        self, item_id: int, event_id: UUID
    ) -> int:
        """Атомарно создаёт задачу и событие outbox."""
        insert_task = """
            INSERT INTO moderation_results (item_id, status)
            SELECT id, $2
            FROM announcements
            WHERE id = $1
            FOR KEY SHARE
            RETURNING task_id, created_at
        """
        insert_event = """
            INSERT INTO outbox (event_id, topic, key, payload)
            VALUES ($1, $2, $3, $4)
        """
        async with (
            self.pool.acquire() as connection,
            connection.transaction(),
        ):
            row = await connection.fetchrow(
                insert_task, item_id, ModerationStatus.PENDING
            )
            if row is None:
                raise RecordNotFoundError

            event = TaskRequestEvent(
                event_id=event_id,
                task_id=row["task_id"],
                item_id=item_id,
                created_at=row["created_at"],
            )
            await connection.execute(
                insert_event,
                event.event_id,
                MODERATION_REQUESTS_TOPIC,
                str(event.item_id),
                event.model_dump_json(),
            )

        return event.task_id

    async def get_result(
        self, task_id: int
    ) -> ModerationOutcome:
        """Читает текущее состояние задачи."""
        row = await self.pool.fetchrow(
            """
            SELECT status, is_violation, error_message
            FROM moderation_results
            WHERE task_id = $1
            """,
            task_id,
        )
        if row is None:
            raise RecordNotFoundError
        return ModerationOutcome(
            status=ModerationStatus(row["status"]),
            is_violation=row["is_violation"],
            error_message=row["error_message"],
        )

    async def process_event(
        self,
        event: TaskEventIdentity,
        operation: Callable[
            [Connection], Awaitable[ModerationOutcome]
        ],
    ) -> None:
        """Атомарно фиксирует обработку события и итог задачи."""
        async with (
            self.pool.acquire() as connection,
            connection.transaction(),
        ):
            status = await connection.fetchval(
                """
                SELECT status FROM moderation_results
                WHERE task_id = $1 AND item_id = $2
                FOR UPDATE
                """,
                event.task_id,
                event.item_id,
            )
            if status is None:
                raise RecordNotFoundError
            if (
                status != ModerationStatus.PENDING
                or not await self._claim_event(
                    connection, event.event_id
                )
            ):
                logger.info(
                    "Пропускаем повтор события %s",
                    event.event_id,
                )
                return

            outcome = await operation(connection)
            await connection.execute(
                """
                UPDATE moderation_results
                SET status = $2,
                    is_violation = $3,
                    error_message = $4,
                    processed_at = NOW()
                WHERE task_id = $1
                """,
                event.task_id,
                outcome.status,
                outcome.is_violation,
                outcome.error_message,
            )

    async def _claim_event(
        self, connection: Connection, event_id: UUID
    ) -> bool:
        claimed_id = await connection.fetchval(
            """
            INSERT INTO processed_events (event_id)
            VALUES ($1)
            ON CONFLICT DO NOTHING
            RETURNING event_id
            """,
            event_id,
        )
        return claimed_id is not None
