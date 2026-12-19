"""Жизнеспособность процесса и готовность принимать трафик."""

from fastapi import APIRouter, Request, Response, status
from redis.exceptions import RedisError

from app.db.connection_pq import postgres_ready

STATUS = "status"
router = APIRouter(prefix="/health")


@router.get("/live")
async def live() -> dict[str, str]:
    """Проверяет только работу процесса."""
    return {STATUS: "ok"}


@router.get("/ready")
async def ready(
    request: Request, response: Response
) -> dict[str, str]:
    """PostgreSQL обязателен, без Redis можно работать."""
    state = request.app.state
    if not await postgres_ready(state.pool):
        response.status_code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return {
            STATUS: "unavailable",
            "dependency": "postgres",
        }
    try:
        await state.cache.client.ping()
    except (RedisError, OSError):
        return {STATUS: "degraded", "dependency": "redis"}
    return {STATUS: "ok"}
