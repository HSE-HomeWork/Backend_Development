"""Ограничение параллельных предсказаний HTTP API."""

import asyncio
from contextlib import ExitStack

from prometheus_client import Counter, Gauge

from app.service import moderation
from settings import get_settings

IN_FLIGHT = Gauge("model_in_flight", "Active model calls")
REJECTED = Counter("model_rejected_total", "Full model queue")


class ModelBusy(moderation.ModelError):
    """Место в очереди не освободилось вовремя."""


class ModelGate:
    """Общий лимит для обеих синхронных ручек."""

    def __init__(self) -> None:
        """Нулевой лимит отключает ограничение."""
        settings = get_settings()
        limit = settings.model_max_concurrency
        self._slots = asyncio.Semaphore(limit) if limit else None
        self._timeout = settings.model_queue_timeout_s

    async def __call__(
        self, verify: bool, image_number: int
    ) -> bool:
        """Занимает слот только на время вызова модели."""
        with ExitStack() as stack:
            if self._slots is not None:
                try:
                    await asyncio.wait_for(
                        self._slots.acquire(), self._timeout
                    )
                except TimeoutError as error:
                    REJECTED.inc()
                    raise ModelBusy from error
                stack.callback(self._slots.release)
            with IN_FLIGHT.track_inprogress():
                return await moderation.predict(
                    verify, image_number
                )
