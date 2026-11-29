"""Операции для работы над юзерами."""

from dataclasses import dataclass

import asyncpg
from asyncpg import Pool
from models import UserCreateModel, UserModel
from repository.exceptions import (
    RecordCreationError,
    RecordNotFoundError,
)


@dataclass(frozen=True)
class UserPostgresStorage:
    """Прямые обращения к БД."""

    pool: Pool

    async def insert(
        self,
        first_name: str,
        last_name: str,
    ) -> asyncpg.Record:
        """Добавить юзера в таблицу."""
        query = """
            INSERT INTO users (first_name, last_name)
            VALUES ($1, $2)
            RETURNING *
        """
        raw = await self.pool.fetchrow(
            query,
            first_name,
            last_name,
        )
        if raw is None:
            raise RecordCreationError
        return raw

    async def select(self, user_id: int) -> asyncpg.Record:
        """Вытянуть одного юзера."""
        query = """
            SELECT *
            FROM users
            WHERE id = $1::INTEGER
        """
        row = await self.pool.fetchrow(query, user_id)
        if row is None:
            raise RecordNotFoundError
        return row


@dataclass(frozen=True)
class UserRepository:
    """Верхнеуровневая работа над БД."""

    user_storage: UserPostgresStorage

    async def create(
        self,
        user: UserCreateModel,
    ) -> UserModel:
        """Запись пользователя в БД."""
        raw_user = await self.user_storage.insert(
            first_name=user.first_name,
            last_name=user.last_name,
        )
        return UserModel.model_validate(dict(raw_user))

    async def read_by_id(self, user_id: int) -> UserModel:
        """Вытянуть по user_id."""
        raw_user = await self.user_storage.select(
            user_id=user_id
        )
        return UserModel.model_validate(dict(raw_user))
