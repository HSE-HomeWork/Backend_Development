"""Общие фикстуры для тестирования."""

import pytest

from app.service import bulkhead, moderation
from settings import Settings

pytest_plugins = (
    "tests.fixtures.database",
    "tests.fixtures.repositories",
    "tests.fixtures.data",
    "tests.fixtures.client",
)


@pytest.fixture(autouse=True)
def model_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Изолирует модель от локальных настроек разработчика."""
    settings = Settings(
        postgres_host="localhost",
        postgres_db="test",
        postgres_port=5432,
        postgres_user="test",
        postgres_password="",
        model_delay_min_s=0,
        model_delay_max_s=0,
        model_failure_rate=0,
        model_timeout_s=3,
    )
    monkeypatch.setattr(
        moderation, "get_settings", lambda: settings
    )
    monkeypatch.setattr(
        bulkhead, "get_settings", lambda: settings
    )
    return settings
