"""Фикстура HTTP-клиента."""

from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from asyncpg import Pool
from httpx import ASGITransport, AsyncClient
from testcontainers.community.postgres import PostgresContainer

from app.main import create_app
from settings import get_settings


@pytest_asyncio.fixture
async def client(
    migrations: PostgresContainer,
    pool: Pool,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncGenerator[AsyncClient]:
    """HTTP-клиент приложения над тестовой БД."""
    postgres = migrations

    monkeypatch.setenv("POSTGRES_USER", postgres.username)
    monkeypatch.setenv("POSTGRES_PASSWORD", postgres.password)
    monkeypatch.setenv("POSTGRES_DB", postgres.dbname)
    monkeypatch.setenv(
        "POSTGRES_HOST",
        postgres.get_container_host_ip(),
    )
    monkeypatch.setenv(
        "POSTGRES_PORT",
        str(postgres.get_exposed_port(5432)),
    )

    get_settings.cache_clear()

    app = create_app()

    try:
        async with LifespanManager(app):
            app.state.pool = pool

            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as http_client:
                yield http_client
    finally:
        get_settings.cache_clear()
