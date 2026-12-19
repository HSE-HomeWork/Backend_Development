"""Обработчики исключений приложения."""

from types import MappingProxyType

from fastapi import Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.repository.exceptions import (
    RecordNotFoundError,
    RecordRequirementNotFoundError,
)
from app.service.bulkhead import ModelBusy

DETAIL = "detail"
DATABASE_ERROR_STATUSES = MappingProxyType(
    {
        RecordNotFoundError: status.HTTP_404_NOT_FOUND,
        RecordRequirementNotFoundError: status.HTTP_409_CONFLICT,
    }
)


async def validation_exception_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    """Обрабатывает ошибки валидации входных данных."""
    if not isinstance(exc, RequestValidationError):
        raise exc
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={DETAIL: jsonable_encoder(exc.errors())},
    )


async def database_exception_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    """Обрабатывает исключения слоя БД."""
    status_code = DATABASE_ERROR_STATUSES.get(
        type(exc),
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )

    detail = str(exc)

    if status_code == status.HTTP_500_INTERNAL_SERVER_ERROR:
        detail = "Internal server error"

    return JSONResponse(
        status_code=status_code,
        content={DETAIL: detail},
    )


async def model_exception_handler(
    _request: Request, exc: Exception
) -> JSONResponse:
    """Предлагает клиенту поставить задачу в очередь."""
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        headers={"Retry-After": "1"}
        if isinstance(exc, ModelBusy)
        else None,
        content={
            DETAIL: "Сбой модели. Используйте /async_predict."
        },
    )


async def timeout_exception_handler(
    _request: Request, _exc: Exception
) -> JSONResponse:
    """Возвращает 503 при исчерпании пула."""
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={DETAIL: "Время ожидания истекло"},
    )
