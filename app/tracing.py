"""Контекст запроса и однострочные JSON-логи процессов."""

import json
import logging
import re
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from uuid import uuid4

TRACE_ID = ContextVar[str | None]("trace_id", default=None)
KAFKA_HEADER = "trace_id"


@contextmanager
def trace(value: str | None) -> Iterator[str]:
    """Изолирует запрос или сообщение от соседних событий."""
    if not value or not re.fullmatch(r"[!-~]{1,128}", value):
        value = uuid4().hex
    with ExitStack() as stack:
        stack.callback(TRACE_ID.reset, TRACE_ID.set(value))
        yield value


class JsonFormatter(logging.Formatter):
    """Сохраняет traceback внутри JSON-записи."""

    def format(self, record: logging.LogRecord) -> str:
        """Форматирует сообщение в контексте текущей задачи."""
        return json.dumps(
            {
                "trace_id": TRACE_ID.get(),
                "level": record.levelname,
                "logger": record.name,
                "message": super().format(record),
            },
            ensure_ascii=False,
        )


def configure_logging() -> None:
    """Настраивает приложение и обработчики Uvicorn."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    for name in ("uvicorn", "uvicorn.access"):
        for stream in logging.getLogger(name).handlers:
            stream.setFormatter(JsonFormatter())
