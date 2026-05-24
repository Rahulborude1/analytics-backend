"""Team member routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import CurrentContext, DbSession, RequestContext, require_role
from app.models.membership import Membership, Role
from app.schemas.membership import MemberResponse, RoleUpdateRequest
from app.services.organization import OrganizationService

router = APIRouter(prefix="/members", tags=["members"])


def _to_member_response(membership: Membership) -> MemberResponse:
    """Flatten a membership and its joined user into the API schema."""
    return MemberResponse(
        id=membership.id,
        user_id=membership.user_id,
        email=membership.user.email,
        full_name=membership.user.full_name,
        role=membership.role,
        created_at=membership.created_at,
    )


@router.get("", response_model=list[MemberResponse])
async def list_members(
    context: CurrentContext, session: DbSession
) -> list[MemberResponse]:
    """List the members of the caller's organization."""
    members = await OrganizationService(session).list_members(
        context.organization_id
    )
    return [_to_member_response(member) for member in members]


@router.patch("/{membership_id}/role", response_model=MemberResponse)
async def update_member_role(
    membership_id: UUID,
    data: RoleUpdateRequest,
    session: DbSession,
    context: Annotated[RequestContext, Depends(require_role(Role.ADMIN))],
) -> MemberResponse:
    """Change a member's role (Admin or Owner only)."""
    membership = await OrganizationService(session).change_member_role(
        context.organization_id, context.role, membership_id, data.role
    )
    return _to_member_response(membership)


@router.delete("/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    membership_id: UUID,
    session: DbSession,
    context: Annotated[RequestContext, Depends(require_role(Role.ADMIN))],
) -> None:
    """Remove a member from the organization (Admin or Owner only)."""
    await OrganizationService(session).remove_member(
        context.organization_id, context.role, membership_id
    )
