"""Widget routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentContext, DbSession, RequestContext, require_role
from app.models.membership import Role
from app.schemas.query import QueryResult, TimeRange
from app.schemas.widget import (
    WidgetCreateRequest,
    WidgetResponse,
    WidgetUpdateRequest,
)
from app.services.dashboard import DashboardService

router = APIRouter(prefix="/widgets", tags=["widgets"])

AnalystContext = Annotated[RequestContext, Depends(require_role(Role.ANALYST))]


@router.post(
    "", response_model=WidgetResponse, status_code=status.HTTP_201_CREATED
)
async def create_widget(
    data: WidgetCreateRequest,
    session: DbSession,
    context: AnalystContext,
) -> WidgetResponse:
    """Add a widget to a dashboard (Analyst, Admin, or Owner)."""
    widget = await DashboardService(session).add_widget(
        context.organization_id, data
    )
    return WidgetResponse.model_validate(widget)


@router.get("/{widget_id}", response_model=WidgetResponse)
async def get_widget(
    widget_id: UUID, context: CurrentContext, session: DbSession
) -> WidgetResponse:
    """Fetch a single widget."""
    widget = await DashboardService(session).get_widget(
        context.organization_id, widget_id
    )
    return WidgetResponse.model_validate(widget)


@router.patch("/{widget_id}", response_model=WidgetResponse)
async def update_widget(
    widget_id: UUID,
    data: WidgetUpdateRequest,
    session: DbSession,
    context: AnalystContext,
) -> WidgetResponse:
    """Update a widget (Analyst, Admin, or Owner)."""
    widget = await DashboardService(session).update_widget(
        context.organization_id, widget_id, data
    )
    return WidgetResponse.model_validate(widget)


@router.delete("/{widget_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_widget(
    widget_id: UUID, session: DbSession, context: AnalystContext
) -> None:
    """Delete a widget (Analyst, Admin, or Owner)."""
    await DashboardService(session).delete_widget(
        context.organization_id, widget_id
    )


@router.get("/{widget_id}/data", response_model=QueryResult)
async def get_widget_data(
    widget_id: UUID,
    context: CurrentContext,
    session: DbSession,
    time_range: Annotated[TimeRange | None, Query()] = None,
) -> QueryResult:
    """Run the widget's query and return its data (configurable time range)."""
    return await DashboardService(session).run_widget(
        context.organization_id, widget_id, time_range
    )
