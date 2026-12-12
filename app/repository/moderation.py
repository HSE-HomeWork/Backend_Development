"""Хранение задач модерации."""

from dataclasses import dataclass
from uuid import UUID

from asyncpg import Pool

from app.models.constants import MODERATION_REQUESTS_TOPIC
from app.models.tasks import ModerationStatus
from app.repository.exceptions import RecordNotFoundError
from app.schemas.events import TaskRequestEvent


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
