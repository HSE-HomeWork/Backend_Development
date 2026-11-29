"""Тут находится основной файл приложения."""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.api.router import router as main_router
from app.db import lifespan_postgres_pool
from app.exception_handlers import (
    database_exception_handler,
    validation_exception_handler,
)
from app.repository.exceptions import DatabaseError


def create_app() -> FastAPI:
    """Создает экземпляр проекта FastAPI."""
    app = FastAPI(lifespan=lifespan_postgres_pool)

    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )
    app.add_exception_handler(
        DatabaseError,
        database_exception_handler,
    )
    app.include_router(main_router)
    return app


app = create_app()
