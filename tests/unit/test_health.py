"""Проверка служебных ручек без внешних сервисов."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from app.main import create_app
from tests.metrics import sample


@pytest.mark.parametrize(
    ("dependency", "code", "state"),
    [
        ("", 200, "ok"),
        ("postgres", 503, "unavailable"),
        ("redis", 200, "degraded"),
    ],
)
def test_readiness(
    dependency: str, code: int, state: str
) -> None:
    """Только PostgreSQL обязателен для readiness."""
    app = create_app()
    app.state.pool = MagicMock()
    app.state.cache = AsyncMock()
    if dependency == "postgres":
        acquire = app.state.pool.acquire.return_value
        acquire.__aenter__.side_effect = TimeoutError
    if dependency == "redis":
        app.state.cache.client.ping = AsyncMock(
            side_effect=RedisError
        )
    response = TestClient(app).get("/health/ready")
    assert response.status_code == code
    expected = {"status": state}
    if dependency:
        expected["dependency"] = dependency
    assert response.json() == expected


@pytest.mark.parametrize(
    "path", ["/health/live", "/health/ready", "/metrics"]
)
def test_internal_paths_excluded(path: str) -> None:
    """Служебные запросы исключены из SLI."""
    app = create_app()
    if path == "/health/ready":
        app.state.pool = MagicMock()
        app.state.cache = AsyncMock()
    labels = {"method": "GET", "path": path, "status": "200"}
    metric = "http_requests_total"
    before = sample(metric, **labels)
    response = TestClient(app).get(path)
    assert response.is_success
    assert sample(metric, **labels) == before
