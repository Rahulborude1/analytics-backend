"""Public, unauthenticated dashboard routes.

These power read-only public dashboard links. The token in the URL is the only
credential; no bearer token is required.
"""

from uuid import UUID

from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.dashboard import PublicDashboardResponse
from app.schemas.query import QueryResult
from app.services.dashboard import DashboardService

router = APIRouter(prefix="/public", tags=["public"])


@router.get(
    "/dashboards/{token}", response_model=PublicDashboardResponse
)
async def get_public_dashboard(
    token: str, session: DbSession
) -> PublicDashboardResponse:
    """Read-only view of a publicly-shared dashboard and its widgets."""
    dashboard = await DashboardService(session).get_public(token)
    return PublicDashboardResponse.model_validate(dashboard)


@router.get(
    "/dashboards/{token}/widgets/{widget_id}/data",
    response_model=QueryResult,
)
async def get_public_widget_data(
    token: str, widget_id: UUID, session: DbSession
) -> QueryResult:
    """Run a widget's query via a public dashboard link."""
    return await DashboardService(session).run_public_widget(token, widget_id)
