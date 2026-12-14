"""stay alive."""

import pytest
from asyncpg import Pool

from app.repository.announcements import (
    AnnoncePostgresStorage,
    AnnonceRepository,
)
from app.repository.cache import PredictionCache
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
    cache: PredictionCache,
) -> AnnonceRepository:
    """Репозиторий объявлений."""
    return AnnonceRepository(
        cache=cache,
        announce_storage=AnnoncePostgresStorage(pool=pool),
    )
