"""Organization routes."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import CurrentContext, DbSession, RequestContext, require_role
from app.models.membership import Role
from app.schemas.organization import OrganizationResponse, OrganizationUpdate
from app.services.organization import OrganizationService

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("/current", response_model=OrganizationResponse)
async def get_current_organization(
    context: CurrentContext, session: DbSession
) -> OrganizationResponse:
    """Return the caller's active organization."""
    organization = await OrganizationService(session).get(
        context.organization_id
    )
    return OrganizationResponse.model_validate(organization)


@router.patch("/current", response_model=OrganizationResponse)
async def update_current_organization(
    data: OrganizationUpdate,
    session: DbSession,
    context: Annotated[RequestContext, Depends(require_role(Role.ADMIN))],
) -> OrganizationResponse:
    """Update the active organization (Admin or Owner only)."""
    organization = await OrganizationService(session).update(
        context.organization_id, data
    )
    return OrganizationResponse.model_validate(organization)
