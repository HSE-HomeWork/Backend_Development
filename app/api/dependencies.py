"""Обратиться к пуллу к постгре."""

from typing import Annotated

from asyncpg import Pool
from fastapi import Depends, Request

from app.repository.announcements import (
    AnnoncePostgresStorage,
    AnnonceRepository,
)
from app.repository.moderation import ModerationRepository
from app.service.bulkhead import ModelGate


def get_pool_postgres(request: Request) -> Pool:
    """Возвращает пулл соединений к Постгрес из FastAPI."""
    return request.app.state.pool


def get_announcement_repository(
    request: Request,
    pool: Annotated[Pool, Depends(get_pool_postgres)],
) -> AnnonceRepository:
    """Возвращает готовый модуль репозитория для БД."""
    return AnnonceRepository(
        announce_storage=AnnoncePostgresStorage(pool=pool),
        cache=request.app.state.cache,
    )


def get_moderation_repository(
    request: Request,
    pool: Annotated[Pool, Depends(get_pool_postgres)],
) -> ModerationRepository:
    """Возвращает репозиторий задач модерации."""
    return ModerationRepository(
        pool=pool, cache=request.app.state.cache
    )


async def get_model(request: Request) -> ModelGate:
    """Создаёт один семафор на экземпляр API."""
    state = request.app.state
    if not hasattr(state, "model"):
        state.model = ModelGate()
    model: ModelGate = state.model
    return model
