"""RED-метрики HTTP без идентификаторов в метках."""

import logging
from time import perf_counter

from fastapi import Request, Response, status
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from starlette.middleware.base import RequestResponseEndpoint

from app.tracing import trace

logger = logging.getLogger("api")
REQUEST_ID = "X-Request-ID"
METRICS_PATH = "/metrics"
EXCLUDED = (METRICS_PATH, "/health/live", "/health/ready")
REQUESTS = Counter(
    "http_requests_total",
    "HTTP requests",
    ("method", "path", "status"),
)
IN_FLIGHT = Gauge(
    "http_in_flight_requests", "Active HTTP requests"
)
DURATION = Histogram(
    "http_request_duration_seconds",
    "Time to HTTP response headers",
    ("method", "path"),
    # Миллисекунды для Redis, отдельные границы для SLO,
    # таймаута в 3 секунды и задержки до 6 секунд.
    buckets=(
        0.001,
        0.003,
        0.005,
        0.01,
        0.025,
        0.05,
        0.1,
        0.2,
        0.3,
        0.4,
        0.5,
        1,
        2,
        3,
        4,
        5,
        6,
        10,
    ),
)


def metrics() -> Response:
    """Отдаёт метрики процесса в формате Prometheus."""
    return Response(
        generate_latest(), media_type=CONTENT_TYPE_LATEST
    )


async def observe_http(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Передаёт идентификатор запроса в логи и ответ."""
    with trace(request.headers.get(REQUEST_ID)) as trace_id:
        request.state.trace_id = trace_id
        response = await _observe(request, call_next)
        response.headers[REQUEST_ID] = trace_id
        return response


async def _observe(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """После маршрутизации берёт шаблон пути из ASGI scope."""
    if request.url.path in EXCLUDED:
        return await call_next(request)

    started = perf_counter()
    with IN_FLIGHT.track_inprogress():
        try:
            response = await call_next(request)
        except Exception:
            _record(
                request,
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                started,
            )
            raise
        _record(request, response.status_code, started)
        return response


def _record(request: Request, code: int, started: float) -> None:
    route = request.scope.get("route")
    path = getattr(route, "path", "unmatched")
    logger.info("%s %s %s", request.method, path, code)
    REQUESTS.labels(request.method, path, code).inc()
    DURATION.labels(request.method, path).observe(
        perf_counter() - started
    )


async def server_error(
    request: Request, _exc: Exception
) -> Response:
    """Сохраняет X-Request-ID при необработанной ошибке."""
    return Response(
        "Internal Server Error",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        media_type="text/plain",
        headers={REQUEST_ID: request.state.trace_id},
    )
