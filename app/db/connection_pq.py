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

    user = settings.postgres_user
    password = settings.postgres_password
    database = settings.postgres_db
    host = settings.postgres_host
    port = settings.postgres_port

    dsn = f"postgresql://{user}:{password}@{host}:{port}/{database}"

    pool: asyncpg.Pool = await asyncpg.create_pool(
        min_size=MIN_SIZE,
        max_size=MAX_SIZE,
        dsn=dsn,
    )

    app.state.pool = pool

    try:
        yield
    finally:
        await pool.close()
