"""Общие фикстуры для тестирования."""

import subprocess
from collections.abc import AsyncGenerator, Generator
from pathlib import Path
from shutil import which

import asyncpg
import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from asyncpg import Pool
from httpx import ASGITransport, AsyncClient
from testcontainers.postgres import PostgresContainer

from app.main import create_app
from app.models import AnnouncementCreateModel, UserCreateModel
from app.repository.announcements import (
    AnnoncePostgresStorage,
    AnnonceRepository,
)
from app.repository.users import (
    UserPostgresStorage,
    UserRepository,
)
from settings import get_settings


@pytest.fixture(scope="session")
def postgres_container() -> Generator[PostgresContainer]:
    """Запускает тестовый PostgreSQL."""
    with PostgresContainer(
        "postgres:16",
        username="test_user",
        password="test_123",  # noqa: S106
        dbname="hw_test",
    ) as postgres:
        yield postgres


@pytest.fixture(scope="session")
def migrations(
    postgres_container: PostgresContainer,
) -> PostgresContainer:
    """Применяет миграции к тестовой БД."""
    postgres = postgres_container

    dsn = (
        f"dbname={postgres.dbname} "
        f"user={postgres.username} "
        f"password={postgres.password} "
        f"host={postgres.get_container_host_ip()} "
        f"port={postgres.get_exposed_port(5432)}"
    )

    executable = which("pgmigrate")

    if executable is None:
        raise RuntimeError

    subprocess.run(  # noqa: S603
        [
            executable,
            "-d",
            "app/db",
            "-c",
            dsn,
            "-t",
            "latest",
            "migrate",
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )

    return postgres


@pytest_asyncio.fixture
async def pool(
    migrations: PostgresContainer,
) -> AsyncGenerator[Pool]:
    """Создаёт тестовый пул соединений."""
    postgres = migrations

    async with asyncpg.create_pool(
        user=postgres.username,
        password=postgres.password,
        database=postgres.dbname,
        host=postgres.get_container_host_ip(),
        port=int(postgres.get_exposed_port(5432)),
        min_size=1,
        max_size=2,
    ) as connection_pool:
        try:
            yield connection_pool
        finally:
            await connection_pool.execute(
                """
                TRUNCATE TABLE announcements, users
                RESTART IDENTITY CASCADE
                """
            )


@pytest.fixture
def user_repository(pool: Pool) -> UserRepository:
    """Репозиторий пользователей."""
    return UserRepository(
        user_storage=UserPostgresStorage(pool=pool),
    )


@pytest.fixture
def announcement_repository(
    pool: Pool,
) -> AnnonceRepository:
    """Репозиторий объявлений."""
    return AnnonceRepository(
        announce_storage=AnnoncePostgresStorage(pool=pool),
    )


@pytest.fixture
def user_data() -> UserCreateModel:
    """Данные нового пользователя."""
    return UserCreateModel(
        first_name="Ivan",
        last_name="Ivanov",
    )


@pytest_asyncio.fixture
async def announcement_data(
    user_repository: UserRepository,
    user_data: UserCreateModel,
) -> AnnouncementCreateModel:
    """Данные нового объявления."""
    user = await user_repository.create(user_data)

    return AnnouncementCreateModel(
        user_id=user.id,
        name="Phone",
        description="Test announcement",
        category=1,
        images_qty=3,
    )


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
