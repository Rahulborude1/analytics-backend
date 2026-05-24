"""Data source routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentContext, DbSession, RequestContext, require_role
from app.models.membership import Role
from app.schemas.source import (
    SourceCreateRequest,
    SourceResponse,
    SourceUpdateRequest,
)
from app.services.source import SourceService

router = APIRouter(prefix="/sources", tags=["sources"])

AnalystContext = Annotated[RequestContext, Depends(require_role(Role.ANALYST))]


@router.post(
    "", response_model=SourceResponse, status_code=status.HTTP_201_CREATED
)
async def create_source(
    data: SourceCreateRequest, session: DbSession, context: AnalystContext
) -> SourceResponse:
    """Create an ingestion source (Analyst, Admin, or Owner)."""
    source = await SourceService(session).create(context.organization_id, data)
    return SourceResponse.model_validate(source)


@router.get("", response_model=list[SourceResponse])
async def list_sources(
    context: CurrentContext, session: DbSession
) -> list[SourceResponse]:
    """List the organization's ingestion sources."""
    sources = await SourceService(session).list_for_org(
        context.organization_id
    )
    return [SourceResponse.model_validate(source) for source in sources]


@router.get("/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: UUID, context: CurrentContext, session: DbSession
) -> SourceResponse:
    """Fetch a single source."""
    source = await SourceService(session).get(
        context.organization_id, source_id
    )
    return SourceResponse.model_validate(source)


@router.patch("/{source_id}", response_model=SourceResponse)
async def update_source(
    source_id: UUID,
    data: SourceUpdateRequest,
    session: DbSession,
    context: AnalystContext,
) -> SourceResponse:
    """Update a source (Analyst, Admin, or Owner)."""
    source = await SourceService(session).update(
        context.organization_id, source_id, data
    )
    return SourceResponse.model_validate(source)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    source_id: UUID, session: DbSession, context: AnalystContext
) -> None:
    """Soft-delete a source (Analyst, Admin, or Owner)."""
    await SourceService(session).delete(context.organization_id, source_id)
