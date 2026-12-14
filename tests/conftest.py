"""Общие фикстуры для тестирования."""

from unittest.mock import AsyncMock

import pytest

from app.service import moderation

pytest_plugins = (
    "tests.fixtures.database",
    "tests.fixtures.repositories",
    "tests.fixtures.data",
    "tests.fixtures.client",
)


@pytest.fixture(autouse=True)
def skip_model_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    """Убирает только искусственную задержку модели."""
    monkeypatch.setattr(moderation, "sleep", AsyncMock())
