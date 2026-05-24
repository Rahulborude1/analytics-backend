"""Aggregate router for API v1.

Every v1 sub-router is included here; `app.main` mounts this once under the
configured `/api/v1` prefix. Feature routers (auth, ingestion, dashboards) are
added to this file as their modules land.
"""

from fastapi import APIRouter

from app.api.v1 import (
    api_keys,
    auth,
    dashboards,
    events,
    health,
    invites,
    members,
    organizations,
    public,
    queries,
    sources,
    webhooks,
    widgets,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(members.router)
api_router.include_router(invites.router)
api_router.include_router(api_keys.router)
api_router.include_router(sources.router)
api_router.include_router(events.router)
api_router.include_router(webhooks.router)
api_router.include_router(queries.router)
api_router.include_router(dashboards.router)
api_router.include_router(widgets.router)
api_router.include_router(public.router)
