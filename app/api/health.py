"""Жизнеспособность процесса и готовность принимать трафик."""

from asyncpg import InterfaceError, PostgresError
from fastapi import APIRouter, Request, Response, status
from redis.exceptions import RedisError

from app.db.connection_pq import ACQUIRE_TIMEOUT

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
    try:
        async with state.pool.acquire(
            timeout=ACQUIRE_TIMEOUT
        ) as connection:
            await connection.fetchval(
                "SELECT 1", timeout=ACQUIRE_TIMEOUT
            )
    except (OSError, PostgresError, InterfaceError):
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
