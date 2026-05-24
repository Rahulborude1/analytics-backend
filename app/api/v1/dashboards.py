"""Dashboard routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentContext, DbSession, RequestContext, require_role
from app.models.membership import Role
from app.schemas.dashboard import (
    DashboardCreateRequest,
    DashboardResponse,
    DashboardShareRequest,
    DashboardSummary,
    DashboardUpdateRequest,
)
from app.services.dashboard import DashboardService

router = APIRouter(prefix="/dashboards", tags=["dashboards"])

AnalystContext = Annotated[RequestContext, Depends(require_role(Role.ANALYST))]


@router.post(
    "", response_model=DashboardResponse, status_code=status.HTTP_201_CREATED
)
async def create_dashboard(
    data: DashboardCreateRequest,
    session: DbSession,
    context: AnalystContext,
) -> DashboardResponse:
    """Create a dashboard (Analyst, Admin, or Owner)."""
    dashboard = await DashboardService(session).create(
        context.organization_id, context.user.id, data
    )
    return DashboardResponse.model_validate(dashboard)


@router.get("", response_model=list[DashboardSummary])
async def list_dashboards(
    context: CurrentContext, session: DbSession
) -> list[DashboardSummary]:
    """List the organization's dashboards."""
    items = await DashboardService(session).list_for_org(
        context.organization_id
    )
    return [DashboardSummary.model_validate(item) for item in items]


@router.get("/{dashboard_id}", response_model=DashboardResponse)
async def get_dashboard(
    dashboard_id: UUID, context: CurrentContext, session: DbSession
) -> DashboardResponse:
    """Fetch a dashboard and its widgets."""
    dashboard = await DashboardService(session).get(
        context.organization_id, dashboard_id
    )
    return DashboardResponse.model_validate(dashboard)


@router.patch("/{dashboard_id}", response_model=DashboardResponse)
async def update_dashboard(
    dashboard_id: UUID,
    data: DashboardUpdateRequest,
    session: DbSession,
    context: AnalystContext,
) -> DashboardResponse:
    """Update a dashboard (Analyst, Admin, or Owner)."""
    dashboard = await DashboardService(session).update(
        context.organization_id, dashboard_id, data
    )
    return DashboardResponse.model_validate(dashboard)


@router.delete("/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dashboard(
    dashboard_id: UUID, session: DbSession, context: AnalystContext
) -> None:
    """Soft-delete a dashboard (Analyst, Admin, or Owner)."""
    await DashboardService(session).delete(
        context.organization_id, dashboard_id
    )


@router.patch("/{dashboard_id}/share", response_model=DashboardResponse)
async def share_dashboard(
    dashboard_id: UUID,
    data: DashboardShareRequest,
    session: DbSession,
    context: AnalystContext,
) -> DashboardResponse:
    """Enable or disable the dashboard's public read-only link."""
    dashboard = await DashboardService(session).set_sharing(
        context.organization_id, dashboard_id, data.public
    )
    return DashboardResponse.model_validate(dashboard)
