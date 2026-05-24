"""Health and readiness endpoints.

* `/health`       — liveness: the process is up and serving requests.
* `/health/ready` — readiness: the process can reach its dependencies
                    (PostgreSQL and Redis). Returns 503 if a dependency is down,
                    so orchestrators can withhold traffic.
"""

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.redis import get_redis

router = APIRouter(tags=["health"])
log = get_logger("app.health")


class HealthResponse(BaseModel):
    status: str


class ReadinessResponse(BaseModel):
    status: str
    database: str
    redis: str


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness probe — always 200 while the process is running."""
    return HealthResponse(status="ok")


async def _check_database() -> bool:
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        log.warning("readiness_database_check_failed", exc_info=True)
        return False


async def _check_redis() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:
        log.warning("readiness_redis_check_failed", exc_info=True)
        return False


@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness(response: Response) -> ReadinessResponse:
    """Readiness probe — 200 only when PostgreSQL and Redis are reachable."""
    database_ok = await _check_database()
    redis_ok = await _check_redis()
    ready = database_ok and redis_ok

    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if ready else "degraded",
        database="ok" if database_ok else "unavailable",
        redis="ok" if redis_ok else "unavailable",
    )
