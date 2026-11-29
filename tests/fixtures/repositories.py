"""stay alive."""

import pytest
from asyncpg import Pool

from app.repository.announcements import (
    AnnoncePostgresStorage,
    AnnonceRepository,
)
from app.repository.users import (
    UserPostgresStorage,
    UserRepository,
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
