"""Тут лежит менеджер подключения."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI

from settings import get_settings

MIN_SIZE = 2
MAX_SIZE = 10


@asynccontextmanager
async def lifespan_postgres_pool(
    app: FastAPI,
) -> AsyncGenerator[None]:
    """Создаём пулл к Postgre."""
    settings = get_settings()

    async with asyncpg.create_pool(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password,
        database=settings.postgres_db,
        min_size=2,
        max_size=10,
    ) as pool:
        app.state.pool = pool
        yield
