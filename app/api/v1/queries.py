"""Saved query routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentContext, DbSession, RequestContext, require_role
from app.models.membership import Role
from app.schemas.query import QueryResult, QuerySpec, TimeRange
from app.schemas.saved_query import (
    SavedQueryCreateRequest,
    SavedQueryResponse,
    SavedQueryUpdateRequest,
)
from app.services.saved_query import SavedQueryService

router = APIRouter(prefix="/queries", tags=["queries"])

AnalystContext = Annotated[RequestContext, Depends(require_role(Role.ANALYST))]


@router.post(
    "", response_model=SavedQueryResponse, status_code=status.HTTP_201_CREATED
)
async def create_saved_query(
    data: SavedQueryCreateRequest,
    session: DbSession,
    context: AnalystContext,
) -> SavedQueryResponse:
    """Save a query (Analyst, Admin, or Owner)."""
    saved = await SavedQueryService(session).create(
        context.organization_id, context.user.id, data
    )
    return SavedQueryResponse.model_validate(saved)


@router.get("", response_model=list[SavedQueryResponse])
async def list_saved_queries(
    context: CurrentContext, session: DbSession
) -> list[SavedQueryResponse]:
    """List the organization's saved queries."""
    items = await SavedQueryService(session).list_for_org(
        context.organization_id
    )
    return [SavedQueryResponse.model_validate(item) for item in items]


@router.post("/run", response_model=QueryResult)
async def run_adhoc_query(
    spec: QuerySpec, context: CurrentContext, session: DbSession
) -> QueryResult:
    """Run an ad-hoc query spec without saving it (the query builder)."""
    return await SavedQueryService(session).run_spec(
        context.organization_id, spec
    )


@router.get("/{saved_query_id}", response_model=SavedQueryResponse)
async def get_saved_query(
    saved_query_id: UUID, context: CurrentContext, session: DbSession
) -> SavedQueryResponse:
    """Fetch a single saved query."""
    saved = await SavedQueryService(session).get(
        context.organization_id, saved_query_id
    )
    return SavedQueryResponse.model_validate(saved)


@router.patch("/{saved_query_id}", response_model=SavedQueryResponse)
async def update_saved_query(
    saved_query_id: UUID,
    data: SavedQueryUpdateRequest,
    session: DbSession,
    context: AnalystContext,
) -> SavedQueryResponse:
    """Update a saved query (Analyst, Admin, or Owner)."""
    saved = await SavedQueryService(session).update(
        context.organization_id, saved_query_id, data
    )
    return SavedQueryResponse.model_validate(saved)


@router.delete(
    "/{saved_query_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_saved_query(
    saved_query_id: UUID, session: DbSession, context: AnalystContext
) -> None:
    """Soft-delete a saved query (Analyst, Admin, or Owner)."""
    await SavedQueryService(session).delete(
        context.organization_id, saved_query_id
    )


@router.post("/{saved_query_id}/run", response_model=QueryResult)
async def run_saved_query(
    saved_query_id: UUID,
    context: CurrentContext,
    session: DbSession,
    time_range: Annotated[TimeRange | None, Query()] = None,
) -> QueryResult:
    """Run a saved query, optionally overriding its time range."""
    return await SavedQueryService(session).run_saved(
        context.organization_id, saved_query_id, time_range
    )
