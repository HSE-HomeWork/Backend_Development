"""Ручки к бд для объеявлений."""

from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

import asyncpg  # type: ignore[import-untyped]

from app.db.connection_pq import ACQUIRE_TIMEOUT
from app.models import (
    AnnouncementCreateModel,
    AnnouncementModel,
    PredictionData,
)
from app.repository.cache import PredictionCache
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
        self,
        announce_id: int,
        *,
        connection: asyncpg.Connection | None = None,
    ) -> asyncpg.Record:
        """Вытянуть юзера по объявлению."""
        query = """
            SELECT u.is_verified, a.images_qty
            FROM users u
            JOIN announcements a ON a.user_id = u.id
            WHERE a.id = $1::INTEGER AND NOT a.is_closed
        """

        if connection is None:
            async with self.pool.acquire(
                timeout=ACQUIRE_TIMEOUT
            ) as conn:
                row = await conn.fetchrow(query, announce_id)
        else:
            row = await connection.fetchrow(query, announce_id)

        if row is None:
            raise RecordNotFoundError

        return row

    @asynccontextmanager
    async def lock_open(
        self, item_id: int
    ) -> AsyncGenerator[None]:
        """Блокирует закрытие до записи в кэш."""
        async with (
            self.pool.acquire(
                timeout=ACQUIRE_TIMEOUT
            ) as connection,
            connection.transaction(),
        ):
            opened = await connection.fetchval(
                """
                SELECT id FROM announcements
                WHERE id = $1 AND NOT is_closed FOR SHARE
                """,
                item_id,
            )
            if opened is None:
                raise RecordNotFoundError
            yield


@dataclass(frozen=True)
class AnnonceRepository:
    """Верхнеуровневая работа над БД."""

    announce_storage: AnnoncePostgresStorage
    cache: PredictionCache

    async def predict(
        self,
        item_id: int,
        model: Callable[[bool, int], Awaitable[bool]],
    ) -> bool:
        """Возвращает решение модели для открытого объявления."""
        cached = await self.cache.read_prediction(item_id)
        if cached is not None:
            return cached
        features = await self.check_predictable(item_id)
        allowed = await model(
            features.is_verified, features.images_qty
        )

        # Пока работала модель, объявление могли закрыть.
        async with self.announce_storage.lock_open(item_id):
            await self.cache.write_prediction(
                item_id, allowed=allowed
            )
        return allowed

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
        self,
        announce_id: int,
        *,
        connection: asyncpg.Connection | None = None,
    ) -> PredictionData:
        """По id объявления показать юзера."""
        raw_announce = (
            await self.announce_storage.check_predictable(
                announce_id=announce_id,
                connection=connection,
            )
        )
        return PredictionData.model_validate(dict(raw_announce))
