"""Ручки к бд для объеявлений."""

import json
from dataclasses import dataclass
from uuid import UUID

import asyncpg  # type: ignore[import-untyped]

from app.models import (
    AnnouncementCreateModel,
    AnnouncementModel,
    PredictionData,
)
from app.models.constants import MODERATION_REQUESTS_TOPIC
from app.models.tasks import TaskDataResponse
from app.repository.exceptions import (
    RecordCreationError,
    RecordNotFoundError,
    RecordRequirementNotFoundError,
)


@dataclass(frozen=True)
class AnnoncePostgresStorage:
    """Прямые обращения к БД."""

    pool: asyncpg.Pool

    async def insert(
        self,
        user_id: int,
        name: str,
        category: int,
        images_qty: int,
        description: str = "",
    ) -> asyncpg.Record:
        """Добавить объявление в таблицу."""
        query = """
            INSERT INTO  announcements (name, user_id,
            description, category,images_qty)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING *
        """
        try:
            raw = await self.pool.fetchrow(
                query,
                name,
                user_id,
                description,
                category,
                images_qty,
            )
        except asyncpg.ForeignKeyViolationError as exc:
            raise RecordRequirementNotFoundError from exc
        if raw is None:
            raise RecordCreationError
        return raw

    async def select(self, announce_id: int) -> asyncpg.Record:
        """Вытянуть одно объявление."""
        query = """
            SELECT *
            FROM announcements
            WHERE id = $1::INTEGER
        """
        row = await self.pool.fetchrow(query, announce_id)
        if row is None:
            raise RecordNotFoundError
        return row

    async def check_predictable(
        self, announce_id: int
    ) -> asyncpg.Record:
        """Вытянуть юзера по объявлению."""
        query = """
            SELECT u.is_verified, a.images_qty
            FROM users u
            JOIN announcements a ON a.user_id = u.id
            WHERE a.id = $1::INTEGER
        """

        row = await self.pool.fetchrow(query, announce_id)

        if row is None:
            raise RecordNotFoundError

        return row

    async def async_create_task(
        self, item_id: int, event_id: UUID
    ) -> TaskDataResponse:
        """Создание задачи для асинхронного предсказания."""
        first_query = (
            """SELECT id FROM announcements WHERE id = $1"""
        )
        second_query = """
            INSERT INTO moderation_results (
            item_id,status,is_violation,error_message)
            VALUES ($1, 'pending', NULL, NULL)
            RETURNING id, status,created_at
        """
        third_query = """
            INSERT INTO outbox (event_id, topic, key, payload)
            VALUES ($1, $2, $3, $4)"""
        async with (
            self.pool.acquire() as connection,
            connection.transaction(),
        ):
            row = await connection.fetchrow(first_query, item_id)
            if row is None:
                raise RecordNotFoundError

            task_row = await connection.fetchrow(
                second_query, item_id
            )
            if task_row is None:
                raise RecordCreationError

            payload = json.dumps(
                {
                    "event_id": str(event_id),
                    "task_id": task_row["id"],
                    "item_id": item_id,
                    "created_at": task_row[
                        "created_at"
                    ].isoformat(),
                }
            )
            await connection.execute(
                third_query,
                event_id,
                MODERATION_REQUESTS_TOPIC,
                str(item_id),
                payload,
            )

        return TaskDataResponse(
            task_id=task_row["id"], status=task_row["status"]
        )


@dataclass(frozen=True)
class AnnonceRepository:
    """Верхнеуровневая работа над БД."""

    announce_storage: AnnoncePostgresStorage

    async def create(
        self,
        announce: AnnouncementCreateModel,
    ) -> AnnouncementModel:
        """Запись объявления в БД."""
        raw_announce = await self.announce_storage.insert(
            name=announce.name,
            user_id=announce.user_id,
            description=announce.description,
            category=announce.category,
            images_qty=announce.images_qty,
        )
        return AnnouncementModel.model_validate(
            dict(raw_announce)
        )

    async def read_by_id(
        self, announce_id: int
    ) -> AnnouncementModel:
        """Вытянуть по id."""
        raw_announce = await self.announce_storage.select(
            announce_id=announce_id,
        )
        return AnnouncementModel.model_validate(
            dict(raw_announce)
        )

    async def check_predictable(
        self, announce_id: int
    ) -> PredictionData:
        """По id объявления показать юзера."""
        raw_announce = (
            await self.announce_storage.check_predictable(
                announce_id=announce_id,
            )
        )
        return PredictionData.model_validate(dict(raw_announce))

    async def async_create_task(
        self, item_id: int, event_id: UUID
    ) -> TaskDataResponse:
        """Вынимаем из объявлений по id и создаём задачу."""
        return await self.announce_storage.async_create_task(
            item_id=item_id, event_id=event_id
        )
