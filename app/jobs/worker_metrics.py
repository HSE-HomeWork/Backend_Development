"""Метрики обработки задач модерации."""

from prometheus_client import (
    Counter,
    Histogram,
    start_http_server,
)

from settings import get_settings

MESSAGES = Counter(
    "moderation_messages_total",
    "Processed messages",
    ("status",),
)
RETRIES = Counter(
    "moderation_retries_total", "Repeated attempts"
)
DLQ = Counter("moderation_dlq_total", "Published DLQ messages")
E2E = Histogram(
    "moderation_task_e2e_seconds",
    "Task creation to persisted outcome",
    buckets=(
        0.1,
        0.3,
        0.5,
        1,
        2,
        3,
        5,
        10,
        15,
        30,
        60,
        120,
        300,
    ),
)


def observe_outcome(status: str, duration: float | None) -> None:
    """Учитывает только первый сохранённый результат в E2E."""
    if duration is None:
        MESSAGES.labels("duplicate").inc()
        return
    MESSAGES.labels(status).inc()
    E2E.observe(duration)


def start_server() -> None:
    """Разным воркерам на одном хосте нужны разные порты."""
    start_http_server(get_settings().worker_metrics_port)
