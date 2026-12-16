"""Сервисный слой для модерации."""

from asyncio import sleep, timeout
from random import random, uniform
from uuid import uuid4

from prometheus_client import Counter, Histogram

from app.repository.announcements import (
    AnnonceRepository,
)
from app.repository.moderation import ModerationRepository
from settings import get_settings

PREDICTIONS = Counter(
    "model_predictions_total", "Model outcomes", ("result",)
)
DURATION = Histogram(
    "model_prediction_duration_seconds",
    "Model runtime",
    buckets=(0.05, 0.1, 0.2, 0.3, 0.5, 1, 2, 3, 4, 5, 6, 10),
)


class ModelError(Exception):
    """Модель временно недоступна."""


async def _run_model() -> None:
    settings = get_settings()
    # Случайность нужна только для имитации работы модели.
    delay = uniform(  # noqa: S311
        settings.model_delay_min_s, settings.model_delay_max_s
    )
    await sleep(delay)
    if random() < settings.model_failure_rate:  # noqa: S311
        raise ModelError


async def predict(verify: bool, image_number: int) -> bool:
    """Определяет, допустимо ли объявление."""
    with DURATION.time():
        try:
            async with timeout(get_settings().model_timeout_s):
                await _run_model()
        except TimeoutError as error:
            PREDICTIONS.labels("timeout").inc()
            raise ModelError from error
        except ModelError:
            PREDICTIONS.labels("error").inc()
            raise

        allowed = verify or image_number > 0
        PREDICTIONS.labels(
            "ok" if allowed else "violation"
        ).inc()
        return allowed


async def simple_predict(
    announce_id: int,
    repository: AnnonceRepository,
) -> bool:
    """Проверка объявления."""
    return await repository.predict(announce_id, predict)


async def async_predict(
    item_id: int, repository: ModerationRepository
) -> int:
    """Создание задачи для асинхронного предсказания."""
    return await repository.create_task(
        item_id=item_id, event_id=uuid4()
    )
