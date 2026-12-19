"""Проверка меток и учёта исключений HTTP."""

from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.dependencies import get_moderation_repository
from app.main import create_app
from app.repository.exceptions import RecordNotFoundError
from tests.metrics import sample

TASK_PATH = "/moderation_result/{task_id}"
IN_FLIGHT = "http_in_flight_requests"


def requests(path: str, status: str) -> float:
    """Число запросов по шаблону и коду ответа."""
    return sample(
        "http_requests_total",
        method="GET",
        path=path,
        status=status,
    )


def test_route_labels() -> None:
    """Разные задачи дают один ряд, неизвестные URL — другой."""
    app = create_app()
    repository = AsyncMock()
    repository.get_result.side_effect = RecordNotFoundError
    app.dependency_overrides[get_moderation_repository] = (
        lambda: repository
    )
    client = TestClient(app)
    before = requests(TASK_PATH, "404")
    unmatched = requests("unmatched", "404")
    client.get("/moderation_result/1")
    client.get("/moderation_result/2")
    client.get("/unknown")
    assert (
        requests(TASK_PATH, "404") - before,
        requests("unmatched", "404") - unmatched,
    ) == (2, 1)


def test_exception_releases_gauge() -> None:
    """Необработанная ошибка учитывается как 500."""
    app = create_app()
    active = sample(IN_FLIGHT)
    observed = []

    @app.get("/broken")
    async def broken() -> None:
        observed.append(sample(IN_FLIGHT) - active)
        raise RuntimeError

    before = requests("/broken", "500")
    response = TestClient(
        app, raise_server_exceptions=False
    ).get("/broken", headers={"X-Request-ID": "failed"})
    assert response.headers["X-Request-ID"] == "failed"
    assert requests("/broken", "500") - before == 1
    assert (observed, sample(IN_FLIGHT) - active) == ([1], 0)
