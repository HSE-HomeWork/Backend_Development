"""Тут находится основной файл приложения."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.api.metrics import (
    METRICS_PATH,
    metrics,
    observe_http,
    server_error,
)
from app.api.router import router as main_router
from app.db import lifespan_postgres_pool
from app.exception_handlers import (
    database_exception_handler,
    model_exception_handler,
    timeout_exception_handler,
    validation_exception_handler,
)
from app.repository.cache import prediction_cache
from app.repository.exceptions import DatabaseError
from app.service.moderation import ModelError
from app.tracing import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Держит пулы PostgreSQL и Redis до остановки API."""
    async with (
        lifespan_postgres_pool(app),
        prediction_cache() as cache,
    ):
        app.state.cache = cache
        yield


def create_app() -> FastAPI:
    """Создает экземпляр проекта FastAPI."""
    app = FastAPI(lifespan=lifespan)
    app.middleware("http")(observe_http)
    app.get(METRICS_PATH, include_in_schema=False)(metrics)

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )
    app.add_exception_handler(
        DatabaseError,
        database_exception_handler,
    )
    app.add_exception_handler(
        ModelError, model_exception_handler
    )
    app.add_exception_handler(
        TimeoutError, timeout_exception_handler
    )
    app.add_exception_handler(Exception, server_error)
    app.include_router(main_router)
    return app


configure_logging()
app = create_app()
