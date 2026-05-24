"""Rate limiting.

A single Redis-backed `slowapi` limiter, shared across API replicas. The
ingestion routes use `ingestion_rate_limit` / `ingestion_rate_key` so each
API key (or webhook token) gets its own per-minute budget.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from app.core.config import get_settings

_settings = get_settings()

# Storage lives in Redis so limits hold across multiple API replicas.
limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=_settings.redis_url,
    headers_enabled=True,
)


def ingestion_rate_key(request: Request) -> str:
    """Rate-limit bucket for ingestion.

    Buckets by API key, then webhook token, then client IP — so one tenant's
    traffic can never exhaust another's budget.
    """
    api_key = request.headers.get("X-API-Key")
    if api_key:
        return f"api-key:{api_key}"
    webhook_token = request.path_params.get("webhook_token")
    if webhook_token:
        return f"webhook:{webhook_token}"
    return get_remote_address(request)


def ingestion_rate_limit() -> str:
    """The ingestion limit string, read live so configuration changes apply."""
    return f"{get_settings().rate_limit_ingest_per_minute}/minute"
