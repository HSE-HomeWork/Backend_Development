"""Кэш результатов модерации в Redis."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from pydantic import TypeAdapter
from redis.asyncio import Redis

from app.infra.redis import get_redis_client
from app.models.tasks import ModerationOutcome
from settings import get_settings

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
        raw = await self.client.get(f"moderation:task:{task_id}")
        return (
            None if raw is None else OUTCOME.validate_json(raw)
        )

    async def write_result(
        self, task_id: int, outcome: ModerationOutcome
    ) -> None:
        """Записывает результат и срок жизни одной командой."""
        await self.client.set(
            f"moderation:task:{task_id}",
            OUTCOME.dump_json(outcome),
            ex=self.ttl_seconds,
        )

    async def delete_result(self, task_id: int) -> None:
        """Удаляет прежнее состояние задачи."""
        await self.client.delete(f"moderation:task:{task_id}")

    async def read_prediction(self, item_id: int) -> bool | None:
        """Читает решение модели по объявлению."""
        raw = await self.client.get(f"moderation:item:{item_id}")
        return (
            None
            if raw is None
            else PREDICTION.validate_json(raw)
        )

    async def write_prediction(
        self, item_id: int, *, allowed: bool
    ) -> None:
        """Сохраняет решение модели по объявлению."""
        await self.client.set(
            f"moderation:item:{item_id}",
            PREDICTION.dump_json(allowed),
            ex=self.ttl_seconds,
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


@asynccontextmanager
async def prediction_cache() -> AsyncGenerator[PredictionCache]:
    """Открывает кэш на время работы API или воркера."""
    async with get_redis_client() as client:
        yield PredictionCache(
            client, get_settings().redis_ttl_seconds
        )
