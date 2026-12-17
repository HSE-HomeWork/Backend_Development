"""Политика повторных попыток модерации."""

import logging
import random
from asyncio import sleep, wait_for
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from socket import gaierror

import asyncpg  # type: ignore[import-untyped]

from app.jobs.worker_metrics import RETRIES
from app.repository.exceptions import RecordNotFoundError
from app.service.moderation import ModelError

MAX_ATTEMPTS = 3
ATTEMPT_TIMEOUT_S = 10
BACKOFF_BASE_S = 0.5
BACKOFF_MAX_S = 5.0
BACKOFF_JITTER_S = 0.25
TASK_NOT_FOUND = "Объявление или задача модерации не найдены"
ATTEMPT_FAILED = "Таймаут обработки или сбой модели"
POSTGRES_UNAVAILABLE = "Временный сбой PostgreSQL"
TRANSIENT_DB_ERRORS = (
    asyncpg.CannotConnectNowError,
    asyncpg.DeadlockDetectedError,
    asyncpg.PostgresConnectionError,
    asyncpg.SerializationError,
    asyncpg.TooManyConnectionsError,
    ConnectionError,
    gaierror,
)

logger = logging.getLogger(__name__)


class TemporaryModerationError(Exception):
    """Временный сбой при обработке задачи."""


class PermanentModerationError(Exception):
    """Ошибка задачи, для которой повтор не поможет."""


@dataclass(frozen=True)
class ModerationFailure:
    """Причина завершения обработки и число попыток."""

    error: TemporaryModerationError | PermanentModerationError
    attempts: int


def backoff_delay(attempt: int) -> float:
    """Вычисляет экспоненциальную задержку и добавляет jitter."""
    exponential = min(
        float(BACKOFF_BASE_S * 2**attempt), BACKOFF_MAX_S
    )
    jitter = random.uniform(0, BACKOFF_JITTER_S)  # noqa: S311
    return exponential + jitter


async def handle_with_retry(
    operation: Callable[[], Awaitable[None]],
) -> ModerationFailure | None:
    """Повторяет обработку при временной ошибке."""
    attempt = 1
    while True:
        try:
            await _try_once(operation)
        except PermanentModerationError as error:
            return ModerationFailure(error, attempt)
        except TemporaryModerationError as error:
            if attempt == MAX_ATTEMPTS:
                return ModerationFailure(error, attempt)
            logger.warning(
                "Попытка модерации %s завершилась сбоем: %s",
                attempt,
                error,
            )
            await sleep(backoff_delay(attempt - 1))
            RETRIES.inc()
            attempt += 1
        else:
            return None


async def _try_once(
    operation: Callable[[], Awaitable[None]],
) -> None:
    try:
        await wait_for(operation(), timeout=ATTEMPT_TIMEOUT_S)
    except RecordNotFoundError as error:
        raise PermanentModerationError(TASK_NOT_FOUND) from error
    except (TimeoutError, ModelError) as error:
        raise TemporaryModerationError(ATTEMPT_FAILED) from error
    except TRANSIENT_DB_ERRORS as error:
        raise TemporaryModerationError(
            POSTGRES_UNAVAILABLE
        ) from error
