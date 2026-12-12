"""stay alive."""

import subprocess
from collections.abc import AsyncGenerator, Generator
from pathlib import Path
from shutil import which

import asyncpg
import pytest
import pytest_asyncio
from testcontainers.community.postgres import PostgresContainer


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
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )

    return postgres


@pytest_asyncio.fixture
async def pool(
    migrations: PostgresContainer,
) -> AsyncGenerator[asyncpg.Pool]:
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
                TRUNCATE TABLE outbox, processed_events,
                               announcements, users
                RESTART IDENTITY CASCADE
                """
            )
