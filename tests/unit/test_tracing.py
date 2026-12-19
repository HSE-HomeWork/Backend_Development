"""Идентификаторы запросов и контекст логов."""

import asyncio
import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

from httpx import ASGITransport, AsyncClient

from app.jobs.moderation_worker import consume_messages
from app.main import create_app
from app.tracing import TRACE_ID, JsonFormatter, trace


async def test_concurrent_traces() -> None:
    """Запросы изолированы даже при переключении корутин."""
    app = create_app()

    @app.get("/trace")
    async def current() -> str | None:
        await asyncio.sleep(0)
        return TRACE_ID.get()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        supplied, generated = await asyncio.gather(
            client.get(
                "/trace", headers={"X-Request-ID": "demo-42"}
            ),
            client.get("/trace"),
        )
    assert (
        supplied.json()
        == supplied.headers["X-Request-ID"]
        == "demo-42"
    )
    assert (
        generated.json()
        == UUID(generated.headers["X-Request-ID"]).hex
    )
    assert TRACE_ID.get() is None


def test_single_line_json() -> None:
    """Перенос строки в сообщении не разбивает запись."""
    record = logging.LogRecord(
        "api", logging.INFO, "", 1, "a\nb", (), None
    )
    with trace("demo"):
        line = JsonFormatter().format(record)
    assert line.splitlines() == [line]
    assert json.loads(line)["trace_id"] == "demo"


async def test_worker_trace() -> None:
    """Воркер читает заголовок и сбрасывает контекст."""
    consumer = AsyncMock()
    consumer.getmany.return_value = {
        "partition": [
            SimpleNamespace(
                headers=[("trace_id", b"from-api")], offset=1
            )
        ],
    }
    stop = asyncio.Event()
    handler = AsyncMock()

    async def process(_message: object) -> None:
        assert TRACE_ID.get() == "from-api"
        stop.set()

    handler.process_message.side_effect = process
    await consume_messages(consumer, handler, stop)
    assert TRACE_ID.get() is None
