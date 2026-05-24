"""Async Redis client.

A single lazily-created client is shared across the process. It backs both the
query-result cache (Step 4) and rate limiting (Step 3); for now it powers the
readiness probe.
"""

from redis.asyncio import Redis
from redis.asyncio import from_url as redis_from_url

from app.core.config import get_settings

_redis: Redis | None = None


def get_redis() -> Redis:
    """Return the shared async Redis client, creating it on first use."""
    global _redis
    if _redis is None:
        _redis = redis_from_url(
            get_settings().redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis


async def close_redis() -> None:
    """Close the shared Redis client (called on application shutdown)."""
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None
