"""Локальный JSONL-аудит синхронных предсказаний."""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from app.tracing import TRACE_ID

AUDIT_PATH = Path("logs/predictions.jsonl")

logger = logging.getLogger(__name__)


def write_prediction(
    *, item_id: int, result: bool, endpoint: str
) -> None:
    """Дописывает решение модерации в журнал аудита."""
    entry: dict[str, object] = {
        "trace_id": TRACE_ID.get(),
        "timestamp": datetime.now(UTC).isoformat(),
        "item_id": item_id,
        "result": result,
        "endpoint": endpoint,
    }
    try:
        _append(entry)
    except OSError:
        logger.exception(
            "Ошибка записи аудита для item_id=%s", item_id
        )


def _append(entry: dict[str, object]) -> None:
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT_PATH.open("a", encoding="utf-8") as audit:
        audit.write(f"{json.dumps(entry)}\n")
