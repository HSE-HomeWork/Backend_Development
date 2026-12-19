"""Кэш результатов модерации в Redis."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from prometheus_client import Counter
from pydantic import TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.infra.redis import get_redis_client
from app.models.tasks import ModerationOutcome
from settings import get_settings

logger = logging.getLogger(__name__)
CACHE_REQUESTS = Counter(
    "cache_requests_total",
    "Cache lookups and errors",
    ("result",),
)

OUTCOME = TypeAdapter(ModerationOutcome)
PREDICTION = TypeAdapter(bool)


@dataclass(frozen=True)
class PredictionCache:
    """Разделяет ключи задач и синхронных предсказаний."""

    client: Redis
    ttl_seconds: int

    async def read_result(
        self, task_id: int
    ) -> ModerationOutcome | None:
        """Читает состояние задачи."""
        return await self._read(
            f"moderation:task:{task_id}", OUTCOME
        )

    async def write_result(
        self, task_id: int, outcome: ModerationOutcome
    ) -> None:
        """Записывает результат и срок жизни одной командой."""
        await self._write(
            f"moderation:task:{task_id}",
            OUTCOME.dump_json(outcome),
        )

    async def delete_result(self, task_id: int) -> None:
        """Удаляет прежнее состояние задачи."""
        await self.client.delete(f"moderation:task:{task_id}")

    async def read_prediction(self, item_id: int) -> bool | None:
        """Читает решение модели по объявлению."""
        return await self._read(
            f"moderation:item:{item_id}", PREDICTION
        )

    async def write_prediction(
        self, item_id: int, *, allowed: bool
    ) -> None:
        """Сохраняет решение модели по объявлению."""
        await self._write(
            f"moderation:item:{item_id}",
            PREDICTION.dump_json(allowed),
        )

    async def delete_item(
        self, item_id: int, task_ids: list[int]
    ) -> None:
        """Удаляет все результаты закрытого объявления."""
        await self.client.delete(
            f"moderation:item:{item_id}",
            *(
                f"moderation:task:{task_id}"
                for task_id in task_ids
            ),
        )

    async def _read[T](
        self, key: str, adapter: TypeAdapter[T]
    ) -> T | None:
        try:
            value = _decode(await self.client.get(key), adapter)
        except (RedisError, ValidationError):
            CACHE_REQUESTS.labels("error").inc()
            logger.warning("Ошибка чтения кэша", exc_info=True)
            return None
        CACHE_REQUESTS.labels(
            "miss" if value is None else "hit"
        ).inc()
        return value

    async def _write(self, key: str, value: bytes) -> None:
        try:
            await self.client.set(
                key, value, ex=self.ttl_seconds
            )
        except RedisError:
            CACHE_REQUESTS.labels("error").inc()
            logger.warning("Ошибка записи кэша", exc_info=True)


@asynccontextmanager
async def prediction_cache() -> AsyncGenerator[PredictionCache]:
    """Открывает кэш на время работы API или воркера."""
    async with get_redis_client() as client:
        yield PredictionCache(
            client, get_settings().redis_ttl_seconds
        )


def _decode[T](
    raw: bytes | str | None, adapter: TypeAdapter[T]
) -> T | None:
    return None if raw is None else adapter.validate_json(raw)
