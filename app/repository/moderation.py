"""Хранение задач модерации."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from asyncpg import Connection, Pool

from app.db.connection_pq import ACQUIRE_TIMEOUT
from app.models.constants import MODERATION_REQUESTS_TOPIC
from app.models.tasks import ModerationOutcome, ModerationStatus
from app.repository.cache import PredictionCache
from app.repository.exceptions import RecordNotFoundError
from app.schemas.events import (
    TaskEventIdentity,
    TaskRequestEvent,
)
from app.tracing import TRACE_ID

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModerationRepository:
    """Записывает задачи модерации в PostgreSQL."""

    pool: Pool
    cache: PredictionCache

    async def create_task(
        self, item_id: int, event_id: UUID
    ) -> int:
        """Атомарно создаёт задачу и событие outbox."""
        insert_task = """
            INSERT INTO moderation_results (item_id, status)
            SELECT id, $2
            FROM announcements
            WHERE id = $1 AND NOT is_closed
            FOR SHARE
            RETURNING task_id, created_at
        """
        insert_event = """
            INSERT INTO outbox (event_id, topic, key, payload)
            VALUES ($1, $2, $3, $4)
        """
        async with (
            self.pool.acquire(
                timeout=ACQUIRE_TIMEOUT
            ) as connection,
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
                trace_id=TRACE_ID.get(),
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
        cached = await self.cache.read_result(task_id)
        if cached is not None:
            return cached

        # Запись в кэш завершаем до UPDATE или DELETE воркера
        # и ручки закрытия, иначе можно вернуть устаревший ключ.
        async with (
            self.pool.acquire(
                timeout=ACQUIRE_TIMEOUT
            ) as connection,
            connection.transaction(),
        ):
            row = await connection.fetchrow(
                """
                SELECT status, is_violation, error_message
                FROM moderation_results
                WHERE task_id = $1 FOR SHARE
                """,
                task_id,
            )
            if row is None:
                raise RecordNotFoundError
            outcome = ModerationOutcome(
                status=ModerationStatus(row["status"]),
                is_violation=row["is_violation"],
                error_message=row["error_message"],
            )
            await self.cache.write_result(task_id, outcome)
            return outcome

    async def close(self, item_id: int) -> None:
        """Закрывает объявление и удаляет результаты."""
        async with (
            self.pool.acquire(
                timeout=ACQUIRE_TIMEOUT
            ) as connection,
            connection.transaction(),
        ):
            closed = await connection.fetchval(
                """
                UPDATE announcements SET is_closed = TRUE
                WHERE id = $1 RETURNING id
                """,
                item_id,
            )
            if closed is None:
                raise RecordNotFoundError
            rows = await connection.fetch(
                """
                DELETE FROM moderation_results
                WHERE item_id = $1 RETURNING task_id
                """,
                item_id,
            )
            await self.cache.delete_item(
                item_id, [row["task_id"] for row in rows]
            )

    async def is_pending(self, event: TaskEventIdentity) -> bool:
        """Отсекает повтор до вызова модели."""
        async with self.pool.acquire(
            timeout=ACQUIRE_TIMEOUT
        ) as connection:
            status: str | None = await connection.fetchval(
                """
                SELECT status FROM moderation_results
                WHERE task_id = $1 AND item_id = $2
                """,
                event.task_id,
                event.item_id,
            )
        if status is None:
            raise RecordNotFoundError
        return status == ModerationStatus.PENDING

    async def process_event(
        self,
        event: TaskEventIdentity,
        outcome: ModerationOutcome,
        publish_failure: Callable[[], Awaitable[None]]
        | None = None,
    ) -> float | None:
        """Атомарно фиксирует обработку события и итог задачи."""
        async with (
            self.pool.acquire(
                timeout=ACQUIRE_TIMEOUT
            ) as connection,
            connection.transaction(),
        ):
            if not await self._claim_event(connection, event):
                return None

            if publish_failure is not None:
                await publish_failure()
            duration = await connection.fetchval(
                """
                UPDATE moderation_results
                SET status = $2,
                    is_violation = $3,
                    error_message = $4,
                    processed_at = clock_timestamp()
                WHERE task_id = $1
                RETURNING EXTRACT(
                    EPOCH FROM processed_at - created_at
                )::double precision
                """,
                event.task_id,
                outcome.status,
                outcome.is_violation,
                outcome.error_message,
            )
            await self.cache.delete_result(event.task_id)
            return float(duration)

    async def _claim_event(
        self, connection: Connection, event: TaskEventIdentity
    ) -> bool:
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
            # После /close событие ещё может прийти из Kafka.
            if await connection.fetchval(
                """
                SELECT is_closed FROM announcements
                WHERE id = $1
                """,
                event.item_id,
            ):
                return False
            raise RecordNotFoundError
        if status != ModerationStatus.PENDING:
            logger.info(
                "Пропускаем повтор события %s", event.event_id
            )
            return False

        claimed_id = await connection.fetchval(
            """
            INSERT INTO processed_events (event_id)
            VALUES ($1)
            ON CONFLICT DO NOTHING
            RETURNING event_id
            """,
            event.event_id,
        )
        return claimed_id is not None
